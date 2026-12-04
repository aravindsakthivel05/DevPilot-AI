"""Locate reviewed evidence at each stage of an answer run."""

from collections.abc import Mapping


def trace_required_evidence(
    case: Mapping, answer: Mapping, stored_files: Mapping[str, str]
) -> dict:
    """Score source supply without treating presence or citations as entailment."""
    ledger = answer.get("evidence_ledger", {})
    if ledger.get("snapshot") != case["fingerprint"]:
        raise ValueError("Answer ledger belongs to a different snapshot")
    rows = []
    for required in case["evidence"]:
        path = required["path"]
        first, last = required["start_line"], required["end_line"]
        source = stored_files.get(path)
        lines = source.splitlines() if source is not None else []
        indexed = bool(
            source is not None
            and last <= len(lines)
            and required["anchor_text"] in "\n".join(lines[first - 1 : last])
        )
        matched = [
            row
            for row in ledger.get("sources", [])
            if row.get("path") == path
            and row.get("start_line") is not None
            and row.get("end_line") is not None
            and row["start_line"] <= first <= last <= row["end_line"]
        ]
        stages = {stage for row in matched for stage in row.get("stages", [])}
        context = any(
            all(line in row.get("context_line_numbers", []) for line in range(first, last + 1))
            for row in matched
        )
        cited = any(
            span.get("start_line") is not None
            and span.get("end_line") is not None
            and span["start_line"] <= first <= last <= span["end_line"]
            for row in matched
            for span in row.get("cited_ranges", [])
        )
        stage_flags = {
            "indexed": indexed,
            "retrieved": "retrieved" in stages,
            "selected": "selected" in stages,
            "read": "read" in stages,
            "context": context,
            "cited": cited,
        }
        if not indexed:
            reason = "not_indexed"
        elif not stage_flags["retrieved"]:
            reason = "not_retrieved"
        elif not stage_flags["selected"]:
            reason = "source_selection"
        elif not stage_flags["read"]:
            reason = "source_read_limit_or_priority"
        elif not context:
            reason = "context_budget_or_priority"
        elif not cited:
            reason = "not_cited_in_accepted_claim"
        else:
            reason = None
        rows.append(
            {
                "evidence_id": required["id"],
                "path": path,
                "start_line": first,
                "end_line": last,
                "stages": stage_flags,
                "last_exclusion_reason": reason,
                "source_ids": [row["id"] for row in matched],
                "accepted_claim_statuses": list(
                    dict.fromkeys(
                        status for row in matched for status in row.get("cited_claim_statuses", [])
                    )
                ),
            }
        )
    return {"case_id": case["id"], "snapshot": case["fingerprint"], "evidence": rows}
