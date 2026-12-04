"""Opt-in composition reads share the production selection and packing stages."""

import json

import pytest

from backend.evidence import estimated_tokens, source_lines
from backend.rag import composition_reads, investigation, pipeline
from backend.rag.evidence_ledger import build_evidence_ledger
from tests.test_composition_reads import no_search, store


def test_switch_off_keeps_original_reader_and_arguments(repo, monkeypatch):
    monkeypatch.delenv("DEVPILOT_QA_COMPOSITION_READS", raising=False)
    monkeypatch.setenv("DEVPILOT_QA_CROSSFILE_READS", "0")
    evidence = [{"id": "original"}]
    calls = []

    def old_reader(rid, question, items, search, **options):
        calls.append((rid, question, items, search, options))
        return items, {"baseline": True}

    monkeypatch.setattr(investigation, "recover", old_reader)
    monkeypatch.setattr(
        composition_reads,
        "recover_composition",
        lambda *a, **k: pytest.fail("disabled reader called"),
    )
    assert pipeline.read_selected_evidence(
        repo["id"], "question", evidence, source_limit=3, search=no_search
    ) == (evidence, {"baseline": True})
    assert calls == [(repo["id"], "question", evidence, no_search, {"limit": 3})]
    monkeypatch.setenv("DEVPILOT_QA_COMPOSITION_READS", "1")
    monkeypatch.setenv("DEVPILOT_QA_CROSSFILE_READS", "1")
    with pytest.raises(ValueError, match="separate experiments"):
        pipeline.read_selected_evidence(repo["id"], "question", evidence)


def test_stored_ranges_survive_context_packing_and_exclusions_are_distinct(repo, monkeypatch):
    symbols = store(
        repo,
        {
            "main.py": "DEFAULT = first(second)\ndef first(callback):\n    return callback(1)\ndef second(value):\n    return value\ndef caller():\n    return DEFAULT\n"
        },
    )
    monkeypatch.setenv("DEVPILOT_QA_COMPOSITION_READS", "1")
    monkeypatch.setenv("DEVPILOT_QA_CROSSFILE_READS", "0")
    monkeypatch.setenv("DEVPILOT_SOURCE_TOKEN_BUDGET", "4096")
    monkeypatch.setenv("DEVPILOT_OLLAMA_NUM_CTX", "8192")
    question = "How does DEFAULT use first and second?"
    original = [symbols["caller"]]
    gathered, trace = pipeline.read_selected_evidence(
        repo["id"], question, original, search=no_search
    )
    context = pipeline.generation_context(repo["id"], question, gathered)
    assert len(context) <= 8
    assert (
        sum(
            r["estimated_source_tokens"]
            + (estimated_tokens(json.dumps(r["behavior_table"])) if r["behavior_table"] else 0)
            for r in context
        )
        <= 4096
    )
    declaration = next(r for r in context if r["name"] == "DEFAULT")
    assert source_lines(declaration) == {1: "DEFAULT = first(second)"}
    assert trace["limits"] == {
        "sources": 12,
        "hops": 2,
        "source_tokens": 6000,
        "search_calls": 2,
        "wall_ms": 1000,
        "parsed_files": 16,
        "parse_bytes_per_file": 500000,
        "resolutions": 256,
    }
    ledger = build_evidence_ledger(
        repo["fingerprint"], original, original, gathered, context[:1], []
    )
    rows = {r["id"]: r for r in ledger["sources"]}
    missing = next(r for r in gathered if r["id"] not in {c["id"] for c in context[:1]})
    assert rows[missing["id"]]["excluded_reason"] == "context_budget_or_priority"
    assert "read" in rows[missing["id"]]["stage_line_numbers"]
    assert "context" not in rows[missing["id"]]["stage_line_numbers"]
    assert not rows[missing["id"]]["runtime_execution_proven"]


def test_pipeline_routes_opt_in_reads_after_selection_without_live_provider(repo, monkeypatch):
    symbols = store(repo, {"main.py": "VALUE = 1\ndef caller():\n    return VALUE\n"})
    monkeypatch.setenv("DEVPILOT_LLM_MODEL", "fixture")
    monkeypatch.setenv("DEVPILOT_QA_COMPOSITION_READS", "1")
    monkeypatch.setenv("DEVPILOT_QA_CROSSFILE_READS", "0")
    monkeypatch.setattr(pipeline, "retrieve", no_search)
    monkeypatch.setattr(pipeline, "generate", lambda *a, **k: ("caller returns VALUE. [1]", {}))
    result = pipeline.answer_from_evidence(
        repo["id"], "Explain caller", [symbols["caller"]], None, False, "lexical"
    )
    assert result["investigation"]["variant"] == "composition_reads_v1"
    assert result["investigation"]["source_selection"]["status"] == "disabled"
    assert any(r["composition_read"] for r in result["evidence_ledger"]["sources"])
