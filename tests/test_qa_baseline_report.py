"""Published baseline aggregates recompute from its reviewed case rows."""

import json
from pathlib import Path

from backend.qa_metrics import summarize_quality


def test_baseline_aggregates_recompute_from_frozen_case_rows():
    base = Path(__file__).resolve().parents[1] / "evaluation/qa-quality-2026-10-16"
    cases = json.loads((base / "development-cases.json").read_text())["cases"]
    report = json.loads((base / "baseline-summary.json").read_text())
    assert summarize_quality(cases, report["scored_rows"]) == report["summary"]
    assert report["summary"]["covered_details"] == {
        "count": 27,
        "denominator": 43,
        "rate": 0.6279,
    }
    assert report["summary"]["fully_adequate"]["count"] == 1
    assert report["summary"]["unsupported_claims"]["count"] == 4
    assert report["summary"]["required_evidence"]["context"]["hits"] == 42
    assert report["summary"]["required_evidence"]["context"]["denominator"] == 51
    assert all(row["backend_unchanged"] for row in report["run_metadata"].values())
