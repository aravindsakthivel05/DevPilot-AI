"""Fixture provider exercises the actual generate/audit/repair loop."""

import json

import pytest

from backend import providers
from backend.rag import pipeline
from backend.rag.question_budget import CURRENT, QuestionBudget
from tests.test_composition_reads import store


@pytest.mark.parametrize(
    "mode,composition,checklist",
    [
        (m, False, False)
        for m in ["improve", "drop", "no_progress", "invalid", "failure", "budget", "deadline"]
    ]
    + [("improve", c, k) for c, k in [(True, False), (False, True), (True, True)]],
)
def test_one_review_repair_retains_sound_claims_and_exposes_stops(
    repo, monkeypatch, mode, composition, checklist
):
    symbols = store(repo, {"api.py": "def helper(value):\n    return value\n"})
    monkeypatch.setenv("DEVPILOT_QA_OMISSION_REVIEW", "1")
    monkeypatch.setenv("DEVPILOT_QA_SOURCE_CHECKLIST", str(int(checklist)))
    monkeypatch.setenv("DEVPILOT_QA_COMPOSITION_READS", str(int(composition)))
    monkeypatch.setenv("DEVPILOT_VERIFY_CLAIMS", "1")
    monkeypatch.setenv("DEVPILOT_LLM_MODEL", "fixture")
    monkeypatch.setenv("DEVPILOT_LLM_BASE_URL", "http://fixture/v1")
    monkeypatch.setenv("DEVPILOT_PROVIDER_TIMEOUT_SECONDS", "180")
    monkeypatch.setattr(providers, "_ollama_native_url", lambda cfg: None)
    count, generations, reviews = [], [], []
    now = [0.0]
    budget = QuestionBudget(clock=lambda: now[0])

    class Response:
        status_code = 200

        def __init__(self, content):
            self.content = content

        def json(self):
            return {"choices": [{"message": {"content": json.dumps(self.content)}}]}

    class Client:
        def post(self, url, *, json, headers):
            count.append(url)
            body = __import__("json").loads(json["messages"][-1]["content"])
            if "source_evidence" in body or "validation_error" in body:
                generations.append(body)
                if len(generations) == 2 and mode == "failure":
                    raise OSError("fixture unavailable")
                if len(generations) == 2 and mode == "invalid":
                    return Response({"claims": "bad"})
                old = {
                    "text": "helper is defined.",
                    "aspect_id": 1,
                    "status": "supported",
                    "citations": [{"source_id": 1, "start_line": 1, "end_line": 1}],
                }
                added = {
                    "text": "helper returns value.",
                    "aspect_id": 1,
                    "status": "supported",
                    "citations": [{"source_id": 1, "start_line": 2, "end_line": 2}],
                }
                claims = [old]
                if len(generations) == 2 and mode != "no_progress":
                    claims = [added] if mode == "drop" else [old, added]
                return Response({"claims": claims})
            reviews.append(body)
            items = body["source_checklist"]["items"]
            repaired = len(generations) == 2 and mode != "no_progress"
            if mode == "deadline":
                now[0] = 599.99  # still within first review, exhausted before retry check below
            decisions = [
                {
                    "claim_index": c["claim_index"],
                    "verdict": "supported",
                    "reason": "Fixture source review.",
                }
                for c in body["claims"]
            ]
            rows = [
                {
                    "item_id": r["id"],
                    "status": "covered" if repaired else "missing",
                    "claim_indices": [len(body["claims"]) - 1] if repaired else [],
                    "basis": [{"source_id": 1, "start_line": 2, "end_line": 2}],
                }
                for r in items
            ]
            return Response(
                {
                    "decisions": decisions,
                    "coverage": [
                        {
                            "aspect_id": 1,
                            "status": "complete" if repaired else "partial",
                            "missing_details": [] if repaired else ["return value"],
                        }
                    ],
                    "source_checklist_coverage": rows,
                }
            )

    monkeypatch.setattr(
        "backend.rag.question_budget.deadline_post",
        lambda timeout, base_url, url, payload, headers: Client().post(
            url, json=payload, headers=headers
        ),
    )

    # A source-selection fixture makes a real transport call, so it counts too.
    def select(repo_id, question, evidence):
        providers.request(
            "chat/completions",
            {
                "model": "fixture",
                "messages": [{"role": "user", "content": '{"source_evidence":[]}'}],
            },
        )
        generations.clear()
        if mode == "budget":
            for _ in range(2):
                budget.begin("earlier-stage", 180)
        if mode == "deadline":
            # Exhaust at the next pre-repair budget check, after the first review returns.
            original_check = budget.check

            def check(calls_needed=1):
                if reviews:
                    now[0] = 600
                return original_check(calls_needed)

            budget.check = check
        return evidence, {"provider_calls": 1}

    monkeypatch.setattr("backend.rag.source_selection.select", select)
    monkeypatch.setattr(pipeline, "retrieve", lambda *args, **kw: ([], None, False))
    token = CURRENT.set(budget)
    try:
        result = pipeline.answer_from_evidence(
            repo["id"], "What does helper return?", [symbols["helper"]], None, False, "lexical"
        )
    finally:
        CURRENT.reset(token)
    diagnostics = result["generation_diagnostics"]
    assert len(generations) <= 2
    assert len(budget.calls) <= 5
    assert "helper is defined" in result["answer"]
    if mode == "improve":
        assert "helper returns value" in result["answer"]
        assert diagnostics["selected_attempt"] == 2
        assert len(budget.calls) == 5  # selection + two generators + two reviews
        assert diagnostics["stopping_reason"] == "omission_retry_used"
    else:
        assert diagnostics["selected_attempt"] == 1
    if mode == "no_progress":
        assert diagnostics["stopping_reason"] == "no_progress"
    if mode == "budget":
        assert diagnostics["stopping_reason"] == "provider_call_budget_exhausted"
    if mode == "deadline":
        assert diagnostics["stopping_reason"] == "deadline_exhausted"
    if mode in ("failure", "invalid"):
        assert diagnostics["attempts"][-1]["outcome"] == (
            "provider_failure" if mode == "failure" else "invalid_model_output"
        )
    assert result["generated"]
    assert ("source_checklist" in result) is checklist
