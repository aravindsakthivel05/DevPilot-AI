"""Source recall is replayable and distinct from explanation correctness."""

from copy import deepcopy

import pytest

from backend.qa_composition_recall import score_source_stages, source_cost, summarize_source_runs
from scripts.diagnose_composition_recall import validate_resume
from tests.test_qa_atomic import SOURCE, fixture


def stage_item(source=SOURCE, **extra):
    return {
        "id": "stored",
        "path": "pkg.py",
        "source": source,
        "start_line": 1,
        "end_line": 4,
        **extra,
    }


def test_executable_presence_ignores_comments_but_not_partial_or_wrong_source_lines():
    case, _ = fixture()
    supplied = stage_item("def f(value):\n    return value", source_line_numbers=[1, 4])
    partial = stage_item("def f(value):\n    return v", source_line_numbers=[1, 4])
    stages = {
        "retrieved": [partial],
        "selected": [partial],
        "gathered": [stage_item()],
        "supplied": [supplied],
    }
    score = score_source_stages(case, stages, {"pkg.py": SOURCE})
    required = score["evidence"][0]
    assert not required["coverage"]["retrieved"]["executable_witness_complete"]
    assert required["coverage"]["supplied"]["executable_witness_complete"]
    assert not required["coverage"]["supplied"]["exact_range_complete"]
    assert required["recovered_after_initial_retrieval"]
    assert not required["semantic_support_proven"]
    assert score["detail_source_supply"][0]["answer_detail_covered"] is None
    stages["supplied"] = [partial]
    score = score_source_stages(case, stages, {"pkg.py": SOURCE})
    assert score["evidence"][0]["context_exclusion"] == "gathered_but_not_fully_supplied"
    stages["supplied"] = [supplied | {"snapshot": "stale"}]
    with pytest.raises(ValueError, match="snapshot"):
        score_source_stages(case, stages, {"pkg.py": SOURCE})


def test_failed_runs_keep_denominators_and_changed_resume_is_rejected():
    case, _ = fixture()
    stages = {stage: [stage_item()] for stage in ("retrieved", "selected", "gathered", "supplied")}
    row = {
        "case_id": "one",
        "split": "development",
        "variant": "baseline",
        "answerable": True,
        "required_evidence_count": 1,
        "required_detail_count": 1,
        "status": "complete",
        "score": score_source_stages(case, stages, {"pkg.py": SOURCE}),
        "cost": {"read_ms": 1},
        "read_trace": {},
    }
    failed = {k: v for k, v in row.items() if k not in {"score", "cost"}}
    failed.update(variant="composition", status="unavailable")
    summary = summarize_source_runs([row, failed])["development"]
    assert summary["baseline"]["stages"]["supplied"]["executable_witness_complete"] == 1
    assert summary["composition"]["required_evidence"] == 1
    assert summary["composition"]["failed_or_unavailable"] == 1
    assert summary["composition"]["stages"]["supplied"]["executable_witness_complete"] == 0
    lock = {"backend": "fixed", "model": "digest", "cases": ["one"]}
    validate_resume(lock, deepcopy(lock))
    for key in lock:
        with pytest.raises(ValueError, match="Changed"):
            validate_resume(lock, lock | {key: "changed"})


def test_source_cost_classifies_baseline_helpers_without_ast_metadata():
    original = stage_item(kind="function")
    helper = stage_item(id="helper", path="helper.py", kind="function")
    declaration = stage_item(id="config", path="config.py", kind="constant")
    stages = {"retrieved": [original], "gathered": [original, helper, declaration], "supplied": []}
    cost = source_cost(stages, 5)
    assert cost["added_definitions"] == cost["added_declarations"] == 1
    assert cost["added_sources"] == 2
    assert cost["added_source_tokens"] > 0
    assert cost["read_ms"] == 5
