"""Experimental detail pointers expose unresolved work without changing claims."""

import json

from backend.providers import answer_request
from backend.rag.obligations import detail_source_plan, detail_status


def test_plan_links_condition_exception_and_return_to_original_lines():
    source = {
        "citation_number": 1,
        "qualified": "pkg.get_path",
        "path": "pkg.py",
        "source": (
            "def get_path(value, default):\n"
            "    if value is None:\n"
            "        raise ValueError('missing')\n"
            "    result = value + 1\n"
            "    return result\n"
        ),
        "start_line": 40,
    }
    plan = detail_source_plan(
        "When does get_path raise an error, how does it update the result, and what does it return?",
        [source],
    )
    assert plan
    assert all(row["semantic_support_proven"] is False for row in plan)
    line_numbers = {
        line["line"]
        for row in plan
        for candidate in row["source_candidates"]
        for line in candidate["inspect_lines"]
    }
    assert {41, 42, 43, 44} <= line_numbers
    assert all(row["source_candidates"][0]["path"] == "pkg.py" for row in plan)


def test_missing_detail_status_preserves_supported_claim_references():
    plan = [
        {"requirement_id": "a1.core", "source_candidates": [{"source_id": 1}]},
        {"requirement_id": "a1.errors", "source_candidates": [{"source_id": 1}]},
    ]
    coverage = {
        "items": [
            {"id": "a1.core", "status": "covered", "claim_indices": [0]},
            {"id": "a1.errors", "status": "missing", "claim_indices": []},
        ]
    }
    statuses = detail_status(plan, coverage)
    assert statuses[0]["answer_status"] == "covered_model_reported"
    assert statuses[0]["claim_indices"] == [0]
    assert statuses[1]["answer_status"] == "unresolved"
    assert statuses[1]["claim_indices"] == []
    assert plan[0]["source_candidates"] == [{"source_id": 1}]


def test_prompt_plan_is_opt_in(monkeypatch):
    source = {
        "citation_number": 1,
        "id": "source-a",
        "qualified": "pkg.get_path",
        "path": "pkg.py",
        "kind": "function",
        "source": "def get_path(value):\n    return value\n",
        "start_line": 1,
    }
    monkeypatch.delenv("DEVPILOT_QA_DETAIL_PLAN", raising=False)
    baseline = json.loads(
        answer_request("What does get_path return?", [source])[0]["messages"][1]["content"]
    )
    assert "detail_source_plan" not in baseline
    monkeypatch.setenv("DEVPILOT_QA_DETAIL_PLAN", "1")
    candidate = json.loads(
        answer_request("What does get_path return?", [source])[0]["messages"][1]["content"]
    )
    assert candidate["detail_source_plan"]
    assert candidate["detail_source_plan"][0]["source_candidates"][0]["source_id"] == 1


def test_plan_keeps_state_and_alternative_obligations_distinct():
    source = {
        "citation_number": 1,
        "qualified": "pkg.act",
        "path": "pkg.py",
        "source": "def act(state):\n    state.update({})\n    return state\n",
        "start_line": 1,
    }
    state_plan = detail_source_plan("How does act update state before it returns?", [source])
    assert {row["dimension"] for row in state_plan} >= {"state", "results", "order"}
    exception_plan = detail_source_plan(
        "Which conditions raise RuntimeError versus ValueError?", [source]
    )
    assert any(row["dimension"] == "errors" for row in exception_plan)
    assert any(len(row["alternatives"]) == 2 for row in exception_plan)
