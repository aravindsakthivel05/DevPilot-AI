"""One bounded generator request, opt-in prompts, and no benchmark data in inference."""

import builtins
import json
from pathlib import Path

import pytest

from backend import providers
from backend.evidence import estimated_tokens
from backend.question_analysis import answer_aspects
from backend.rag import pipeline
from backend.rag.source_checklist import build_checklist, prompt_cost, prompt_view
from tests.test_composition_reads import store
from tests.test_source_checklist import claim, declared, source


def test_disabled_request_is_identical_and_inference_does_not_open_evaluation_files(monkeypatch):
    monkeypatch.delenv("DEVPILOT_QA_SOURCE_CHECKLIST", raising=False)
    baseline = providers.answer_request("What does helper return?", [source()])
    monkeypatch.setenv("DEVPILOT_QA_SOURCE_CHECKLIST", "0")
    assert providers.answer_request("What does helper return?", [source()]) == baseline
    monkeypatch.setenv("DEVPILOT_QA_SOURCE_CHECKLIST", "1")
    original = builtins.open

    def guarded(file, *args, **kwargs):
        assert "evaluation/" not in str(file)
        return original(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", guarded)
    original_path_open = Path.open

    def guarded_path_open(path, *args, **kwargs):
        assert "evaluation/" not in str(path)
        return original_path_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", guarded_path_open)
    request = providers.answer_request("What does helper return?", [source()])[0]
    body = json.loads(request["messages"][1]["content"])
    assert body["source_checklist"] == prompt_view(
        build_checklist("What does helper return?", [source()])
    )
    assert "source_checklist_coverage" in request["_ollama_schema"]["required"]
    assert baseline[0]["max_tokens"] == request["max_tokens"]
    assert len(request["messages"]) == len(baseline[0]["messages"])


def test_generate_adds_no_provider_call_and_reconciles_actual_final_claims(monkeypatch):
    monkeypatch.setenv("DEVPILOT_QA_SOURCE_CHECKLIST", "1")
    monkeypatch.setenv("DEVPILOT_LLM_MODEL", "fixture")
    monkeypatch.setenv("DEVPILOT_VERIFY_CLAIMS", "0")
    calls = []
    evidence = [source()]
    plan = build_checklist("What does helper return?", evidence)

    def request(endpoint, payload):
        calls.append(endpoint)
        return {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "claims": [claim("helper returns value.")],
                                "source_checklist_coverage": declared(plan),
                            }
                        )
                    }
                }
            ]
        }

    monkeypatch.setattr(providers, "request", request)
    _, _, metrics = providers.generate("What does helper return?", evidence)
    assert len(calls) == metrics["provider_calls"] == 1
    assert metrics["source_checklist"]["items"][0]["status"] == "supported_model_reported"
    assert metrics["claims"][0]["text"] == "helper returns value."


def test_packing_charges_checklist_to_common_budget_and_links_only_supplied_lines(
    repo, monkeypatch
):
    symbols = store(
        repo,
        {
            "plan.py": "def helper(value):\n    if value is None:\n        return None\n    return value\n"
        },
    )
    monkeypatch.setenv("DEVPILOT_QA_SOURCE_CHECKLIST", "1")
    monkeypatch.setenv("DEVPILOT_SOURCE_TOKEN_BUDGET", "4096")
    monkeypatch.setenv("DEVPILOT_OLLAMA_NUM_CTX", "8192")
    question = "When does helper return None versus value, which arguments are used, and which conditions raise exceptions?"
    context = pipeline.generation_context(repo["id"], question, [symbols["helper"]])
    assert context
    plan = build_checklist(question, context)
    code_and_tables = sum(
        i["estimated_source_tokens"]
        + (estimated_tokens(json.dumps(i["behavior_table"])) if i["behavior_table"] else 0)
        for i in context
    )
    assert code_and_tables + prompt_cost(plan) <= 4096
    payload = providers.answer_request(question, context)[0]
    assert (
        sum(estimated_tokens(m["content"]) for m in payload["messages"])
        + providers.answer_output_tokens(answer_aspects(question))
        + 256
        <= 8192
    )
    available = {i["citation_number"]: i for i in context}
    for row in plan["items"]:
        for c in row["source_candidates"]:
            assert c["snapshot"] == repo["fingerprint"]
            assert set(c["witness_lines"]) <= set(available[c["source_id"]]["source_line_numbers"])
    monkeypatch.setenv("DEVPILOT_SOURCE_TOKEN_BUDGET", "128")
    assert pipeline.generation_context(repo["id"], question, [symbols["helper"]]) == []


def test_pipeline_returns_selected_attempt_checklist_and_old_plan_combination_is_rejected(
    repo, monkeypatch
):
    symbols = store(repo, {"api.py": "def helper(value):\n    return value\n"})
    monkeypatch.setenv("DEVPILOT_QA_SOURCE_CHECKLIST", "1")
    monkeypatch.setenv("DEVPILOT_LLM_MODEL", "fixture")
    monkeypatch.setattr(pipeline, "retrieve", lambda *a, **k: ([], None, False))

    def generate(question, context, **kwargs):
        from backend.rag.source_checklist import reconcile_checklist

        claims = [claim("helper returns value.", first=2, last=2)]
        plan = build_checklist(question, context)
        return (
            "helper returns value. [1]",
            {},
            {
                "claims": claims,
                "source_checklist": reconcile_checklist(plan, claims, declared(plan)),
            },
        )

    monkeypatch.setattr(pipeline, "generate", generate)
    result = pipeline.answer_from_evidence(
        repo["id"],
        "What does helper return?",
        [symbols["helper"]],
        None,
        False,
        "lexical",
        fixed_evidence=True,
    )
    assert result["source_checklist"]["items"]
    assert result["source_checklist"]["items"][0]["claim_indices"] == [0]
    monkeypatch.setenv("DEVPILOT_QA_DETAIL_PLAN", "1")
    with pytest.raises(ValueError, match="separate experiments"):
        providers.answer_request("What does helper return?", [source()])
