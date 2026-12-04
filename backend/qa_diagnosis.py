"""Conservative stage attribution for source-reviewed QA failures."""

from collections.abc import Mapping

STAGES = ("indexing", "retrieval", "source_selection", "generation", "claim_review")


def attribute_failures(case: Mapping, evidence_trace: Mapping, review: Mapping) -> dict:
    """Record observed failures; an attribution is not a causal experiment."""
    if case["id"] != evidence_trace.get("case_id"):
        raise ValueError("Review and evidence trace refer to different cases")
    events = {stage: [] for stage in STAGES}
    unknown = []
    by_evidence = {row["evidence_id"]: row for row in evidence_trace["evidence"]}
    for item in case["evidence"]:
        trace = by_evidence.get(item["id"])
        if trace is None:
            unknown.append({"evidence_id": item["id"], "reason": "missing_stage_trace"})
            continue
        flags = trace["stages"]
        if not flags["indexed"]:
            stage = "indexing"
        elif not flags["retrieved"]:
            stage = "retrieval"
        elif not flags["selected"] or not flags["read"] or not flags["context"]:
            stage = "source_selection"
        else:
            stage = None
        if stage:
            events[stage].append(
                {
                    "evidence_id": item["id"],
                    "reason": trace["last_exclusion_reason"],
                }
            )
    coverage = review.get("required_detail_coverage")
    if case["answerable"] and coverage is not None:
        if len(coverage) != len(case["details"]):
            raise ValueError("Review coverage differs from frozen detail rubric")
        for detail, covered in zip(case["details"], coverage, strict=True):
            if covered:
                continue
            if detail.get("link_precision") == "case_level_historical":
                unknown.append(
                    {"detail_id": detail["id"], "reason": "historical_case_level_source_links"}
                )
                continue
            linked = [by_evidence.get(sid) for sid in detail["evidence_ids"]]
            if not linked or any(row is None for row in linked):
                unknown.append({"detail_id": detail["id"], "reason": "missing_evidence_trace"})
            elif all(row["stages"]["context"] for row in linked):
                events["generation"].append(
                    {"detail_id": detail["id"], "reason": "omitted_with_required_source_in_context"}
                )
            # Earlier source-stage events already explain missing input.
    for claim in review.get("unsupported_claims", []):
        events["generation"].append({"claim": claim, "reason": "unsupported_output_claim"})
        events["claim_review"].append(
            {"claim": claim, "reason": "unsupported_claim_retained_in_final_answer"}
        )
    for rejected in review.get("validation_false_rejections", []):
        events["claim_review"].append(
            {"claim": rejected, "reason": "supported_claim_rejected_by_review"}
        )
    observed = [stage for stage in STAGES if events[stage]]
    return {
        "case_id": case["id"],
        "earliest_observed_stage": observed[0] if observed else None,
        "contributing_stages": observed,
        "events": events,
        "unknown": unknown,
        "attribution_is_not_causal_proof": True,
    }
