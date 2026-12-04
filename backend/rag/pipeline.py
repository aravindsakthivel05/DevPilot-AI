import ast
import json
import os
import re
import textwrap
import time
from collections import Counter, defaultdict
from contextvars import ContextVar

import httpx

from .. import db
from ..config import provider_settings
from ..embedding_policy import SQL_KINDS, eligible
from ..evidence import excerpt
from ..providers import (
    ANSWER_PROMPT_VERSION,
    answer_output_tokens,
    answer_request,
    context_window,
    embedding_signature,
    generate,
)
from ..question_analysis import analyze_query, answer_aspects, code_query, symbol_references
from ..search import indexed_candidates
from ..test_links import is_test_path
from .context import role
from .embeddings import embed
from .fusion import fuse
from .graph_retrieval import relationship_weight
from .lexical import bm25
from .question_budget import CURRENT as QUESTION_BUDGET
from .question_budget import question_scope
from .reranker import rerank, structural_score
from .settings import settings
from .tokenization import stem
from .vector_store import LocalVectorStore

TRACE = ContextVar("devpilot_retrieval_trace", default=None)
RETRIEVAL_VERSION = "2026-10-06-requirement-context-v6"

SYMBOL_REFERENCE = re.compile(r"\b[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+\b")

EXTERNAL_STATE_PATTERNS = (
    re.compile(r"\b(?:tomorrow|next time)\b", re.I),
    re.compile(r"\bmy\b.{0,80}\b(?:running|deployed|private|laptop|shell|production)\b", re.I),
    re.compile(
        r"\b(?:current|currently|now)\b.{0,80}\b(?:deployment|deployed|database|shell|session|jvm|runtime|production)\b",
        re.I,
    ),
    re.compile(r"\bproduction\b.{0,80}\b(?:next|actual|currently|now)\b", re.I),
)


def asks_external_state(question):
    """Identify explicit live/private/future facts a source snapshot cannot establish."""
    return any(pattern.search(question) for pattern in EXTERNAL_STATE_PATTERNS)


STOP = {
    "the",
    "a",
    "an",
    "in",
    "is",
    "to",
    "of",
    "and",
    "for",
    "how",
    "what",
    "does",
    "this",
    "with",
    "where",
    "which",
    "it",
    "are",
    "from",
    "can",
    "i",
    "on",
    "that",
    "during",
    "happens",
    "first",
    "after",
    "before",
    "still",
    "then",
    "once",
    "if",
    "when",
    "while",
    "attempt",
    "into",
    "whose",
    "be",
    "was",
    "were",
    "as",
    "by",
}


def tokens(text):
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    normalized = []
    for term in re.findall(r"[a-z0-9]+", text.lower()):
        if term in STOP or len(term) <= 1:
            continue
        term = stem(term)
        if len(term) > 1:
            normalized.append(term)
    return normalized


def explicit_symbol_references(question):
    """Find code identifiers the user actually named, rather than terms in snippets."""
    return symbol_references(question)


def is_multi_stage(question):
    """Investigate distinct obligations regardless of question length."""
    return len(answer_aspects(question)) > 1 or bool(
        re.search(
            r"\b(?:trace|walk through|hand off|delegate|delegates|delegation|progress|flows|flow)\b",
            question,
            re.I,
        )
    )


def check_citations(text, evidence_count):
    """Check citation placement and bounds; this does not establish factual support."""
    citations = [int(x) for x in re.findall(r"\[(\d+)\]", text)]
    invalid = sorted({i for i in citations if i < 1 or i > evidence_count})
    uncited = [
        paragraph[:160]
        for paragraph in re.split(r"\n\s*\n", text.strip())
        if paragraph.strip() and not re.search(r"\[\d+\]", paragraph)
    ]
    uncited_sentences = [
        sentence[:160]
        for paragraph in re.split(r"\n\s*\n", text.strip())
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z])", paragraph.strip())
        if sentence.strip() and not re.search(r"\[\d+\]", sentence)
    ]
    return {
        "invalid": invalid,
        "has_citations": bool(citations),
        "uncited_paragraphs": uncited,
        "uncited_sentences": uncited_sentences,
        "reference_section": bool(
            re.search(r"(?im)^\s*(references|sources)\s*:", text)
            or re.search(r"(?m)^\s*\[\d+\]\s+\w", text)
        ),
        "entailment_checked": False,
    }


def answer_focus_warning(question, text):
    """Reject obvious wrong-target and unsolicited-repair answers before display."""
    for reference in explicit_symbol_references(question):
        method = reference.rsplit(".", 1)[-1]
        if not re.search(rf"(?<!\w){re.escape(method)}(?!\w)", text, re.I):
            return f"Model answer did not address the named symbol {reference}."
    if not re.search(r"\b(?:fix|change|modify|patch|improve|implement)\b", question, re.I):
        if re.search(
            r"(?i)\b(?:to fix|the fix is|should (?:modify|change|add|remove)|"
            r"modification is needed|make sure .* is (?:imported|defined))\b",
            text,
        ):
            return "Model proposed a code change although the question requested an explanation."
    return None


def anchor_named_symbols(question, text):
    """Compatibility helper: never insert a symbol the model did not establish."""
    return text


def generation_context(repo_id, question, evidence, *, reserve_tokens=0):
    """Preserve per-aspect helpers with original line mappings and a token budget."""
    from .omission_review import enabled as review_enabled
    from .source_checklist import build_checklist, enabled
    from .source_checklist import prompt_cost as checklist_cost

    use_checklist = enabled()
    use_snapshot = use_checklist or review_enabled()
    snapshot = db.repository(repo_id)["fingerprint"] if use_snapshot else None
    records = {r["id"]: r for r in db.symbols_by_ids(repo_id, [e["id"] for e in evidence])}
    for item in evidence:
        if item.get("composition_read"):
            # AST declarations may be absent from the symbol index, or narrower
            # than an indexed owner. Never replace their stored-file coordinates.
            records[item["id"]] = {**records.get(item["id"], {}), **item}
    with db.connection() as connection:
        ids = list(records)
        chunks = (
            {
                row["id"]: json.loads(row["metadata"])
                for row in connection.execute(
                    "SELECT id,metadata FROM chunks WHERE repo_id=? AND id IN ("
                    + ",".join("?" for _ in ids)
                    + ")",
                    (repo_id, *ids),
                )
            }
            if ids
            else {}
        )
    references = explicit_symbol_references(question)
    aspects = answer_aspects(question)
    indexed = list(enumerate(evidence, 1))
    selected = []

    def add(pair):
        if pair and pair[1]["id"] not in {item["id"] for _, item in selected}:
            selected.append(pair)

    def is_implementation(pair):
        record = records.get(pair[1]["id"], pair[1])
        return (
            record.get("kind") in ("function", "method", "constructor", "macro")
            and not is_test_path(record["path"])
            and (
                record.get("kind") == "macro"
                or "{" in record.get("source", "")
                or record["path"].endswith(".py")
            )
        )

    for pair in indexed:
        if any(
            pair[1]["qualified"].lower().endswith("." + ref) or pair[1]["qualified"].lower() == ref
            for ref in references
        ):
            add(pair)
    for pair in indexed:
        if pair[1].get("ontology_witness"):
            add(pair)
    for pair in indexed:
        if pair[1].get("composition_read") and pair[1].get("reason", "").startswith(
            "question-named assignment declaration"
        ):
            add(pair)
    primary = [pair for pair in indexed if is_implementation(pair)][:2]
    for pair in primary:
        add(pair)
    for pair in indexed:
        if pair[1].get("composition_read") and pair[1].get("composition_hop", 0) > 0:
            add(pair)
    primary_ids = {pair[1]["id"] for pair in primary}
    helpers = [pair for pair in indexed if primary_ids & set(pair[1].get("helper_for", []))]
    for pair in helpers[:3]:
        add(pair)

    def context_score(pair, aspect):
        record = records.get(pair[1]["id"], pair[1])
        terms = set(tokens(aspect))
        body_terms = set(tokens(executable_source(record)))
        name_hits = len(terms & set(tokens(pair[1]["qualified"])))
        score = 3 * name_hits + len(terms & body_terms) / max(1, len(body_terms) ** 0.4)
        if record.get("kind") in ("class", "interface", "module"):
            score *= 0.3
        if is_test_path(record["path"]) and not re.search(r"\btests?\b", question, re.I):
            score *= 0.1
        if is_implementation(pair):
            score += 2
        return score

    for aspect in aspects:
        ranked = sorted(
            indexed, key=lambda pair: (context_score(pair, aspect), -pair[0]), reverse=True
        )
        if ranked:
            add(ranked[0])
    for pair in indexed:
        if is_implementation(pair):
            add(pair)
    for pair in indexed:
        add(pair)
    selected = selected[:8]
    output_tokens = answer_output_tokens(aspects)
    # Line-numbered JSON and metadata need substantial space beyond source text.
    budget = min(
        int(os.environ.get("DEVPILOT_SOURCE_TOKEN_BUDGET", "4096")),
        max(128, (context_window() - output_tokens - 1500 - max(0, reserve_tokens)) // 2),
    )
    source_budget = budget
    context = []
    for index, (number, metadata) in enumerate(selected):
        if budget < 128:
            break
        record = records.get(metadata["id"], metadata)
        if metadata.get("read_extended"):
            record = {**record, "source": metadata["source"], "start_line": metadata["start_line"]}
        if not record.get("source"):
            continue
        from ..evidence import estimated_tokens

        remaining = len(selected) - index
        complete_cost = sum(estimated_tokens(line + "\n") for line in record["source"].splitlines())
        # Give complete small definitions their actual cost. Primary definitions
        # may use most of the budget; unrelated snippets cannot force equal slices.
        ceiling = int(budget * (0.7 if index < 2 and remaining > 1 else 0.5))
        allowance = max(1, min(complete_cost, max(budget // remaining, ceiling)))
        item = excerpt(record, question, allowance)
        if not item["source"]:
            continue
        budget -= item["estimated_source_tokens"]
        from .behavior import behavior_table

        facts = behavior_table(record, item, limit=8, question=question) if index < 2 else []
        # Tables repeat source text: account for them in the same context budget.
        while facts and estimated_tokens(json.dumps(facts)) > min(
            800, max(0, budget - 128 * (remaining - 1))
        ):
            facts.pop()
        budget -= estimated_tokens(json.dumps(facts)) if facts else 0
        facts.sort(key=lambda row: row["start_line"])
        context.append(
            {
                **metadata,
                **item,
                "citation_number": number,
                "evidence_role": role(metadata),
                "relationships": chunks.get(metadata["id"], {}).get("relationships", [])[:20],
                "public_aliases": metadata.get("public_aliases", []),
                "behavior_table": facts,
                **({"snapshot": snapshot} if use_snapshot else {}),
            }
        )
    # Budget the actual prompt serialization as well as code excerpts. Retain
    # the primary implementation first; trim repeated syntax tables and the
    # lowest-priority sources before a predictable over-budget model request.
    while context:
        payload, *_ = answer_request(question, context)
        prompt_cost = sum(estimated_tokens(m["content"]) for m in payload["messages"])
        checklist_budget_ok = True
        if use_checklist:
            source_cost = sum(
                item["estimated_source_tokens"]
                + (
                    estimated_tokens(json.dumps(item["behavior_table"]))
                    if item["behavior_table"]
                    else 0
                )
                for item in context
            )
            checklist_budget_ok = (
                source_cost + checklist_cost(build_checklist(question, context)) <= source_budget
            )
        if (
            checklist_budget_ok
            and prompt_cost + output_tokens + 256 + max(0, reserve_tokens) <= context_window()
        ):
            break
        tables = [item for item in reversed(context) if item.get("behavior_table")]
        if tables:
            tables[0]["behavior_table"].pop()
        elif len(context) > 1:
            context.pop()
        else:
            # Keep valid source coordinates; no silent slicing through guards.
            allowance = max(1, context[0]["estimated_source_tokens"] * 3 // 4)
            record = records.get(context[0]["id"], context[0])
            smaller = excerpt(record, question, allowance)
            if not smaller["source"] or smaller["source"] == context[0]["source"]:
                if use_checklist:
                    context.clear()
                break
            context[0].update(smaller)
    return context


def executable_source(symbol):
    """Remove a Python symbol's leading docstring from generation context."""
    source = symbol["source"]
    if not symbol["path"].endswith(".py"):
        return source
    dedented = textwrap.dedent(source)
    try:
        tree = ast.parse(dedented)
    except SyntaxError:
        return source
    if not tree.body or not isinstance(
        tree.body[0], (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
    ):
        return source
    node = tree.body[0]
    if not node.body or not isinstance(node.body[0], ast.Expr):
        return source
    doc = node.body[0]
    if not isinstance(doc.value, ast.Constant) or not isinstance(doc.value.value, str):
        return source
    lines = dedented.splitlines(keepends=True)
    return "".join(lines[: doc.lineno - 1] + lines[doc.end_lineno :])


def retrieve(repo_id, question, mode="hybrid", limit=8, hops=2, overrides=None):
    if mode != "lexical" or os.environ.get("DEVPILOT_RETRIEVAL_CACHE", "1").lower() not in (
        "1",
        "true",
        "yes",
    ):
        return _retrieve(repo_id, question, mode, limit, hops, overrides)
    from . import retrieval_cache

    started = time.perf_counter()
    state = retrieval_cache.identity(repo_id)
    config = json.dumps(
        {
            "settings": settings(),
            "overrides": overrides,
            "reranker": os.environ.get("DEVPILOT_NEURAL_RERANKER", ""),
        },
        sort_keys=True,
    )
    tail = (question, limit, hops, config, RETRIEVAL_VERSION)
    cached = retrieval_cache.get((state, tail)) if state else None
    if cached is not None:
        result, trace = cached
        trace["cached_original_timings_ms"] = trace.pop("timings_ms", {})
        trace["timings_ms"] = {"retrieval": round((time.perf_counter() - started) * 1000, 3)}
        trace["cache_hit"] = True
        TRACE.set(trace)
        return result
    result = _retrieve(repo_id, question, mode, limit, hops, overrides)
    # Never bind results to a state that changed during retrieval. Initial FTS
    # warming may therefore need one extra read before reuse.
    after = retrieval_cache.identity(repo_id)
    if after and state == after and result[1] is None:
        retrieval_cache.put((after, tail), (result, TRACE.get()))
    return result


def _retrieve(repo_id, question, mode="hybrid", limit=8, hops=2, overrides=None):
    started = time.perf_counter()
    cfg_weights = settings()
    if overrides:
        for key, value in overrides.items():
            if key not in cfg_weights:
                raise ValueError("Unknown retrieval setting")
            if key == "rerank":
                if not isinstance(value, bool):
                    raise ValueError("rerank must be boolean")
            elif key == "candidate_limit" and (
                not isinstance(value, int) or isinstance(value, bool) or not 10 <= value <= 100
            ):
                raise ValueError("candidate_limit must be an integer from 10 to 100")
            elif not isinstance(value, (int, float)) or not 0 <= value <= 100:
                raise ValueError("Invalid retrieval override")
            cfg_weights[key] = value
    search_question = code_query(question)
    candidate_ids, rows, graph, stats = indexed_candidates(repo_id, search_question, tokens)
    trace = {
        "question": question,
        "query_analysis": analyze_query(question),
        "expanded_query": search_question,
        "mode": mode,
        "hops": hops,
        "settings": cfg_weights,
        "lexical_candidates": [],
        "semantic_candidates": [],
        "graph_seeds": [],
        "graph_expanded": [],
        "fused_candidates": [],
        "reranked_candidates": [],
        "timings_ms": {},
    }
    TRACE.set(trace)
    lookup = {row["id"]: row for row in rows}
    query = Counter(tokens(search_question))
    references = explicit_symbol_references(question)
    legacy_requested = bool(re.search(r"\b(?:v1|legacy|deprecated)\b", question, re.I))
    tests_requested = bool(re.search(r"\b(?:tests?|regression|benchmarks?)\b", question, re.I))
    exact_ids = {
        row["id"]
        for row in rows
        if any(
            row["qualified"].lower() == ref
            or row["qualified"].lower().endswith("." + ref)
            or any(alias.lower() == ref for alias in row.get("public_aliases", []))
            for ref in references
        )
    }
    # FTS supplies a bounded candidate set. Re-rank with repository-local
    # statistics so adding another repository does not change its BM25 scores.
    name_candidates = sorted(
        (row for row in rows if set(row["_name_tokens"]) & query.keys()),
        key=lambda row: len(set(row["_name_tokens"]) & query.keys()),
        reverse=True,
    )[:512]
    ids = list(
        dict.fromkeys([*candidate_ids, *sorted(exact_ids), *[row["id"] for row in name_candidates]])
    )
    records = {row["id"]: row for row in db.symbols_by_ids(repo_id, ids)}
    scores = {}
    for sid in ids:
        row = lookup[sid]
        record = records[sid]
        terms = Counter(
            tokens(record["qualified"] + " " + record["docstring"] + " " + record["source"])
        )
        length = row.get("length") or sum(terms.values())
        score = bm25(query, terms, length, len(rows), stats["df"], stats["average_length"])
        name_tokens = set(row["_name_tokens"])
        if name_tokens:
            score += 2.5 * len(name_tokens & query.keys()) / len(name_tokens)
        if re.search(r"(?<!\w)" + re.escape(row["name"]) + r"(?!\w)", question, re.I):
            score += 5
        owner = row["qualified"].rsplit(".", 1)[0].rsplit(".", 1)[-1]
        if len(owner) > 3 and re.search(r"\b" + re.escape(owner) + r"\b", question, re.I):
            score += 3
        if row["kind"] in ("parameter", "variable", "constant"):
            score *= 0.2
        if row["kind"] == "document" and not re.search(
            r"\b(?:config|configuration|document|readme|manifest)\b", question, re.I
        ):
            score *= 0.35
        elif row["kind"] == "module":
            score *= 0.65
        elif row["kind"] in ("class", "interface", "enum"):
            score *= 0.75
        if is_test_path(row["path"]) and not tests_requested:
            score *= 0.15
        if not legacy_requested and ("/v1/" in row["path"] or "/deprecated/" in row["path"]):
            score *= 0.25
        if sid in exact_ids:
            score += cfg_weights["exact_boost"]
        if score > 0:
            scores[sid] = score
    lexical_done = time.perf_counter()
    lexical = sorted(scores, key=lambda sid: (-scores[sid], lookup[sid]["qualified"], sid))
    semantic = []
    warning = None
    cfg = provider_settings()
    if (
        cfg["embedding_model"]
        and mode in ("hybrid", "semantic")
        and (mode == "semantic" or cfg_weights["semantic_weight"] > 0)
    ):
        with db.connection() as c:
            vectors = c.execute(
                "SELECT e.* FROM embeddings e JOIN symbols s ON e.symbol_id=s.id WHERE s.repo_id=? AND e.model=? AND e.signature=? AND s.kind IN ("
                + SQL_KINDS
                + ")",
                (repo_id, cfg["embedding_model"], embedding_signature()),
            ).fetchall()
        expected_vectors = sum(eligible(row) for row in rows)
        if len(vectors) != expected_vectors:
            warning = f"Embedding coverage is incomplete for the configured provider/model revision ({len(vectors)}/{expected_vectors} dense candidates); using lexical/graph retrieval."
            vectors = []
        if vectors:
            try:
                vector = embed([question], purpose="query")[0]
                dimensions = {len(json.loads(v["vector"])) for v in vectors}
                if dimensions != {len(vector)}:
                    raise ValueError(
                        "Stored embedding dimensions do not match the query; rebuild embeddings."
                    )
                vector_results = LocalVectorStore(
                    [(v["symbol_id"], json.loads(v["vector"])) for v in vectors]
                ).search(vector, len(vectors))
                semantic = [sid for sid, _ in vector_results]
                trace["semantic_candidates"] = [
                    {"id": sid, "similarity": score} for sid, score in vector_results[:50]
                ]
            except Exception as e:
                warning = str(e)
    semantic_done = time.perf_counter()
    semantic_scores = dict(vector_results) if semantic else {}
    graph_scores = {}
    if mode == "semantic" and not semantic:
        raise ValueError(
            "Semantic mode requires configured embeddings and a successfully embedded repository."
        )
    if mode == "semantic":
        seeds = semantic[:limit]
        fused = {sid: 1 / (60 + i) for i, sid in enumerate(semantic)}
    else:
        fused, channels = fuse(
            {"lexical": lexical, "semantic": semantic},
            {"lexical": cfg_weights["lexical_weight"], "semantic": cfg_weights["semantic_weight"]},
        )
        for sid in list(fused):
            symbol = lookup[sid]
            if not legacy_requested and (
                "/v1/" in symbol["path"] or "/deprecated/" in symbol["path"]
            ):
                fused[sid] *= 0.25
        if cfg_weights["lexical_weight"] > 0:
            for sid in exact_ids:
                fused[sid] += 0.1
        direct_count = (
            max(3, limit // 2)
            if mode == "graph" or (mode == "hybrid" and is_multi_stage(question))
            else limit
        )
        pool = sorted(fused, key=fused.get, reverse=True)[: cfg_weights["candidate_limit"]]
        if cfg_weights["rerank"]:
            pool = rerank(
                pool, lookup, fused, question, references, cfg_weights["structural_weight"]
            )
        seeds = pool[:direct_count]
    fusion_done = time.perf_counter()
    reasons = {
        sid: "semantic match" if mode == "semantic" else "symbol / text match" for sid in seeds
    }
    paths = {sid: [] for sid in seeds}
    selected = set(seeds)
    if mode in ("hybrid", "graph") and cfg_weights["graph_weight"] > 0:
        adjacent = defaultdict(list)
        for e in graph:
            adjacent[e["source"]].append((e["target"], e))
            adjacent[e["target"]].append((e["source"], e))
        frontier = list(seeds)
        for depth in range(hops):
            candidates = {}
            for sid in frontier:
                for target, edge in adjacent[sid]:
                    if target in selected or target not in lookup:
                        continue
                    # Containment fan-out is bounded. Prefer call/import/inheritance evidence.
                    weight = relationship_weight(edge, sid) * cfg_weights["graph_weight"]
                    score = fused.get(sid, 0.01) * weight / (depth + 1) + fused.get(target, 0) * 0.3
                    if target not in candidates or score > candidates[target][0]:
                        candidates[target] = (score, sid, edge)
            frontier = []
            for target, (score, sid, edge) in sorted(
                candidates.items(), key=lambda kv: kv[1][0], reverse=True
            )[:limit]:
                selected.add(target)
                frontier.append(target)
                graph_scores[target] = score
                fused[target] = max(fused.get(target, 0), score)
                reasons[target] = f"{edge['kind']} relationship with {lookup[sid]['name']}"
                paths[target] = paths[sid] + [edge]
    graph_done = time.perf_counter()
    pool = list(
        dict.fromkeys(
            [
                *seeds,
                *sorted(selected - set(seeds), key=lambda sid: fused.get(sid, 0), reverse=True),
                *(pool if mode != "semantic" else []),
            ]
        )
    )[: cfg_weights["candidate_limit"]]
    neural = None
    if os.environ.get("DEVPILOT_NEURAL_RERANKER") and mode in ("lexical", "hybrid"):
        from .neural_reranker import rank

        try:
            candidates = db.symbols_by_ids(repo_id, pool)
            if not tests_requested:
                candidates = [s for s in candidates if not is_test_path(s["path"])]
            neural = rank(question, candidates)
            if neural:
                pool.sort(key=lambda sid: -neural.get(sid, -1e9))
            trace["neural_reranker"] = {
                "model": os.environ["DEVPILOT_NEURAL_RERANKER"],
                "scores": neural,
            }
        except (ImportError, ValueError, OSError) as exc:
            warning = "Local neural reranker unavailable: " + type(exc).__name__
            trace["neural_reranker"] = {"status": "unavailable", "error_type": type(exc).__name__}
    ranked = (
        rerank(pool, lookup, fused, question, references, cfg_weights["structural_weight"])
        if cfg_weights["rerank"] and mode != "semantic" and not neural
        else pool
    )[:limit]
    if mode in ("lexical", "hybrid") and cfg_weights["lexical_weight"] > 0:
        implementation = analyze_query(question)["type"] not in (
            "architecture",
            "repository_summary",
            "dependency",
        )
        protected = [sid for sid in lexical if sid in exact_ids]
        if implementation and not tests_requested and not neural:
            protected += [
                sid
                for sid in lexical
                if lookup[sid]["kind"] in ("function", "method", "constructor")
                and not is_test_path(lookup[sid]["path"])
            ][: max(1, limit // (4 if neural else 2))]
        ranked = list(dict.fromkeys([*protected, *ranked]))[:limit]
        trace["protected_lexical"] = protected
    for sid in ranked:
        reasons.setdefault(sid, "fused lexical / semantic candidate")
        paths.setdefault(sid, [])
    rerank_done = time.perf_counter()
    trace["lexical_candidates"] = [{"id": sid, "score": scores[sid]} for sid in lexical[:50]]
    trace["graph_seeds"] = seeds
    trace["graph_expanded"] = [
        {"id": sid, "path": paths.get(sid, [])} for sid in selected - set(seeds)
    ]
    trace["fused_candidates"] = [{"id": sid, "score": fused.get(sid, 0)} for sid in pool]
    trace["reranked_candidates"] = ranked
    trace["timings_ms"] = {
        "lexical": round((lexical_done - started) * 1000, 3),
        "semantic": round((semantic_done - lexical_done) * 1000, 3),
        "fusion_and_seed_reranking": round((fusion_done - semantic_done) * 1000, 3),
        "graph": round((graph_done - fusion_done) * 1000, 3),
        "reranking": round((rerank_done - graph_done) * 1000, 3),
    }
    evidence = []
    budget = 24000
    full_records = {s["id"]: s for s in db.symbols_by_ids(repo_id, ranked)}
    for sid in ranked:
        s = dict(full_records[sid])
        s["public_aliases"] = lookup[sid].get("public_aliases", [])
        source = s["source"][: min(5000, budget)]
        if not source:
            break
        budget -= len(source)
        s["source"] = source
        s.update(
            score=round(fused.get(sid, 0), 5),
            component_scores={
                "lexical": scores.get(sid, 0),
                "semantic": semantic_scores.get(sid, 0),
                "graph": graph_scores.get(sid, 0),
                "structural": structural_score(s, question, references),
                "final": fused.get(sid, 0)
                + (
                    cfg_weights["structural_weight"] * structural_score(s, question, references)
                    if cfg_weights["rerank"] and mode != "semantic"
                    else 0
                ),
            },
            retrieval_sources=(
                ["lexical"]
                if mode != "semantic" and cfg_weights["lexical_weight"] > 0 and sid in scores
                else []
            )
            + (["semantic"] if sid in semantic_scores else [])
            + (["graph"] if paths[sid] else []),
            reason=reasons[sid],
            traversal=paths[sid],
            truncated=len(source) < len(full_records[sid]["source"]),
        )
        evidence.append(s)
    trace["timings_ms"]["context_records"] = round((time.perf_counter() - rerank_done) * 1000, 3)
    trace["timings_ms"]["retrieval"] = round((time.perf_counter() - started) * 1000, 3)
    return evidence, warning, bool(semantic)


@question_scope
def answer(repo_id, question, mode="hybrid", limit=8, hops=2, use_model=True, use_ontology=False):
    TRACE.set(None)
    start = time.perf_counter()
    if asks_external_state(question):
        return dict(
            answer="The indexed source snapshot cannot establish that live, private, or future value. Check the running system, its configuration, or its logs for the actual result.",
            evidence=[],
            mode=mode,
            semantic_used=False,
            generated=False,
            abstained=True,
            claims=[],
            confidence="insufficient",
            missing_information=["Live/private/future state is outside the source snapshot."],
            related_symbols=[],
            verification="not_executed",
            citation_check=check_citations("", 0),
            warning=None,
            usage={},
            elapsed_ms=round((time.perf_counter() - start) * 1000),
            snapshot=db.repository(repo_id)["fingerprint"],
            model=provider_settings()["model"] or None,
            answer_prompt_version=ANSWER_PROMPT_VERSION,
            retrieval_version=RETRIEVAL_VERSION,
        )
    evidence, warning, semantic = retrieve(repo_id, question, mode, limit, hops)
    return answer_from_evidence(
        repo_id,
        question,
        evidence,
        warning,
        semantic,
        mode,
        use_model,
        start,
        source_limit=limit,
        use_ontology=use_ontology,
    )


def read_selected_evidence(repo_id, question, evidence, *, source_limit=None, search=None):
    """Shared post-selection read stage, also usable by source-only diagnostics."""
    search = retrieve if search is None else search
    composition = os.environ.get("DEVPILOT_QA_COMPOSITION_READS", "0").lower() in (
        "1",
        "true",
        "yes",
    )
    obligation = os.environ.get("DEVPILOT_QA_CROSSFILE_READS", "0").lower() in ("1", "true", "yes")
    if composition and obligation:
        raise ValueError("Declare composition and legacy cross-file reads as separate experiments")
    if composition or obligation:
        if composition:
            from .composition_reads import recover_composition as recover
        else:
            from .obligation_reads import recover_obligation_guided as recover
        return recover(
            repo_id,
            question,
            evidence,
            search,
            max_sources=12,
            max_hops=2,
            max_tokens=6000,
            max_search_calls=2,
            max_wall_ms=1000,
        )
    from .investigation import recover

    return recover(
        repo_id,
        question,
        evidence,
        search,
        limit=source_limit if source_limit is not None else min(16, len(evidence)),
    )


@question_scope
def answer_from_evidence(
    repo_id,
    question,
    evidence,
    warning,
    semantic,
    mode,
    use_model=True,
    start=None,
    *,
    source_limit=None,
    fixed_evidence=False,
    use_ontology=False,
):
    """Apply the same answer and citation policy to direct or orchestrated retrieval."""
    if start is None:
        start = time.perf_counter()
    from .omission_review import enabled as omission_enabled
    from .omission_review import progress_key, validate_settings

    validate_settings()
    retrieved_evidence = list(evidence)
    selected_evidence = list(evidence)
    investigation = None
    stage_times = {"initial_retrieval_ms": round((time.perf_counter() - start) * 1000)}
    reading_started = time.perf_counter()
    if evidence and use_model and provider_settings()["model"] and not fixed_evidence:
        from .source_selection import select

        primary_trace = TRACE.get()
        try:
            evidence, selection = select(repo_id, question, evidence)
            selected_evidence = list(evidence)
            evidence, investigation = read_selected_evidence(
                repo_id, question, evidence, source_limit=source_limit
            )
            investigation["source_selection"] = selection
        finally:
            TRACE.set(primary_trace)
    ontology_trace = None
    if evidence and use_ontology and not fixed_evidence:
        from ..ontology import supplement

        evidence, ontology_trace = supplement(repo_id, question, evidence)
    stage_times["source_reading_ms"] = round((time.perf_counter() - reading_started) * 1000)
    original_warning = warning
    usage = dict((investigation or {}).get("source_selection", {}).get("usage", {}))
    generation_diagnostics = {"attempt_count": 0, "total_request_ms": 0, "attempts": []}
    generated = False
    focus_warning = None
    aspect_statuses = []
    context = []
    accepted = []
    if evidence and use_model and provider_settings()["model"]:
        try:
            text = ""
            context = generation_context(repo_id, question, evidence)
            allowed = {item["citation_number"] for item in context}
            retry_feedback = None
            omission_retry_started = False
            for attempt in range(2):
                budget = QUESTION_BUDGET.get()
                if budget is not None:
                    try:
                        # Reserve generation and its existing reviewer together.
                        budget.check(
                            2
                            if os.environ.get("DEVPILOT_VERIFY_CLAIMS", "1").lower()
                            in ("1", "true", "yes")
                            else 1
                        )
                    except ValueError as exc:
                        generation_diagnostics["stopping_reason"] = str(exc)
                        break
                generation_diagnostics["attempt_count"] += 1
                attempt_started = time.perf_counter()
                try:
                    generated_result = generate(
                        question,
                        context,
                        citation_feedback=retry_feedback,
                    )
                    if len(generated_result) == 2:
                        candidate, attempt_usage = generated_result
                        attempt_metrics = {}
                    else:
                        candidate, attempt_usage, attempt_metrics = generated_result
                except (ValueError, httpx.HTTPError, OSError) as exc:
                    text = str(exc)
                    attempt_metrics = getattr(exc, "metrics", {})
                    for key, value in attempt_metrics.get("usage", {}).items():
                        if isinstance(value, (int, float)):
                            usage[key] = usage.get(key, 0) + value
                    duration_ms = attempt_metrics.get(
                        "request_ms", round((time.perf_counter() - attempt_started) * 1000)
                    )
                    generation_diagnostics["total_request_ms"] += duration_ms
                    retryable = getattr(exc, "retryable", False)
                    generation_diagnostics["attempts"].append(
                        {
                            **attempt_metrics,
                            "request_ms": duration_ms,
                            "outcome": "invalid_model_output" if retryable else "provider_failure",
                            "reason": str(exc),
                        }
                    )
                    if attempt == 0 and retryable:
                        retry_feedback = (
                            f"{text} Return valid claims or explicit missing-evidence statuses."
                        )
                        # Broaden the evidence on a rejected attempt; repeating the
                        # same incomplete prompt cannot establish a missing helper.
                        if not fixed_evidence:
                            extra, extra_warning, used = retrieve(repo_id, question, mode, 15, 2)
                            known = {item["id"] for item in evidence}
                            evidence = [
                                *evidence,
                                *[item for item in extra if item["id"] not in known],
                            ][:15]
                            semantic = semantic or used
                            original_warning = original_warning or extra_warning
                        context = generation_context(repo_id, question, evidence)
                        allowed = {item["citation_number"] for item in context}
                        continue
                    warning = str(exc)
                    break
                duration_ms = attempt_metrics.get(
                    "request_ms", round((time.perf_counter() - attempt_started) * 1000)
                )
                generation_diagnostics["total_request_ms"] += duration_ms
                outcome = "candidate_received"
                generation_diagnostics["attempts"].append(
                    {**attempt_metrics, "request_ms": duration_ms, "outcome": outcome}
                )
                for key, value in attempt_usage.items():
                    if isinstance(value, (int, float)):
                        usage[key] = usage.get(key, 0) + value
                statuses = attempt_metrics.get("aspect_statuses", [])
                supported_text = candidate
                if statuses:
                    supported_text = "\n\n".join(
                        p
                        for p in candidate.split("\n\n")
                        if not any(
                            p == f"Aspect {i['aspect_id']}: {i['text'].strip()}"
                            for i in attempt_metrics.get("claims", [])
                            if i["status"] != "supported"
                        )
                    )
                citation_check = check_citations(supported_text, len(evidence))
                focus_warning = None if statuses else answer_focus_warning(question, candidate)
                cited = {int(number) for number in re.findall(r"\[(\d+)\]", candidate)}
                if (
                    (citation_check["has_citations"] or (statuses and not supported_text))
                    and not citation_check["invalid"]
                    and not citation_check["uncited_paragraphs"]
                    and not citation_check["uncited_sentences"]
                    and not citation_check["reference_section"]
                    and cited <= allowed
                    and not focus_warning
                ):
                    text = candidate
                    aspect_statuses = statuses
                    generated = True
                    generation_diagnostics["attempts"][-1]["outcome"] = "accepted"
                    warning = original_warning
                    accepted.append(
                        (candidate, statuses, len(generation_diagnostics["attempts"]) - 1, context)
                    )
                    if attempt == 0:
                        from .claim_repair import feedback

                        retry_feedback = feedback(attempt_metrics)
                        if retry_feedback:
                            if budget is not None:
                                try:
                                    budget.check(
                                        2
                                        if os.environ.get("DEVPILOT_VERIFY_CLAIMS", "1").lower()
                                        in ("1", "true", "yes")
                                        else 1
                                    )
                                except ValueError as exc:
                                    generation_diagnostics["stopping_reason"] = str(exc)
                                    break
                            omission_retry_started = omission_enabled()
                            generation_diagnostics["attempts"][-1]["outcome"] = (
                                "accepted_pending_repair"
                            )
                            # A repair can use additional source, not another
                            # guess over the identical incomplete excerpt.
                            focused = []
                            details = [
                                detail
                                for c in attempt_metrics.get("claim_audit", {}).get("coverage", [])
                                if c["status"] == "partial"
                                for detail in c["missing_details"]
                            ][:2]
                            if not fixed_evidence and not omission_enabled():
                                for detail in details:
                                    query = question + " " + detail
                                    reads, _, _ = retrieve(repo_id, query, "lexical", 4, 0)
                                    focused.extend(reads)
                                    if investigation is not None:
                                        investigation.setdefault("repair_queries", []).append(query)
                                extra, extra_warning, used = retrieve(
                                    repo_id, question, mode, 15, 2
                                )
                                known = {item["id"] for item in evidence}
                                evidence = [
                                    *evidence,
                                    *[
                                        item
                                        for item in {
                                            s["id"]: s for s in [*focused, *extra]
                                        }.values()
                                        if item["id"] not in known
                                    ],
                                ][:15]
                                semantic = semantic or used
                                original_warning = original_warning or extra_warning
                            from ..evidence import estimated_tokens

                            context = generation_context(
                                repo_id,
                                question,
                                evidence,
                                reserve_tokens=estimated_tokens(retry_feedback) + 512,
                            )
                            allowed = {item["citation_number"] for item in context}
                            continue
                        if omission_enabled():
                            generation_diagnostics["stopping_reason"] = (
                                "missing_or_uncertain_evidence"
                                if any(
                                    r["status"] in ("evidence_missing", "support_uncertain")
                                    for r in attempt_metrics.get("omission_review", {}).get(
                                        "items", []
                                    )
                                )
                                else "no_supported_omissions"
                            )
                    elif omission_enabled():
                        first_metrics = generation_diagnostics["attempts"][accepted[0][2]]
                        generation_diagnostics["stopping_reason"] = (
                            "generation_limit_exhausted"
                            if not omission_retry_started
                            else "omission_retry_used"
                            if progress_key(attempt_metrics) - progress_key(first_metrics)
                            else "no_progress"
                        )
                    break
                issues = []
                if not citation_check["has_citations"] or citation_check["invalid"]:
                    issues.append("Use valid citation numbers from the supplied evidence.")
                if citation_check["uncited_paragraphs"] or citation_check["uncited_sentences"]:
                    issues.append("Cite every factual sentence.")
                if citation_check["reference_section"] or not cited <= allowed:
                    issues.append("Cite only source IDs included in the supplied excerpts.")
                if focus_warning:
                    issues.append(focus_warning)
                retry_feedback = (
                    " ".join(issues) or "Correct the answer to satisfy the citation checks."
                )
                generation_diagnostics["attempts"][-1]["outcome"] = "citation_or_focus_rejected"
                generation_diagnostics["attempts"][-1]["reason"] = retry_feedback
                warning = retry_feedback
                text = ""
                if attempt == 1:
                    break
            if not generated:
                warning = (
                    focus_warning
                    or warning
                    or "Model answer omitted valid source citations; showing source locations."
                )
                text = ""
        except Exception as e:
            warning = str(e)
            text = ""
    else:
        text = ""
    if accepted:
        from .claim_repair import preserves, quality

        first_claims = generation_diagnostics["attempts"][accepted[0][2]].get("claims", [])
        eligible = [accepted[0]]
        for item in accepted[1:]:
            if preserves(
                first_claims,
                generation_diagnostics["attempts"][item[2]].get("claims", []),
                generation_diagnostics["attempts"][item[2]].get("approved_revisions", []),
            ):
                eligible.append(item)
            else:
                generation_diagnostics["attempts"][item[2]]["repair_warning"] = (
                    "Repair dropped retained information without a reviewed correction; original accepted answer preserved."
                )
        text, aspect_statuses, selected_attempt, context = max(
            eligible,
            key=lambda item: (
                quality(item[1]),
                len(progress_key(generation_diagnostics["attempts"][item[2]]))
                if omission_enabled()
                else 0,
                len(generation_diagnostics["attempts"][item[2]].get("approved_revisions", [])),
            ),
        )
        for _, _, index, _ in accepted:
            generation_diagnostics["attempts"][index]["outcome"] = (
                "accepted" if index == selected_attempt else "accepted_not_selected"
            )
        generation_diagnostics["selected_attempt"] = selected_attempt + 1
        selected_claims = generation_diagnostics["attempts"][selected_attempt].get("claims", [])
        supported_text = "\n\n".join(
            p
            for p in text.split("\n\n")
            if not any(
                p == f"Aspect {c['aspect_id']}: {c['text'].strip()}"
                for c in selected_claims
                if c["status"] != "supported"
            )
        )
        warning = original_warning
    if not text:
        if not evidence:
            text = "No matching evidence was found in this snapshot. Try a function name, file path, or a more specific behaviour."
        else:
            text = "No validated explanation is available. These retrieved source locations may help you investigate; their relevance does not establish an answer.\n\n"
            text += "\n\n".join(
                f"[{i + 1}] {s['qualified']} — {s['path']}:{s['start_line']}–{s['end_line']}\nRetrieved through {s['reason']}."
                for i, s in enumerate(evidence)
            )
    generation_diagnostics["provider_calls"] = (investigation or {}).get(
        "source_selection", {}
    ).get("provider_calls", 0) + sum(
        m.get("provider_calls", 1) for m in generation_diagnostics["attempts"]
    )
    if omission_enabled() and accepted:
        generation_diagnostics["omission_review"] = generation_diagnostics["attempts"][
            selected_attempt
        ].get("omission_review", {})
    from .abstention import sufficiency
    from .citations import evidence_reference

    provenance = []
    by_number = {item["citation_number"]: item for item in context}
    for attempt in generation_diagnostics["attempts"]:
        if attempt.get("outcome") != "accepted":
            continue
        for span in attempt.get("supporting_lines", []):
            number = span.get("source_id")
            if number in by_number:
                try:
                    provenance.append(
                        evidence_reference(by_number[number], span["start_line"], span["end_line"])
                    )
                except (ValueError, KeyError):
                    continue
    stage_times.update(
        generation_ms=sum(a.get("generation_ms", 0) for a in generation_diagnostics["attempts"]),
        review_ms=sum(a.get("review_ms", 0) for a in generation_diagnostics["attempts"]),
        validation_ms=sum(a.get("validation_ms", 0) for a in generation_diagnostics["attempts"]),
    )
    result = dict(
        answer=text,
        investigation=investigation,
        citation_provenance=provenance,
        claims=[
            c
            for attempt in generation_diagnostics["attempts"]
            if attempt.get("outcome") == "accepted"
            for c in attempt.get("claims", [])
        ],
        missing_information=[s["question"] for s in aspect_statuses if s["status"] != "supported"],
        confidence="insufficient"
        if not generated
        else "partial"
        if any(s["status"] != "supported" for s in aspect_statuses)
        else "model_supported",
        related_symbols=[s["qualified"] for s in evidence],
        retrieval_trace=TRACE.get(),
        evidence=evidence,
        mode=mode,
        semantic_used=semantic,
        generated=generated,
        abstained=not evidence
        or (
            bool(aspect_statuses)
            and all(s["status"] not in ("supported", "partial") for s in aspect_statuses)
        ),
        partial=bool(aspect_statuses)
        and any(s["status"] != "supported" for s in aspect_statuses)
        and any(s["status"] in ("supported", "partial") for s in aspect_statuses),
        aspect_statuses=aspect_statuses,
        requirement_coverage=next(
            (
                a.get("requirement_coverage", {})
                for a in generation_diagnostics["attempts"]
                if a.get("outcome") == "accepted"
            ),
            {},
        ),
        generation_context=[
            {
                "source_id": item["citation_number"],
                "id": item["id"],
                "qualified": item["qualified"],
                "path": item["path"],
                "source_line_numbers": item["source_line_numbers"],
                "source": item["source"],
                "truncated": item["truncated"],
                "executable_complete": item.get("executable_complete", False),
            }
            for item in context
        ],
        verification="not_executed",
        citation_check={
            **check_citations(
                supported_text if generated and aspect_statuses else text, len(evidence)
            ),
            "source_identity_checked": bool(generated and aspect_statuses),
        },
        warning=warning,
        usage=usage,
        generation_diagnostics=generation_diagnostics,
        fixed_evidence_experiment=fixed_evidence,
        stage_timings_ms=stage_times,
        elapsed_ms=round((time.perf_counter() - start) * 1000),
        snapshot=db.repository(repo_id)["fingerprint"],
        model=provider_settings()["model"] or None,
        answer_prompt_version=ANSWER_PROMPT_VERSION,
        retrieval_version=RETRIEVAL_VERSION,
    )
    if omission_enabled():
        result["omission_review"] = generation_diagnostics.get("omission_review", {})
    if ontology_trace:
        supplied_ids = {item["id"] for item in (context if generated else evidence)}
        result["ontology"] = {
            **ontology_trace,
            "paths": [
                path for path in ontology_trace["paths"] if path["symbol_id"] in supplied_ids
            ],
        }
    result["evidence_sufficiency"] = sufficiency(result)
    from .source_checklist import build_checklist, enabled, reconcile_checklist

    if enabled():
        selected = next(
            (a for a in generation_diagnostics["attempts"] if a.get("outcome") == "accepted"), {}
        )
        result["source_checklist"] = selected.get("source_checklist") or reconcile_checklist(
            build_checklist(question, context), result["claims"]
        )
    if os.environ.get("DEVPILOT_QA_DETAIL_PLAN", "0").lower() in ("1", "true", "yes"):
        from .obligations import detail_source_plan, detail_status

        result["detail_status"] = detail_status(
            detail_source_plan(question, context), result["requirement_coverage"]
        )
    from .evidence_ledger import build_evidence_ledger

    touched_ids = list(
        dict.fromkeys(item["id"] for item in [*retrieved_evidence, *selected_evidence, *evidence])
    )[:64]
    indexed_ids = {item["id"] for item in db.symbols_by_ids(repo_id, touched_ids)}
    indexed_ids.update(
        item["id"]
        for item in evidence
        if item.get("composition_read") and item.get("snapshot") == result["snapshot"]
    )
    result["evidence_ledger"] = build_evidence_ledger(
        result["snapshot"],
        retrieved_evidence,
        selected_evidence,
        evidence,
        context,
        result["claims"],
        indexed_ids=indexed_ids,
    )
    return result
