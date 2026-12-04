"""Experiment-only bounded reads across stored static source relationships."""

import re
import time
from collections import defaultdict

from .. import db
from ..evidence import estimated_tokens
from ..question_analysis import answer_aspects, symbol_references
from .obligations import checklist, requirements


def recover_obligation_guided(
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
):
    """Read stored neighbors and unique named definitions under explicit limits.

    Graph edges are static repository facts, not proof of runtime dispatch.
    Lexical identifier matches are candidate reads without a relationship.
    """
    if not 1 <= max_sources <= 32 or not 0 <= max_hops <= 3:
        raise ValueError("Invalid source or hop budget")
    if not 128 <= max_tokens <= 32768 or not 0 <= max_search_calls <= 4:
        raise ValueError("Invalid token or search budget")
    if not 1 <= max_wall_ms <= 10000:
        raise ValueError("Invalid wall-time budget")
    started = time.perf_counter()
    deadline = started + max_wall_ms / 1000
    output = []
    seen = set()
    used_tokens = 0
    omissions = []
    reads = []

    def within_time():
        return time.perf_counter() < deadline

    def add(item, reason, traversal=()):
        nonlocal used_tokens
        sid = item["id"]
        if sid in seen:
            return False
        if not within_time():
            omissions.append({"id": sid, "reason": "wall_time_budget"})
            return False
        if len(output) >= max_sources:
            omissions.append({"id": sid, "reason": "source_count_budget"})
            return False
        cost = estimated_tokens(item.get("source", ""))
        if cost > max_tokens - used_tokens:
            omissions.append({"id": sid, "reason": "source_token_budget"})
            return False
        used_tokens += cost
        seen.add(sid)
        row = {
            **item,
            "reason": reason,
            "traversal": list(traversal)[:max_hops],
            "recovered": bool(traversal) or reason != "initial retrieved source",
        }
        output.append(row)
        reads.append({"id": sid, "path": item["path"], "reason": reason})
        return True

    for item in evidence[:max_sources]:
        add(item, "initial retrieved source")
    frontier = [(item["id"], []) for item in output]
    question_terms = set(re.findall(r"[a-z0-9_]+", question.lower()))
    obligations = requirements(question)
    for hop in range(max_hops):
        if not frontier or not within_time():
            break
        ids = [sid for sid, _ in frontier]
        placeholders = ",".join("?" for _ in ids)
        with db.connection() as connection:
            edges = [
                dict(row)
                for row in connection.execute(
                    f"SELECT source,target,kind,line,confidence,label FROM edges WHERE repo_id=? AND kind IN ('calls','imports','inherits','returns','references') AND (source IN ({placeholders}) OR target IN ({placeholders})) LIMIT 512",
                    (repo_id, *ids, *ids),
                )
            ]
        adjacency = defaultdict(list)
        for edge in edges:
            adjacency[edge["source"]].append((edge["target"], edge, "outgoing"))
            adjacency[edge["target"]].append((edge["source"], edge, "incoming"))
        candidates = []
        for sid, path in frontier:
            for neighbor, edge, direction in adjacency[sid]:
                if neighbor not in seen and len(path) < max_hops:
                    candidates.append((neighbor, path + [{**edge, "direction": direction}]))
        records = {
            item["id"]: item
            for item in db.symbols_by_ids(
                repo_id, list(dict.fromkeys(sid for sid, _ in candidates))
            )
        }

        def score(candidate):
            item = records.get(candidate[0], {})
            words = set(re.findall(r"[a-z0-9_]+", item.get("qualified", "").lower()))
            cross_file = item.get("path") not in {row["path"] for row in output[:4]}
            callable_kind = item.get("kind") in {"function", "method", "constructor", "macro"}
            return (
                len(words & question_terms) * 4 + cross_file * 2 + callable_kind,
                item.get("qualified", ""),
            )

        following = []
        for sid, path in sorted(candidates, key=score, reverse=True):
            if not within_time():
                break
            item = records.get(sid)
            if not item or item.get("kind") not in {
                "function",
                "method",
                "constructor",
                "macro",
                "constant",
                "variable",
            }:
                continue
            edge = path[-1]
            if add(item, f"stored {edge['kind']} relationship; runtime dispatch not proven", path):
                following.append((sid, path))
        frontier = following[:max_sources]
    queries = list(
        dict.fromkeys(
            [
                *[
                    name
                    for row in checklist(question, output)
                    for name in row["missing_named_definitions"]
                ],
                *sorted(symbol_references(question)),
                *answer_aspects(question),
            ]
        )
    )
    calls = 0
    ambiguous = []
    for query in queries:
        if calls >= max_search_calls or not within_time():
            break
        found, _, _ = search(repo_id, query, mode="lexical", limit=4, hops=0)
        calls += 1
        unique = {item["id"]: item for item in found if item["id"] not in seen}
        if len(unique) > 1 and len({item["qualified"] for item in unique.values()}) > 1:
            ambiguous.append({"query": query, "candidate_ids": list(unique)[:4]})
            continue
        for item in unique.values():
            add(item, "lexical obligation candidate; dispatch not proven")
    return output, {
        "variant": "obligation_crossfile_v1",
        "source_reads": reads,
        "ambiguous_identifiers": ambiguous,
        "omissions": omissions[:32],
        "omitted_count": len(omissions),
        "obligation_checklist": checklist(question, output),
        "question_requirements": obligations,
        "limits": {
            "sources": max_sources,
            "hops": max_hops,
            "source_tokens": max_tokens,
            "search_calls": max_search_calls,
            "wall_ms": max_wall_ms,
        },
        "used_source_tokens": used_tokens,
        "search_calls": calls,
        "elapsed_ms": round((time.perf_counter() - started) * 1000, 3),
        "wall_budget_exceeded": time.perf_counter() >= deadline,
    }
