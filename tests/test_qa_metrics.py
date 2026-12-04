"""Answer metrics keep omissions, failures and denominators visible."""

from backend.qa_metrics import summarize_quality


def case(cid, *, answerable=True, evidence=2, details=2):
    return {
        "id": cid,
        "answerable": answerable,
        "evidence": [{"id": f"e{i}"} for i in range(evidence if answerable else 0)],
        "details": [{"id": f"d{i}"} for i in range(details)],
    }


def trace(*stage_hits):
    return {
        "evidence": [
            {"evidence_id": f"e{i}", "stages": {stage: True for stage in stages}}
            for i, stages in enumerate(stage_hits)
        ]
    }


def test_metrics_count_partial_answers_and_missing_evidence():
    cases = [case("partial"), case("unavailable"), case("guard", answerable=False, details=1)]
    result = summarize_quality(
        cases,
        [
            {
                "case_id": "partial",
                "status": "completed",
                "abstained": False,
                "elapsed_ms": 1000,
                "stage_timings_ms": {"generation_ms": 600},
                "reviewed_claim_count": 2,
                "review": {
                    "correct": False,
                    "required_detail_coverage": [True, False],
                    "unsupported_claims": ["wrong condition"],
                },
                "evidence_trace": trace(
                    ("indexed", "retrieved", "selected", "read", "context", "cited"),
                    ("indexed", "retrieved"),
                ),
            },
            {"case_id": "unavailable", "status": "unavailable"},
            {
                "case_id": "guard",
                "status": "completed",
                "abstained": True,
                "elapsed_ms": 20,
                "review": {"abstention_correct": True},
            },
        ],
    )
    assert result["required_evidence"]["retrieved"]["hits"] == 2
    assert result["required_evidence"]["retrieved"]["denominator"] == 4
    assert result["required_evidence"]["context"]["hits"] == 1
    assert result["covered_details"] == {"count": 1, "denominator": 4, "rate": 0.25}
    assert result["fully_adequate"]["count"] == 0
    assert result["unsupported_claims"]["rate"] == 0.5
    assert result["abstention"]["correct"] == 1
    assert result["unavailable"] == ["unavailable"]
    assert result["latency"]["end_to_end_ms"]["p50"] == 510
    assert result["latency"]["end_to_end_ms"]["p95"] == 951


def test_failed_and_unreviewed_runs_never_count_as_fully_adequate():
    cases = [case("failed", evidence=1, details=1), case("unreviewed", evidence=1, details=1)]
    result = summarize_quality(
        cases,
        [
            {"case_id": "failed", "status": "failed"},
            {"case_id": "unreviewed", "status": "completed", "abstained": False},
        ],
    )
    assert result["fully_adequate"] == {"count": 0, "denominator": 2, "rate": 0.0}
    assert result["failed_or_missing"] == ["failed"]
    assert result["missing_reviews"] == ["unreviewed"]
