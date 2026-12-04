"""Bounded source identity trail; membership never proves claim correctness."""


def build_evidence_ledger(
    snapshot,
    retrieved,
    selected,
    read,
    context,
    claims,
    *,
    indexed_ids=(),
    max_sources=64,
):
    """Trace source identities through answer preparation and accepted claims."""
    stages = (
        ("retrieved", retrieved),
        ("selected", selected),
        ("read", read),
        ("context", context),
    )
    ordered = {}
    indexed_ids = set(indexed_ids)
    for stage, items in stages:
        for item in items:
            sid = item.get("id")
            if not sid:
                continue
            if sid not in ordered:
                ordered[sid] = {
                    "id": sid,
                    "snapshot": snapshot,
                    "path": item.get("path"),
                    "start_line": item.get("start_line"),
                    "end_line": item.get("end_line"),
                    "stages": ["indexed"] if sid in indexed_ids else [],
                    "read_reason": item.get("reason"),
                    "relationship": item.get("traversal", [])[:8],
                    "cited_claim_statuses": [],
                    "cited_ranges": [],
                }
            row = ordered[sid]
            if stage not in row["stages"]:
                row["stages"].append(stage)
            if stage == "read" and item.get("reason"):
                row["read_reason"] = item["reason"]
            if item.get("composition_read"):
                row["composition_read"] = True
                row["declaration_kind"] = item.get("declaration_kind")
                row["runtime_execution_proven"] = False
                row["relationship"] = item.get("traversal", [])[:8]
                row.setdefault("stage_line_numbers", {})[stage] = item.get(
                    "source_line_numbers",
                    list(
                        range(
                            item["start_line"],
                            item["start_line"] + len(item.get("source", "").splitlines()),
                        )
                    ),
                )
            if stage == "context":
                numbers = item.get("source_line_numbers", [])
                row["context_line_numbers"] = (
                    numbers if item.get("composition_read") else numbers[:160]
                )
                row["context_truncated"] = bool(item.get("truncated"))
    by_number = {item.get("citation_number"): item.get("id") for item in context}
    for claim in claims:
        for citation in claim.get("citations", []):
            if not isinstance(citation, dict):
                continue
            sid = by_number.get(citation.get("source_id"))
            if sid in ordered:
                row = ordered[sid]
                statuses = row["cited_claim_statuses"]
                status = claim.get("status", "unknown")
                if status not in statuses:
                    statuses.append(status)
                if len(row["cited_ranges"]) < 16:
                    row["cited_ranges"].append(
                        {
                            "start_line": citation.get("start_line"),
                            "end_line": citation.get("end_line"),
                            "claim_status": status,
                        }
                    )
    for row in ordered.values():
        memberships = row["stages"]
        if "retrieved" in memberships and "selected" not in memberships:
            row["excluded_reason"] = "source_selection"
        elif "selected" in memberships and "read" not in memberships:
            row["excluded_reason"] = "source_read_limit_or_priority"
        elif "read" in memberships and "context" not in memberships:
            row["excluded_reason"] = "context_budget_or_priority"
        elif "context" in memberships and not row["cited_claim_statuses"]:
            row["excluded_reason"] = "not_cited_in_accepted_claim"
        else:
            row["excluded_reason"] = None
    rows = list(ordered.values())
    return {
        "snapshot": snapshot,
        "sources": rows[:max_sources],
        "omitted_source_count": max(0, len(rows) - max_sources),
        "membership_is_not_entailment": True,
    }
