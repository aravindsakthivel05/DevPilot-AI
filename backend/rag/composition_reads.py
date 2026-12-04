"""Opt-in, bounded Python declaration reads. Static identity is not execution."""

import ast
import hashlib
import re
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from .. import db
from ..evidence import estimated_tokens
from ..question_analysis import symbol_references


@dataclass
class Scope:
    node: ast.AST
    owner: str
    parent: object = None
    bindings: dict = field(default_factory=lambda: defaultdict(list))
    mutations: set = field(default_factory=set)
    wildcard: bool = False


class PythonFile:
    """Conservative lexical bindings; conditional/repeated writes stay uncertain."""

    def __init__(self, path, source):
        self.path, self.source = path, source
        self.tree = ast.parse(source)
        self.scopes = {}
        self.root = self.scope(self.tree, "<module>", None)

    def scope(self, node, owner, parent):
        scope = Scope(node, owner, parent)
        self.scopes[node] = scope
        file = self

        class Bindings(ast.NodeVisitor):
            conditional = 0

            def bind(self, name, kind, value):
                scope.bindings[name].append(("conditional" if self.conditional else kind, value))

            def definition(self, child):
                self.bind(child.name, "definition", child)
                qualified = child.name if owner == "<module>" else owner + "." + child.name
                file.scope(child, qualified, scope)

            visit_FunctionDef = definition
            visit_AsyncFunctionDef = definition
            visit_ClassDef = definition

            def visit_Lambda(self, child):
                # Lambda parameters need their own namespace; do not resolve its calls.
                return

            def visit_Import(self, child):
                for alias in child.names:
                    self.bind(alias.asname or alias.name.split(".")[0], "import", (child, alias))

            visit_ImportFrom = visit_Import

            def target(self, target, kind, child):
                if isinstance(target, ast.Name):
                    self.bind(target.id, kind, child)
                elif isinstance(target, ast.Attribute):
                    scope.mutations.add(ast.unparse(target))
                else:
                    for name in ast.walk(target):
                        if isinstance(name, ast.Name):
                            self.bind(name.id, "unsupported_binding", child)

            def visit_Assign(self, child):
                for target in child.targets:
                    self.target(target, "assignment", child)
                self.visit(child.value)

            def visit_AnnAssign(self, child):
                self.target(child.target, "assignment" if child.value else "annotation_only", child)
                if child.value:
                    self.visit(child.value)

            def visit_AugAssign(self, child):
                self.target(child.target, "rebound", child)
                self.visit(child.value)

            def visit_NamedExpr(self, child):
                self.target(child.target, "rebound", child)
                self.visit(child.value)

            def visit_Name(self, child):
                if isinstance(child.ctx, (ast.Store, ast.Del)):
                    self.bind(child.id, "unsupported_binding", child)

            def visit_Global(self, child):
                for name in child.names:
                    self.bind(name, "dynamic_scope", child)

            visit_Nonlocal = visit_Global

            def visit_MatchAs(self, child):
                if child.name:
                    self.bind(child.name, "unsupported_binding", child)
                self.generic_visit(child)

            visit_MatchStar = visit_MatchAs

            def visit_MatchMapping(self, child):
                if child.rest:
                    self.bind(child.rest, "unsupported_binding", child)
                self.generic_visit(child)

            def generic_visit(self, child):
                conditional = isinstance(
                    child,
                    (
                        ast.If,
                        ast.Try,
                        ast.TryStar,
                        ast.For,
                        ast.AsyncFor,
                        ast.While,
                        ast.With,
                        ast.AsyncWith,
                        ast.Match,
                        ast.ExceptHandler,
                    ),
                )
                self.conditional += conditional
                if isinstance(child, ast.ExceptHandler) and child.name:
                    self.bind(child.name, "unsupported_binding", child)
                super().generic_visit(child)
                self.conditional -= conditional

        visitor = Bindings()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = node.args
            for arg in [*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg]:
                if arg:
                    scope.bindings[arg.arg].append(("parameter", arg))
        for statement in node.body:
            visitor.visit(statement)
        scope.wildcard = "*" in scope.bindings
        return scope

    def enclosing(self, node):
        matches = (
            [
                s
                for s in self.scopes.values()
                if hasattr(s.node, "lineno") and s.node.lineno <= node.lineno <= s.node.end_lineno
            ]
            if hasattr(node, "lineno")
            else []
        )
        # Module has no lineno; nested scopes are considered from narrowest outward.
        return (
            min(matches, key=lambda s: s.node.end_lineno - s.node.lineno) if matches else self.root
        )


def recover_composition(
    repo_id,
    question,
    evidence,
    search,
    *,
    max_sources=12,
    max_hops=2,
    max_tokens=6000,
    max_search_calls=2,
    max_wall_ms=1000,
    clock=time.perf_counter,
):
    """Read AST declarations and unambiguous lexical/import references only.

    Limits include initial reads. The deadline is cooperative around DB/AST/search
    work, not preemption of a single operation. No target code is imported/run.
    """
    if not 1 <= max_sources <= 12 or not 0 <= max_hops <= 2:
        raise ValueError("Invalid composition source/hop limit")
    if not 1 <= max_tokens <= 6000 or not 0 <= max_search_calls <= 2 or not 0 < max_wall_ms <= 1000:
        raise ValueError("Invalid composition token/search/time limit")
    started = clock()
    deadline = started + max_wall_ms / 1000
    snapshot = db.repository(repo_id)["fingerprint"]
    output, reads, excluded, ambiguous, relationships = [], [], [], [], []
    seen, expanded = set(), set()
    files, modules = {}, defaultdict(set)
    queue = deque()
    used = searches = resolutions = 0
    omission_counts, ambiguity_counts = defaultdict(int), defaultdict(int)
    with db.connection() as connection:
        paths = [
            r[0]
            for r in connection.execute(
                "SELECT path FROM files WHERE repo_id=? AND path LIKE '%.py' ORDER BY path",
                (repo_id,),
            )
        ]
    for path in paths:
        parts = list(PurePosixPath(path).with_suffix("").parts)
        if parts[-1] == "__init__":
            parts.pop()
        for offset in range(len(parts)):
            modules[".".join(parts[offset:])].add(path)

    def running():
        return clock() < deadline

    def omit(reason, **data):
        omission_counts[reason] += 1
        if len(excluded) < 128:
            excluded.append({"reason": reason, **data})

    def uncertain(reason, **data):
        ambiguity_counts[reason] += 1
        if len(ambiguous) < 128:
            ambiguous.append({"reason": reason, **data})

    def load(path):
        if path in files:
            return files[path]
        if not running():
            omit("wall_time_budget", path=path)
            return None
        if len(files) >= 16:
            omit("parsed_file_budget", path=path)
            return None
        with db.connection() as connection:
            row = connection.execute(
                "SELECT content FROM files WHERE repo_id=? AND path=?", (repo_id, path)
            ).fetchone()
        if not row:
            uncertain("stored_source_unavailable", path=path)
            files[path] = None
            return None
        if len(row[0].encode()) > 500000:
            omit("parse_byte_budget", path=path)
            files[path] = None
            return None
        try:
            parsed = PythonFile(path, row[0])
        except (SyntaxError, RecursionError):
            uncertain("unsupported_python_syntax", path=path)
            parsed = None
        files[path] = parsed
        return parsed

    def module(name):
        candidates = sorted(modules.get(name, ()))
        if len(candidates) != 1:
            uncertain(
                "module_not_unique_or_unavailable", reference=name, candidate_paths=candidates[:8]
            )
            return None
        return load(candidates[0])

    def resolve(file, scope, expression, trail=()):
        nonlocal resolutions
        resolutions += 1
        if resolutions > 256 or not running():
            omit("resolution_budget" if resolutions > 256 else "wall_time_budget")
            return None
        text = ast.unparse(expression)
        key = (file.path, scope.owner, text)
        if key in trail or len(trail) >= 12:
            uncertain("binding_cycle_or_depth", path=file.path, reference=text)
            return None
        trail = (*trail, key)
        cursor = scope
        while cursor:
            if any(
                text == mutation or text.startswith(mutation + ".") for mutation in cursor.mutations
            ):
                uncertain("attribute_rebinding", path=file.path, reference=text)
                return None
            cursor = cursor.parent
        if isinstance(expression, ast.Attribute):
            # `import pkg.helpers` binds pkg, while establishing the named
            # submodule. Handle the explicit prefix without guessing exports.
            root = text.split(".")[0]
            owner = scope
            while owner and root not in owner.bindings:
                owner = owner.parent
            bindings = owner.bindings.get(root, []) if owner else []
            if owner and not owner.wildcard and len(bindings) == 1 and bindings[0][0] == "import":
                declaration, alias = bindings[0][1]
                if (
                    isinstance(declaration, ast.Import)
                    and not alias.asname
                    and (text == alias.name or text.startswith(alias.name + "."))
                ):
                    imported_file = module(alias.name)
                    if imported_file:
                        if text == alias.name:
                            return imported_file, imported_file.root, "module", imported_file.tree
                        remainder = ast.parse(text[len(alias.name) + 1 :], mode="eval").body
                        return resolve(imported_file, imported_file.root, remainder, trail)
            base = resolve(file, scope, expression.value, trail)
            if base and base[2] == "module":
                return resolve(
                    base[0], base[1], ast.Name(id=expression.attr, ctx=ast.Load()), trail
                )
            if base and base[2] == "definition" and isinstance(base[3], ast.ClassDef):
                if expression.attr not in base[0].scopes[base[3]].bindings:
                    uncertain("class_member_unavailable", path=file.path, reference=text)
                    return None
                return resolve(
                    base[0],
                    base[0].scopes[base[3]],
                    ast.Name(id=expression.attr, ctx=ast.Load()),
                    trail,
                )
            uncertain("dynamic_attribute_dispatch", path=file.path, reference=text)
            return None
        if not isinstance(expression, ast.Name):
            uncertain("dynamic_expression", path=file.path, reference=text[:160])
            return None
        name = expression.id
        cursor = scope
        while cursor:
            if cursor.wildcard:
                uncertain("wildcard_import", path=file.path, reference=name)
                return None
            bindings = cursor.bindings.get(name, [])
            if bindings:
                if len(bindings) != 1:
                    uncertain(
                        "rebound_or_multiple_bindings",
                        path=file.path,
                        reference=name,
                        lines=[
                            getattr(
                                v,
                                "lineno",
                                getattr(v[0], "lineno", None) if isinstance(v, tuple) else None,
                            )
                            for _, v in bindings
                        ][:8],
                    )
                    return None
                kind, node = bindings[0]
                if kind in {"definition", "assignment"}:
                    # Function-local writes after a reference do not establish its value.
                    if (
                        cursor is not file.root
                        and hasattr(expression, "lineno")
                        and node.lineno > expression.lineno
                    ):
                        uncertain("local_used_before_binding", path=file.path, reference=name)
                        return None
                    return file, cursor, kind, node
                if kind != "import":
                    uncertain(kind, path=file.path, reference=name)
                    return None
                declaration, alias = node
                if isinstance(declaration, ast.ImportFrom):
                    if declaration.level:
                        directory = PurePosixPath(file.path).parent
                        package = []
                        while str(directory / "__init__.py") in paths:
                            package.insert(0, directory.name)
                            directory = directory.parent
                        if declaration.level > len(package):
                            uncertain(
                                "relative_package_unavailable", path=file.path, reference=name
                            )
                            return None
                        base = package[: len(package) - declaration.level + 1]
                        imported = ".".join(
                            [
                                *base,
                                *([declaration.module] if declaration.module else []),
                                alias.name,
                            ]
                        )
                    else:
                        imported = ".".join(filter(None, [declaration.module, alias.name]))
                else:
                    imported = alias.name if alias.asname else alias.name.split(".")[0]
                target = module(imported) if imported in modules else None
                if target:
                    return target, target.root, "module", target.tree
                owner, _, member = imported.rpartition(".")
                target = module(owner) if owner else None
                if target:
                    return resolve(target, target.root, ast.Name(id=member, ctx=ast.Load()), trail)
                uncertain("unresolved_import", path=file.path, reference=imported)
                return None
            # A method's unqualified names do not close over class attributes.
            parent = cursor.parent
            if (
                parent
                and isinstance(parent.node, ast.ClassDef)
                and isinstance(cursor.node, (ast.FunctionDef, ast.AsyncFunctionDef))
            ):
                parent = parent.parent
            cursor = parent
        uncertain("unbound_or_external", path=file.path, reference=name)
        return None

    def item_for(file, scope, kind, node):
        first, last = node.lineno, node.end_lineno
        source = "\n".join(file.source.splitlines()[first - 1 : last])
        owner = scope.owner
        name = (
            node.name
            if kind == "definition"
            else ast.unparse(node.targets[0] if isinstance(node, ast.Assign) else node.target)
        )
        owner = name if owner == "<module>" else owner + "." + name
        with db.connection() as connection:
            records = [
                dict(r)
                for r in connection.execute(
                    "SELECT * FROM symbols WHERE repo_id=? AND path=? AND start_line=? AND end_line=? ORDER BY id",
                    (repo_id, file.path, first, last),
                )
            ]
        exact = [r for r in records if r["name"] == name]
        record = (exact or records or [{}])[0]
        sid = (
            record.get("id")
            or "composition:"
            + hashlib.sha256(f"{repo_id}:{file.path}:{first}:{last}".encode()).hexdigest()[:24]
        )
        return {
            **record,
            "id": sid,
            "repo_id": repo_id,
            "path": file.path,
            "name": name,
            "qualified": record.get("qualified", owner),
            "kind": record.get("kind", "constant" if kind == "assignment" else "function"),
            "start_line": first,
            "end_line": last,
            "source": source,
            "snapshot": snapshot,
            "composition_read": True,
            "read_extended": True,
            "declaration_kind": kind,
            "runtime_execution_proven": False,
        }

    def add(item, depth, reason, parent=None, reference=None, node=None, file=None, scope=None):
        nonlocal used
        key = (item["path"], item["start_line"], item["end_line"])
        edge = {
            "source": parent,
            "target": item["id"],
            "kind": reason,
            "reference": reference,
            "hop": depth,
            "path": item["path"],
            "start_line": item["start_line"],
            "end_line": item["end_line"],
            "runtime_execution_proven": False,
        }
        if parent and len(relationships) < 256:
            relationships.append(edge)
        if key in seen:
            return
        if depth > max_hops:
            omit("hop_budget", **edge)
            return
        if not running():
            omit("wall_time_budget", **edge)
            return
        cost = estimated_tokens(item["source"])
        if len(output) >= max_sources:
            omit("source_count_budget", **edge)
            return
        if cost > max_tokens - used:
            omit("source_token_budget", **edge)
            return
        seen.add(key)
        used += cost
        row = {
            **item,
            "reason": reason + "; declared source only, runtime execution not proven",
            "traversal": [
                *next((r.get("traversal", []) for r in output if r["id"] == parent), []),
                edge,
            ]
            if parent
            else [],
            "helper_for": [parent] if parent else [],
            "composition_hop": depth,
        }
        output.append(row)
        reads.append(
            {
                k: row[k]
                for k in ("id", "path", "start_line", "end_line", "reason", "composition_hop")
            }
        )
        if file and node:
            queue.append((row, depth, file, scope, node))

    def read_record(record, depth=0, reason="initial retrieved source"):
        if not running():
            omit("wall_time_budget", id=record["id"])
            return
        if not record["path"].endswith(".py"):
            add(record, depth, reason)
            return
        file = load(record["path"])
        if not file:
            return
        nodes = [
            n
            for n in ast.walk(file.tree)
            if isinstance(
                n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Assign, ast.AnnAssign)
            )
            and n.lineno == record["start_line"]
        ]
        if not nodes:
            # Keep exact stored source for a chunk; do not invent AST ownership.
            lines = file.source.splitlines()
            add(
                {
                    **record,
                    "source": "\n".join(lines[record["start_line"] - 1 : record["end_line"]]),
                    "composition_read": True,
                    "read_extended": True,
                    "snapshot": snapshot,
                },
                depth,
                reason,
            )
            return
        node = max(nodes, key=lambda n: n.end_lineno)
        own = file.enclosing(node)
        if own.node is node:
            own = own.parent
        kind = (
            "definition"
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            else "assignment"
        )
        add(
            item_for(file, own or file.root, kind, node),
            depth,
            reason,
            node=node,
            file=file,
            scope=own or file.root,
        )

    named_assignments = list(
        dict.fromkeys(
            [
                *re.findall(r"\b[A-Z_][A-Z_0-9]{3,}\b", question),
                *sorted(symbol_references(question)),
            ]
        )
    )
    for record in evidence:
        if record["path"].endswith(".py") and running():
            load(record["path"])
    root_reads = set()
    for name in named_assignments:
        candidates = []
        for file in list(files.values()):
            if file is None or not running() or "." in name:
                continue
            bindings = file.root.bindings.get(name, [])
            if not bindings or not any(kind == "assignment" for kind, _ in bindings):
                continue
            resolved = resolve(file, file.root, ast.Name(id=name, ctx=ast.Load()))
            if resolved and resolved[2] == "assignment":
                candidates.append(resolved)
        if len(candidates) > 1:
            uncertain(
                "question_assignment_not_unique",
                reference=name,
                candidate_paths=[candidate[0].path for candidate in candidates],
            )
        elif candidates:
            file, scope, kind, node = candidates[0]
            add(
                item_for(file, scope, kind, node),
                0,
                "question-named assignment declaration",
                node=node,
                file=file,
                scope=scope,
            )
            root_reads.add(name)
    for record in evidence:
        if not running():
            omit("wall_time_budget", id=record["id"])
            break
        read_record(record)

    # Ranked follow-up searches are limited; module/name resolution is a bounded
    # exact lookup against the stored files, never a fuzzy dispatch choice.
    queries = list(
        dict.fromkeys(
            [
                *re.findall(r"\b[A-Z_][A-Z_0-9]{3,}\b", question),
                *sorted(symbol_references(question)),
            ]
        )
    )
    for query in queries:
        if query in root_reads:
            continue
        if searches >= max_search_calls or not running():
            break
        found, _, _ = search(repo_id, query, mode="lexical", limit=4, hops=0)
        searches += 1
        for record in found:
            qualified = record.get("qualified", "").casefold()
            if qualified == query.casefold() or qualified.endswith("." + query.casefold()):
                read_record(record, reason="question-named declaration lookup")

    while queue and running() and resolutions <= 256:
        caller, depth, file, scope, node = queue.popleft()
        key = (file.path, node.lineno, node.end_lineno)
        if key in expanded:
            continue
        expanded.add(key)
        references, calls = [], []

        class References(ast.NodeVisitor):
            def visit_Call(self, call):
                references.append((call.func, "call_target"))
                calls.append(
                    {
                        "line": call.lineno,
                        "callee": ast.unparse(call.func)[:160],
                        "arguments": [
                            {"position": i, "expression": ast.unparse(arg)[:160]}
                            for i, arg in enumerate(call.args)
                        ],
                        "keywords": [
                            {"name": k.arg, "expression": ast.unparse(k.value)[:160]}
                            for k in call.keywords
                        ],
                    }
                )
                for value in [*call.args, *(k.value for k in call.keywords)]:
                    self.visit(value)

            def visit_Attribute(self, value):
                references.append((value, "referenced_binding"))

            def visit_Name(self, value):
                if isinstance(value.ctx, ast.Load):
                    references.append((value, "referenced_binding"))

            def visit_Lambda(self, value):
                uncertain("lambda_scope_not_resolved", path=file.path, line=value.lineno)

        visitor = References()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            for statement in node.body:
                visitor.visit(statement)
        else:
            visitor.visit(node.value)
        caller["composition_calls"] = calls[:24]
        # Declarations (especially named configuration values) precede ordinary
        # callable reads. This ordering is generic and does not read QA labels.
        refs = sorted(
            enumerate(references),
            key=lambda pair: (not bool(re.search(r"[A-Z_]{4,}", ast.unparse(pair[1][0]))), pair[0]),
        )
        for _, (expression, relation) in refs:
            if not running():
                omit("wall_time_budget", id=caller["id"])
                break
            local = file.enclosing(expression)
            resolved = resolve(file, local, expression)
            if not resolved or resolved[2] == "module":
                continue
            target_file, target_scope, kind, target_node = resolved
            # Reading a nested body already contained in the caller adds no source.
            if (
                target_file is file
                and node.lineno <= target_node.lineno <= target_node.end_lineno <= node.end_lineno
            ):
                continue
            item = item_for(target_file, target_scope, kind, target_node)
            add(
                item,
                depth + 1,
                relation if kind != "assignment" else "assignment_declaration",
                parent=caller["id"],
                reference=ast.unparse(expression),
                node=target_node,
                file=target_file,
                scope=target_scope,
            )
    elapsed = (clock() - started) * 1000
    if queue and not running():
        omit("wall_time_budget", pending_expansions=len(queue))
    return output, {
        "variant": "composition_reads_v1",
        "snapshot": snapshot,
        "source_reads": reads,
        "relationships": relationships,
        "ambiguous_identifiers": ambiguous,
        "omissions": excluded,
        "omission_counts": dict(omission_counts),
        "ambiguity_counts": dict(ambiguity_counts),
        "omitted_diagnostic_rows": max(0, sum(omission_counts.values()) - len(excluded))
        + max(0, sum(ambiguity_counts.values()) - len(ambiguous)),
        "limits": {
            "sources": max_sources,
            "hops": max_hops,
            "source_tokens": max_tokens,
            "search_calls": max_search_calls,
            "wall_ms": max_wall_ms,
            "parsed_files": 16,
            "parse_bytes_per_file": 500000,
            "resolutions": 256,
        },
        "used_source_tokens": used,
        "search_calls": searches,
        "parsed_files": len(files),
        "resolution_count": resolutions,
        "elapsed_ms": round(elapsed, 3),
        "wall_budget_exceeded": elapsed >= max_wall_ms,
        "runtime_execution_proven": False,
    }
