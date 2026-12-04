"""Reviewed repository QA metrics with explicit scheduled denominators."""

from __future__ import annotations

from collections import defaultdict
from statistics import median

EVIDENCE_STAGES = ("indexed", "retrieved", "selected", "read", "context", "cited")


def _percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return round(ordered[low] + (ordered[high] - ordered[low]) * (position - low), 3)


def summarize_quality(cases: list[dict], runs: list[dict]) -> dict:
    """Summarize a complete scheduled run; absent runs are explicit failures."""
    by_case = {case["id"]: case for case in cases}
    if len(by_case) != len(cases):
        raise ValueError("Duplicate case id")
    by_run = {}
    for run in runs:
        cid = run["case_id"]
        if cid not in by_case or cid in by_run:
            raise ValueError(f"Unexpected or duplicate run: {cid}")
        by_run[cid] = run
    answerable = [case for case in cases if case["answerable"]]
    unanswerable = [case for case in cases if not case["answerable"]]
    evidence_total = sum(len(case["evidence"]) for case in answerable)
    detail_total = sum(len(case["details"]) for case in answerable)
    evidence_hits = defaultdict(int)
    all_required_hits = defaultdict(int)
    covered_details = fully_adequate = unsupported = reviewed_claims = 0
    answers_with_unsupported = correct_abstentions = false_abstentions = 0
    reviewed_answerable = 0
    missing_reviews = []
    failures = []
    unavailable = []
    latency = defaultdict(list)
    outcomes = []
    for case in cases:
        cid = case["id"]
        run = by_run.get(cid)
        status = run.get("status") if run else "missing"
        row = {"case_id": cid, "status": status, "answerable": case["answerable"]}
        if status != "completed":
            if status == "unavailable":
                unavailable.append(cid)
            else:
                failures.append(cid)
            outcomes.append(row)
            continue
        if "elapsed_ms" in run:
            latency["end_to_end_ms"].append(run["elapsed_ms"])
            if case["answerable"]:
                latency["answerable_end_to_end_ms"].append(run["elapsed_ms"])
        for name, value in run.get("stage_timings_ms", {}).items():
            if isinstance(value, (int, float)):
                latency[name].append(value)
        review = run.get("review")
        if review is None:
            missing_reviews.append(cid)
            outcomes.append(row)
            continue
        abstained = bool(run.get("abstained"))
        row["abstained"] = abstained
        if case["answerable"]:
            reviewed_answerable += 1
            if abstained:
                false_abstentions += 1
            coverage = review.get("required_detail_coverage")
            if not isinstance(coverage, list) or len(coverage) != len(case["details"]):
                raise ValueError(f"Review detail count differs from rubric: {cid}")
            covered = sum(value is True for value in coverage)
            covered_details += covered
            claim_count = run.get("reviewed_claim_count", 0)
            if type(claim_count) is not int or claim_count < 0:
                raise ValueError(f"Invalid reviewed claim count: {cid}")
            reviewed_claims += claim_count
            unsupported_count = len(review.get("unsupported_claims", []))
            unsupported += unsupported_count
            answers_with_unsupported += unsupported_count > 0
            adequate = (
                covered == len(case["details"])
                and unsupported_count == 0
                and review.get("correct") is True
                and not abstained
            )
            fully_adequate += adequate
            row.update(
                covered_details=covered,
                required_details=len(case["details"]),
                unsupported_claims=unsupported_count,
                fully_adequate=adequate,
                correct=review.get("correct"),
            )
            traces = run.get("evidence_trace", {}).get("evidence", [])
            by_evidence = {item["evidence_id"]: item for item in traces}
            for stage in EVIDENCE_STAGES:
                if case["evidence"] and all(
                    by_evidence.get(item["id"], {}).get("stages", {}).get(stage) is True
                    for item in case["evidence"]
                ):
                    all_required_hits[stage] += 1
                evidence_hits[stage] += sum(
                    by_evidence.get(item["id"], {}).get("stages", {}).get(stage) is True
                    for item in case["evidence"]
                )
        else:
            correct_abstentions += abstained and review.get("abstention_correct") is True
            row["abstention_correct"] = review.get("abstention_correct")
        outcomes.append(row)

    def rate(numerator, denominator):
        return round(numerator / denominator, 4) if denominator else None

    return {
        "scheduled": len(cases),
        "completed": sum(row["status"] == "completed" for row in outcomes),
        "failed_or_missing": failures,
        "unavailable": unavailable,
        "missing_reviews": missing_reviews,
        "answerable_denominator": len(answerable),
        "reviewed_answerable": reviewed_answerable,
        "unanswerable_denominator": len(unanswerable),
        "required_evidence": {
            stage: {
                "hits": evidence_hits[stage],
                "denominator": evidence_total,
                "recall": rate(evidence_hits[stage], evidence_total),
                "all_required_cases": all_required_hits[stage],
                "case_denominator": len(answerable),
            }
            for stage in EVIDENCE_STAGES
        },
        "covered_details": {
            "count": covered_details,
            "denominator": detail_total,
            "rate": rate(covered_details, detail_total),
        },
        "fully_adequate": {
            "count": fully_adequate,
            "denominator": len(answerable),
            "rate": rate(fully_adequate, len(answerable)),
        },
        "unsupported_claims": {
            "count": unsupported,
            "reviewed_claim_denominator": reviewed_claims,
            "rate": rate(unsupported, reviewed_claims),
            "answers_with_any": answers_with_unsupported,
            "answer_denominator": len(answerable),
        },
        "abstention": {
            "correct": correct_abstentions,
            "unanswerable_denominator": len(unanswerable),
            "correct_rate": rate(correct_abstentions, len(unanswerable)),
            "false": false_abstentions,
            "answerable_denominator": len(answerable),
            "false_rate": rate(false_abstentions, len(answerable)),
        },
        "latency": {
            name: {
                "count": len(values),
                "p50": round(median(values), 3),
                "p95": _percentile(values, 0.95),
            }
            for name, values in sorted(latency.items())
            if values
        },
        "cases": outcomes,
    }
