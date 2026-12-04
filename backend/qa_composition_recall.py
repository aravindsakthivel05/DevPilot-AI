"""Replay source-only recall from saved stage buffers, never score an answer."""

from collections import defaultdict

from .evidence import estimated_tokens, source_lines
from .qa_atomic import witness_coverage

STAGES = ("retrieved", "selected", "gathered", "supplied")


def source_cost(stages, read_ms):
    """Derive source counts/tokens from buffers for both old and AST readers."""
    initial = {(r["path"], r["start_line"], r["end_line"]) for r in stages["retrieved"]}
    gathered, context = stages["gathered"], stages["supplied"]
    added = [r for r in gathered if (r["path"], r["start_line"], r["end_line"]) not in initial]
    declarations = [
        r
        for r in added
        if r.get("declaration_kind") == "assignment" or r.get("kind") in {"constant", "variable"}
    ]
    definitions = [
        r
        for r in added
        if r.get("declaration_kind") == "definition"
        or r.get("kind") in {"function", "method", "constructor", "class", "macro"}
    ]
    return {
        "read_ms": read_ms,
        "gathered_sources": len(gathered),
        "gathered_source_tokens": sum(estimated_tokens(r["source"]) for r in gathered),
        "supplied_sources": len(context),
        "supplied_source_tokens": sum(r["estimated_source_tokens"] for r in context),
        "added_sources": len(added),
        "added_source_tokens": sum(estimated_tokens(r["source"]) for r in added),
        "added_declarations": len(declarations),
        "added_definitions": len(definitions),
        "added_ranges": [
            {k: r[k] for k in ("id", "path", "start_line", "end_line")} for r in added
        ],
    }


def score_source_stages(case, stages, stored_files):
    available = {}
    source_ids = {}
    for stage in STAGES:
        lines = defaultdict(set)
        ids = defaultdict(list)
        for item in stages[stage]:
            if item.get("snapshot", case["fingerprint"]) != case["fingerprint"]:
                raise ValueError("Stage source belongs to another snapshot")
            path = item["path"]
            original = stored_files.get(path, "").splitlines()
            # A truncated last line or a forged coordinate does not establish
            # presence of that executable source line.
            exact = {
                n
                for n, text in source_lines(item).items()
                if 1 <= n <= len(original) and text == original[n - 1]
            }
            lines[path].update(exact)
            if exact:
                ids[path].append((item["id"], exact))
        available[stage], source_ids[stage] = lines, ids
    rows = []
    for required in case["evidence"]:
        path = required["path"]
        coverage = {stage: witness_coverage(required, available[stage][path]) for stage in STAGES}
        coverage["indexed"] = witness_coverage(
            required, range(1, len(stored_files.get(path, "").splitlines()) + 1)
        )
        gathered = coverage["gathered"]["executable_witness_complete"]
        supplied = coverage["supplied"]["executable_witness_complete"]
        rows.append(
            {
                "evidence_id": required["id"],
                "path": path,
                "owner": required["owner"],
                "required_kind": "declaration" if required["owner"] == "<module>" else "definition",
                "start_line": required["start_line"],
                "end_line": required["end_line"],
                "witness_lines": required["witness_lines"],
                "coverage": coverage,
                "stage_source_ids": {
                    stage: [
                        sid
                        for sid, numbers in source_ids[stage][path]
                        if numbers & set(range(required["start_line"], required["end_line"] + 1))
                    ]
                    for stage in STAGES
                },
                "context_exclusion": "gathered_but_not_fully_supplied"
                if gathered and not supplied
                else None,
                "recovered_after_initial_retrieval": gathered
                and not coverage["retrieved"]["executable_witness_complete"],
                "semantic_support_proven": False,
            }
        )
    by_id = {r["evidence_id"]: r for r in rows}
    return {
        "case_id": case["id"],
        "evidence": rows,
        "detail_source_supply": [
            {
                "detail_id": d["id"],
                "linked_witnesses_supplied": all(
                    by_id[e]["coverage"]["supplied"]["executable_witness_complete"]
                    for e in d["evidence_ids"]
                ),
                "answer_detail_covered": None,
            }
            for d in case["details"]
            if d["evidence_ids"]
        ],
    }


def summarize_source_runs(runs):
    """All counts derive from saved per-case scores and measured source costs."""
    summary = {}
    for split in ("development", "regression"):
        summary[split] = {}
        for variant in ("baseline", "composition"):
            chosen = [r for r in runs if r["split"] == split and r["variant"] == variant]
            answerable = [r for r in chosen if r["answerable"]]
            evidence = [e for r in answerable for e in r.get("score", {}).get("evidence", [])]
            detail_supply = [
                d for r in answerable for d in r.get("score", {}).get("detail_source_supply", [])
            ]
            summary[split][variant] = {
                "scheduled_cases": len(chosen),
                "answerable_cases": len(answerable),
                "failed_or_unavailable": sum(r["status"] != "complete" for r in answerable),
                "guards_checked_without_answer": sum(
                    not r["answerable"] and r["status"] == "guard_predicate_only" for r in chosen
                ),
                "required_evidence": sum(r["required_evidence_count"] for r in answerable),
                "required_detail_links": sum(r["required_detail_count"] for r in answerable),
                "stages": {
                    stage: {
                        "executable_witness_complete": sum(
                            e["coverage"][stage]["executable_witness_complete"] for e in evidence
                        ),
                        "exact_range_complete": sum(
                            e["coverage"][stage]["exact_range_complete"] for e in evidence
                        ),
                        **{
                            kind: sum(
                                e["required_kind"] == kind
                                and e["coverage"][stage]["executable_witness_complete"]
                                for e in evidence
                            )
                            for kind in ("declaration", "definition")
                        },
                    }
                    for stage in STAGES
                },
                "details_with_all_linked_witnesses_supplied": sum(
                    d["linked_witnesses_supplied"] for d in detail_supply
                ),
                "gathered_but_incomplete_in_context": sum(
                    e["context_exclusion"] is not None for e in evidence
                ),
                "source_read_ms": [
                    r["cost"]["read_ms"] for r in answerable if r["status"] == "complete"
                ],
                "gathered_source_tokens": sum(
                    r.get("cost", {}).get("gathered_source_tokens", 0) for r in answerable
                ),
                "added_declarations": sum(
                    r.get("cost", {}).get("added_declarations", 0) for r in answerable
                ),
                "added_definitions": sum(
                    r.get("cost", {}).get("added_definitions", 0) for r in answerable
                ),
                "added_sources": sum(r.get("cost", {}).get("added_sources", 0) for r in answerable),
                "added_source_tokens": sum(
                    r.get("cost", {}).get("added_source_tokens", 0) for r in answerable
                ),
                "wall_budget_exceeded_cases": sum(
                    r.get("read_trace", {}).get("wall_budget_exceeded", False) for r in answerable
                ),
                "qa_answers_generated": 0,
            }
    return summary
