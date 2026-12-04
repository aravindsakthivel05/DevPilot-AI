"""Source-derived repository concepts, independent of the chat provider."""

import ast
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import PurePosixPath

from . import db

VERSION = 1
KINDS = {"module", "class", "function", "method", "constructor", "interface", "record", "enum"}
RELATIONS = {
    "calls",
    "imports",
    "inherits",
    "tests",
    "configures_interface",
    "selects_implementation",
}


def _json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def build(files, symbols, relationships):
    nodes, edges = {}, {}
    python_functions = []
    line_counts = {path: len(source.splitlines()) for path, source in files.items()}
    definitions = {}
    for symbol in symbols:
        if symbol["kind"] not in KINDS:
            continue
        path = symbol["path"]
        start, end = symbol["start_line"], symbol["end_line"]
        if not 1 <= start <= end <= line_counts.get(path, 0):
            continue
        node = {
            k: symbol[k]
            for k in ("id", "name", "qualified", "kind", "path", "start_line", "end_line")
        }
        node["group"] = str(PurePosixPath(path).parent)
        node["symbol_id"] = node["id"]
        nodes[node["id"]] = node
        definitions[(path, symbol["name"], end)] = node

    def link(source, target, kind, path, start, end=None, basis="static"):
        end = start if end is None else end
        if source not in nodes or target not in nodes or not start:
            return
        if not 1 <= start <= end <= line_counts.get(path, 0):
            return
        key = [source, target, kind, path, start, end]
        edge_id = hashlib.sha256(_json(key).encode()).hexdigest()[:24]
        edges[edge_id] = dict(
            id=edge_id,
            source=source,
            target=target,
            kind=kind,
            path=path,
            start_line=start,
            end_line=end,
            basis=basis,
        )

    def extra(owner, kind, name, start, end, **properties):
        node_id = hashlib.sha256(_json([owner["id"], kind, name, start]).encode()).hexdigest()[:24]
        nodes[node_id] = dict(
            id=node_id,
            name=name,
            qualified=f"{owner['qualified']}.{name}",
            kind=kind,
            path=owner["path"],
            start_line=start,
            end_line=end,
            group=owner["group"],
            symbol_id=owner["symbol_id"],
            **properties,
        )
        return node_id

    for path, source in files.items():
        if not path.endswith(".py"):
            continue
        try:
            tree = ast.parse(source)
        except (SyntaxError, RecursionError):
            continue
        imports_dataclass = any(
            isinstance(stmt, ast.ImportFrom)
            and stmt.level == 0
            and stmt.module == "dataclasses"
            and any(alias.name == "dataclass" and not alias.asname for alias in stmt.names)
            for stmt in tree.body
        )
        for stmt in tree.body:
            owner = definitions.get((path, getattr(stmt, "name", ""), stmt.end_lineno))
            if not owner:
                continue
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                python_functions.append((owner, stmt))
                doc = ast.get_docstring(stmt) or ""
                if doc.lower().startswith("public entry point"):
                    owner["kind"] = "entry_point"
                    owner["classification"] = "documented"
                continue
            if not isinstance(stmt, ast.ClassDef) or not imports_dataclass:
                continue
            decorators = [d.func if isinstance(d, ast.Call) else d for d in stmt.decorator_list]
            if not any(isinstance(d, ast.Name) and d.id == "dataclass" for d in decorators):
                continue
            owner["kind"] = "data_model"
            owner["classification"] = "dataclass declaration"
            fields = {}
            for item in stmt.body:
                if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                    name = item.target.id
                    fields[name] = extra(owner, "field", name, item.lineno, item.end_lineno)
                    link(
                        owner["id"],
                        fields[name],
                        "has_annotation",
                        path,
                        item.lineno,
                        item.end_lineno,
                    )
            for method in stmt.body:
                if not isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                member = definitions.get((path, method.name, method.end_lineno))
                args = [*method.args.posonlyargs, *method.args.args]
                if not member or not args or method.decorator_list:
                    continue
                for branch in method.body:
                    if not isinstance(branch, ast.If) or not any(
                        isinstance(x, ast.Raise) for x in branch.body
                    ):
                        continue
                    checked = sorted(
                        {
                            a.attr
                            for a in ast.walk(branch.test)
                            if isinstance(a, ast.Attribute)
                            and isinstance(a.value, ast.Name)
                            and a.value.id == args[0].arg
                            and a.attr in fields
                        }
                    )
                    if not checked:
                        continue
                    test_end = branch.test.end_lineno
                    rule_end = max(x.end_lineno for x in branch.body if isinstance(x, ast.Raise))
                    rule = extra(
                        member,
                        "validation_rule",
                        f"Guard on {', '.join(checked)}",
                        branch.lineno,
                        rule_end,
                    )
                    link(member["id"], rule, "declares_guard", path, branch.lineno, rule_end)
                    for name in checked:
                        link(rule, fields[name], "checks", path, branch.lineno, test_end)

    for symbol in symbols:
        if symbol["id"] in nodes and symbol.get("parent_id") in nodes:
            link(
                symbol["parent_id"], symbol["id"], "declares", symbol["path"], symbol["start_line"]
            )
    for edge in relationships:
        source, target = nodes.get(edge["source"]), nodes.get(edge["target"])
        if not source or not target or edge["kind"] not in RELATIONS:
            continue
        kind = edge["kind"]
        if kind == "calls" and target["kind"] in {"class", "data_model"}:
            kind = "calls_class"
        link(
            source["id"], target["id"], kind, source["path"], edge["line"], basis=edge["confidence"]
        )

    models = defaultdict(dict)
    methods = defaultdict(dict)
    for node in nodes.values():
        if node["kind"] == "data_model":
            models[node["path"]][node["id"]] = node
    for edge in edges.values():
        target = nodes[edge["target"]]
        if (
            edge["kind"] == "imports"
            and target["kind"] == "data_model"
            and edge["basis"] == "static"
        ):
            models[edge["path"]][target["id"]] = target
        if edge["kind"] == "declares" and target["kind"] == "method":
            methods[edge["source"]].setdefault(target["name"], []).append(target)
    for owner, function in python_functions:
        path = owner["path"]
        args = {
            arg.arg: arg.annotation.id
            for arg in (*function.args.posonlyargs, *function.args.args, *function.args.kwonlyargs)
            if isinstance(arg.annotation, ast.Name)
        }
        if not args:
            continue
        # Ignore nested scopes entirely. Annotation links describe a possible target, not dispatch.
        items = []
        stack = list(function.body)
        while stack:
            item = stack.pop()
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                continue
            items.append(item)
            stack.extend(ast.iter_child_nodes(item))
        rebound = {
            n.id
            for n in items
            if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del))
        }
        for item in items:
            if not isinstance(item, ast.Call) or not isinstance(item.func, ast.Attribute):
                continue
            receiver = item.func.value
            if (
                not isinstance(receiver, ast.Name)
                or receiver.id not in args
                or receiver.id in rebound
            ):
                continue
            matches = [
                model for model in models[path].values() if model["name"] == args[receiver.id]
            ]
            if len(matches) == 1:
                targets = methods[matches[0]["id"]].get(item.func.attr, [])
                if len(targets) == 1:
                    link(
                        owner["id"],
                        targets[0]["id"],
                        "annotated_receiver_call",
                        path,
                        item.lineno,
                        item.end_lineno,
                        basis="type annotation",
                    )
    return {
        "nodes": sorted(nodes.values(), key=lambda n: (n["path"], n["start_line"], n["id"])),
        "edges": sorted(edges.values(), key=lambda e: (e["path"], e["start_line"], e["id"])),
    }


def save(connection, repo_id, fingerprint, graph):
    payload = _json(graph)
    digest = hashlib.sha256(payload.encode()).hexdigest()
    connection.execute(
        "INSERT OR IGNORE INTO ontology_versions VALUES (?, ?, ?, ?, ?)",
        (repo_id, fingerprint or "", VERSION, digest, payload),
    )


def load(repo_id):
    with db.connection() as c:
        row = c.execute(
            """
            SELECT o.fingerprint, o.schema_version, o.digest, o.graph
            FROM ontology_versions o JOIN repositories r ON r.id = o.repo_id
            WHERE o.repo_id = ? AND o.fingerprint = COALESCE(r.fingerprint, '')
            AND o.schema_version = ? ORDER BY o.rowid DESC LIMIT 1
        """,
            (repo_id, VERSION),
        ).fetchone()
    if not row:
        return None
    return {
        **json.loads(row["graph"]),
        "snapshot": row["fingerprint"],
        "version": row["schema_version"],
        "digest": row["digest"],
    }


def project(graph, group=None, focus=None, edge_ids=(), query="", limit=18):
    groups = Counter(n["group"] for n in graph["nodes"])
    lookup = {n["id"]: n for n in graph["nodes"]}
    overview = Counter()
    for edge in graph["edges"]:
        source = lookup[edge["source"]]["group"]
        target = lookup[edge["target"]]["group"]
        if source != target:
            overview[source, target] += 1
    selected_edges = {edge_id for edge_id in edge_ids if edge_id}
    chosen = dict.fromkeys([focus] if focus in lookup else [])
    links = [
        e
        for e in graph["edges"]
        if e["id"] in selected_edges or focus in (e["source"], e["target"])
    ]
    for edge in links:
        chosen.update(dict.fromkeys((edge["source"], edge["target"])))
    if (group is not None or query) and not (focus or selected_edges):
        preference = {"entry_point": 0, "data_model": 1, "validation_rule": 2, "function": 3}
        members = sorted(
            (
                n
                for n in graph["nodes"]
                if (group is None or n["group"] == group)
                and (not query or query.casefold() in n["qualified"].casefold())
            ),
            key=lambda n: preference.get(n["kind"], 4),
        )
        chosen.update(dict.fromkeys(n["id"] for n in members))
    visible = {node_id: lookup[node_id] for node_id in list(chosen)[:limit]}
    return {
        "snapshot": graph["snapshot"],
        "version": graph["version"],
        "digest": graph["digest"],
        "groups": [{"id": k, "count": v} for k, v in sorted(groups.items())],
        "connections": [
            {"source": a, "target": b, "count": n} for (a, b), n in sorted(overview.items())
        ],
        "nodes": list(visible.values()),
        "truncated": len(chosen) > limit,
        "edges": [e for e in graph["edges"] if e["source"] in visible and e["target"] in visible],
    }


def neighbors(graph, seeds, limit=24):
    adjacent = defaultdict(list)
    for edge in graph["edges"]:
        if edge["basis"] not in {"static", "configured", "type annotation"} or edge["kind"] in {
            "imports",
            "tests",
            "declares",
        }:
            continue
        adjacent[edge["source"]].append((edge["target"], edge))
        adjacent[edge["target"]].append((edge["source"], edge))
    seen = set(seeds)
    queue = [(node_id, []) for node_id in seeds]
    for node_id, path in queue:
        if len(path) >= 3:
            continue
        for other, edge in adjacent[node_id]:
            if other not in seen:
                seen.add(other)
                trail = [*path, edge]
                yield other, trail
                limit -= 1
                if not limit:
                    return
                queue.append((other, trail))


def supplement(repo_id, question, evidence):
    graph = load(repo_id)
    if graph is None:
        return evidence, None
    by_id = {node["id"]: node for node in graph["nodes"]}
    terms = set(re.findall(r"[a-z0-9]+", question.lower()))
    references = set(re.findall(r"\b[a-z_]\w*(?:\.[a-z_]\w*)+\b", question.lower()))
    named = [
        row["id"]
        for row in evidence
        if row["id"] in by_id
        and any(
            row["qualified"].lower() == ref or row["qualified"].lower().endswith("." + ref)
            for ref in references
        )
    ]
    seeds = list(dict.fromkeys([*named, *(row["id"] for row in evidence if row["id"] in by_id)]))[
        :4
    ]
    call_kinds = {"method", "function", "constructor", "entry_point"}
    direct = {
        edge["target"]: [edge]
        for edge in graph["edges"]
        if edge["source"] in named
        and edge["kind"] == "calls"
        and edge["basis"] == "static"
        and by_id[edge["target"]]["kind"] in call_kinds
        and terms
        & set(
            re.findall(
                r"[a-z0-9]+", ".".join(by_id[edge["target"]]["qualified"].lower().split(".")[-2:])
            )
        )
    }
    available = db.symbols_by_ids(repo_id, list(direct)[:24])
    # Keep short, resolved callees of an explicitly named caller ahead of incidental neighbors.
    # Parameter names separate same-named methods such as Platform.parse and Implementation.parse.
    direct_scores = {
        row["id"]: len(terms & set(re.findall(r"[a-z0-9]+", (row.get("signature") or "").lower())))
        for row in available
        if 0 < len(row["source"]) <= 1500
    }
    witnesses = set(sorted(direct_scores, key=lambda sid: (-direct_scores[sid], sid))[:2])
    ranked = []
    for node_id, trail in neighbors(graph, seeds):
        node = by_id[node_id]
        names = set(re.findall(r"[a-z0-9]+", node["name"].lower())) - {"guard", "on"}
        overlap = len(terms & names)
        if overlap:
            ranked.append((-overlap, len(trail), node["symbol_id"], trail))
    chosen = {
        sid: direct[sid] for sid in sorted(witnesses, key=lambda sid: (-direct_scores[sid], sid))
    }
    for _, _, symbol_id, trail in sorted(ranked, key=lambda item: item[:3]):
        chosen.setdefault(symbol_id, trail)
        if len(chosen) == 3:
            break
    evidence = [
        {**item, "ontology_witness": True} if item["id"] in witnesses else item for item in evidence
    ]
    existing = {item["id"] for item in evidence}
    records = {
        row["id"]: row
        for row in db.symbols_by_ids(repo_id, [sid for sid in chosen if sid not in existing])
    }
    added, paths = [], []
    for symbol_id, trail in chosen.items():
        if symbol_id in records:
            row = records[symbol_id]
            if not row["source"] or len(row["source"]) > 1500:
                continue
            added.append(
                {
                    **row,
                    "score": 0,
                    "reason": "ontology relationship",
                    "traversal": [],
                    "public_aliases": [],
                    "truncated": False,
                    "retrieval_sources": ["ontology"],
                    "ontology_witness": symbol_id in witnesses,
                }
            )
        elif symbol_id not in existing:
            continue
        paths.append({"symbol_id": symbol_id, "edges": [e["id"] for e in trail]})
    return [*evidence, *added], {
        "snapshot": graph["snapshot"],
        "digest": graph["digest"],
        "paths": paths,
    }
