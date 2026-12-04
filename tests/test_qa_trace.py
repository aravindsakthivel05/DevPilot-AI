"""Stage attribution uses source identities and original line coordinates."""

from backend.qa_trace import trace_required_evidence
from backend.rag.evidence_ledger import build_evidence_ledger


def item(sid, path, line, **extra):
    return {"id": sid, "path": path, "start_line": line, "end_line": line, **extra}


def test_evidence_ledger_tracks_selection_context_and_accepted_citation():
    retrieved = [item("a", "a.py", 1), item("b", "b.py", 1), item("c", "c.py", 1)]
    selected = retrieved[:2]
    read = [*selected, item("d", "d.py", 1, reason="follow-up source read")]
    context = [
        item("a", "a.py", 1, citation_number=1, source_line_numbers=[1]),
        item("d", "d.py", 1, citation_number=4, source_line_numbers=[1]),
    ]
    claims = [
        {
            "status": "supported",
            "citations": [{"source_id": 1, "start_line": 1, "end_line": 1}],
        }
    ]
    ledger = build_evidence_ledger(
        "fingerprint", retrieved, selected, read, context, claims, indexed_ids={"a", "b", "c", "d"}
    )
    rows = {row["id"]: row for row in ledger["sources"]}
    assert rows["a"]["stages"] == ["indexed", "retrieved", "selected", "read", "context"]
    assert rows["a"]["cited_claim_statuses"] == ["supported"]
    assert rows["b"]["excluded_reason"] == "context_budget_or_priority"
    assert rows["c"]["excluded_reason"] == "source_selection"
    assert rows["d"]["read_reason"] == "follow-up source read"
    assert rows["d"]["excluded_reason"] == "not_cited_in_accepted_claim"
    assert (
        build_evidence_ledger(
            "fingerprint", retrieved, selected, read, context, claims, max_sources=2
        )["omitted_source_count"]
        == 2
    )


def test_required_sources_show_first_missing_stage_without_claiming_entailment():
    paths = ["a.py", "b.py", "c.py", "d.py", "e.py"]
    evidence = [
        {"id": f"e{i}", "path": path, "start_line": 1, "end_line": 1, "anchor_text": "value"}
        for i, path in enumerate(paths, 1)
    ]
    ledger = build_evidence_ledger(
        "fingerprint",
        [item("a", "a.py", 1), item("b", "b.py", 1), item("c", "c.py", 1)],
        [item("a", "a.py", 1), item("b", "b.py", 1)],
        [item("a", "a.py", 1), item("b", "b.py", 1)],
        [item("a", "a.py", 1, citation_number=1, source_line_numbers=[1])],
        [{"status": "supported", "citations": [{"source_id": 1, "start_line": 1, "end_line": 1}]}],
        indexed_ids={"a", "b", "c"},
    )
    traced = trace_required_evidence(
        {"id": "case", "fingerprint": "fingerprint", "evidence": evidence},
        {"evidence_ledger": ledger},
        {path: "value\n" for path in paths[:-1]},
    )
    reasons = [row["last_exclusion_reason"] for row in traced["evidence"]]
    assert reasons == [
        None,
        "context_budget_or_priority",
        "source_selection",
        "not_retrieved",
        "not_indexed",
    ]
    assert traced["evidence"][0]["stages"]["cited"] is True
