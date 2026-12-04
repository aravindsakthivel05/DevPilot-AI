"""Published example stays aligned with the executable diagnostic functions."""

import json

from scripts.build_qa_diagnostic_example import OUTPUT, example


def test_example_exposes_missing_detail_and_broad_condition():
    stored = json.loads(OUTPUT.read_text())
    assert stored == example()
    assert any(
        item["dimension"] == "conditions" and item["answer_status"] == "unresolved"
        for item in stored["detail_status"]
    )
    review = stored["generation_diagnostics"]["attempts"][0]["claim_audit"]
    assert review["deterministic_guard_rejections"] == [1]
    assert review["decisions"][0]["verdict"] == "uncertain"
    assert stored["claims"][0]["status"] == "supported"
