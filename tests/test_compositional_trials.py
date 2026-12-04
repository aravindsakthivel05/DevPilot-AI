"""Identity, resumption, independent judgments and paired gate arithmetic."""

from copy import deepcopy

import pytest

from scripts import compositional_trials as trials
from scripts import review_compositional_trials as review
from scripts import summarize_compositional_trials as summary


def test_schedule_is_frozen_counterbalanced_and_never_includes_holdout():
    rows = trials.schedule()
    assert len(rows) == 216 and len({r["id"] for r in rows}) == 216
    assert {r["repeat"] for r in rows} == {1, 2, 3}
    assert {r["variant"] for r in rows} == set(summary.VARIANTS)
    assert {r["split"] for r in rows} == {"development", "regression"}
    for case in trials.cases():
        matching = [r for r in rows if r["case_id"] == case["id"]]
        assert len(matching) == 12
        assert (
            len({tuple(r["variant"] for r in matching if r["repeat"] == i) for i in (1, 2, 3)}) == 3
        )


@pytest.mark.parametrize(
    "field", ["backend", "runner", "models", "indexes", "files", "effective_baseline_environment"]
)
def test_incompatible_resume_rejected(field, monkeypatch):
    current = {
        k: {"locked": "yes"}
        for k in [
            "backend",
            "runner",
            "models",
            "indexes",
            "files",
            "effective_baseline_environment",
        ]
    }
    lock = {"identity": deepcopy(current), "schedule": []}
    monkeypatch.setattr(trials, "schedule", lambda: [])
    trials.validate_lock(lock, current)
    current[field]["locked"] = "changed"
    with pytest.raises(ValueError, match="incompatible resume"):
        trials.validate_lock(lock, current)


def test_interrupted_intent_becomes_terminal_without_regeneration():
    row = {"id": "r1/case/baseline", "status": "in_progress", "requests": [{"status": "returned"}]}
    result = trials.recover_interrupted(row)
    assert result["status"] == "interrupted" and result["requests"] == row["requests"]
    assert trials.recover_interrupted(result) == result


def test_ambient_override_rejected_before_configuration(monkeypatch):
    monkeypatch.setenv("DEVPILOT_VERIFY_CLAIMS", "0")
    with pytest.raises(ValueError, match="Unfrozen ambient"):
        trials.configure(reject_ambient=True)


def test_positive_judgments_require_actual_claim_and_provided_basis():
    task = {"id": "d.return", "kind": "detail", "final_claims": [{"id": "f0"}]}
    row = {
        "id": task["id"],
        "verdict": "supported",
        "claim_ids": ["f0"],
        "basis": [{"path": "a.py", "start_line": 2, "end_line": 2}],
        "reason": "Return expression",
        "typeerror_outcome": False,
    }
    source = [{"path": "a.py", "lines": [{"line": 2, "text": "return value"}]}]
    assert review.validate_judgments([task], [row], source) == [row]
    for patch in (
        {"claim_ids": []},
        {"claim_ids": ["invented"]},
        {"basis": []},
        {"basis": [{"path": "a.py", "start_line": 1, "end_line": 1}]},
    ):
        with pytest.raises(ValueError):
            review.validate_judgments([task], [{**row, **patch}], source)
    claim = {"id": "f0", "kind": "final_claim", "sources": []}
    with pytest.raises(ValueError, match="outside supplied"):
        review.validate_judgments([claim], [{**row, "id": "f0", "claim_ids": []}], source)


def test_review_schema_and_batches_bounded_without_changing_source_budget():
    case = trials.cases()[0]
    tasks = [
        {"id": f"f{i}", "kind": "final_claim", "claim": {"text": "A fact"}, "sources": []}
        for i in range(19)
    ]
    groups = review.batches(case, tasks, [])
    assert [len(g) for g in groups] == [8, 8, 3]
    assert sum(groups, []) == tasks
    for group in groups:
        payload = review.payload(case, group, [])
        assert payload["options"]["num_ctx"] == 8192 and payload["options"]["num_predict"] <= 2048
        assert payload["options"]["temperature"] == 0


def aggregates():
    baseline = {
        "scheduled": 45,
        "covered_details": 120,
        "fully_adequate": 3,
        "unsupported_claims": 0,
        "false_rejections": 2,
        "false_abstentions": 0,
        "correct_abstentions": 9,
        "latency": {"p50": 100, "count": 36},
        "missing_reviews": 0,
        "failed_or_unavailable": 0,
        "uncertain_claims": 0,
    }
    candidate = {
        **baseline,
        "covered_details": 150,
        "fully_adequate": 6,
        "false_rejections": 0,
        "latency": {"p50": 110, "count": 36},
    }
    return baseline, candidate


def regression_rows():
    mapping = trials.read(trials.BASE / "regression-map.json")
    rows = []
    for case in [c for c in trials.cases() if c["split"] == "regression"]:
        originals = {
            m["original_detail_id"]: True
            for m in mapping["mappings"]
            if m["atomic_case_id"] == case["id"]
        }
        for repeat in (1, 2, 3):
            rows.append(
                {
                    "case_id": case["id"],
                    "repeat": repeat,
                    "answerable": case["answerable"],
                    "original_details": dict(originals),
                    "review_complete": True,
                    "unsupported_claims": [],
                    "uncertain_claims": [],
                    "false_rejections": [],
                    "false_abstention": False,
                }
            )
    return rows, mapping


def gate(baseline, candidate, regressions, mapping, **kw):
    repeats = [(baseline, candidate)] * 3
    return summary.candidate_gate(
        baseline,
        candidate,
        repeats,
        regressions,
        regressions,
        mapping,
        paired_integrity=kw.get("paired_integrity", True),
    )


def test_gate_requires_adequacy_repeats_cost_and_original_four_retention():
    b, c = aggregates()
    rows, mapping = regression_rows()
    passing = gate(b, c, rows, mapping)
    assert passing["eligible"] and passing["positive_repeats"] == 3
    for change in (
        {"fully_adequate": b["fully_adequate"]},
        {"unsupported_claims": 1},
        {"false_rejections": 3},
        {"correct_abstentions": 8},
        {"latency": {"p50": 121, "count": 36}},
        {"missing_reviews": 1},
        {"uncertain_claims": 1},
    ):
        assert not gate(b, {**c, **change}, rows, mapping)["eligible"]
    assert not gate(b, c, rows, mapping, paired_integrity=False)["eligible"]
    assert not summary.candidate_gate(
        b, c, [(b, c), (b, b), (b, b)], rows, rows, mapping, paired_integrity=True
    )["eligible"]
    lost = deepcopy(rows)
    for row in lost:
        if row["answerable"]:
            row["original_details"] = {k: False for k in row["original_details"]}
    assert not gate(b, c, lost, mapping)["eligible"]


def test_unsupported_claim_cannot_satisfy_a_detail_and_false_rejection_is_separate(monkeypatch):
    case = {
        "id": "case",
        "answerable": True,
        "split": "development",
        "details": [{"id": "return"}],
        "evidence": [],
    }
    tasks = [
        {"id": "d.return", "kind": "detail"},
        {"id": "f0", "kind": "final_claim"},
        {
            "id": "a0.c0",
            "kind": "rejected_claim",
            "claim": {"text": "A valid partial error outcome"},
            "recovered_in_final": False,
        },
    ]
    monkeypatch.setattr(summary, "tasks_for", lambda c, r: tasks)
    run = {
        "id": "r1/case/baseline",
        "case_id": "case",
        "variant": "baseline",
        "repeat": 1,
        "status": "completed",
        "wall_seconds": 1,
        "result": {"generated": True, "abstained": False},
    }
    judgments = [
        {"id": "d.return", "verdict": "supported", "claim_ids": ["f0"]},
        {"id": "f0", "verdict": "unsupported"},
        {"id": "a0.c0", "verdict": "supported", "typeerror_outcome": True},
    ]
    row = summary.score(
        case,
        run,
        {"complete": True, "batches": [{"status": "completed", "judgments": judgments}]},
        {"mappings": []},
    )
    assert row["covered_details"] == 0 and not row["fully_adequate"]
    assert len(row["false_rejections"]) == 1 and row["false_rejections"][0]["typeerror_outcome"]


def test_terminal_record_seal_detects_changed_answers_and_settings():
    spec = trials.schedule()[0]
    env = {**trials.read(trials.BASE / "settings.json")["environment"], **trials.EXPLICIT_DEFAULTS}
    lock = {"identity_sha256": "locked", "identity": {"effective_baseline_environment": env}}
    row = trials.seal(
        {
            **spec,
            "identity_sha256": "locked",
            "status": "completed",
            "effective_environment": env,
            "result": {"answer": "original"},
        }
    )
    trials.validate_saved_run(row, spec, lock)
    changed = deepcopy(row)
    changed["result"]["answer"] = "edited"
    with pytest.raises(ValueError, match="terminal outcome changed"):
        trials.validate_saved_run(changed, spec, lock)
    changed = deepcopy(row)
    changed["effective_environment"]["DEVPILOT_OLLAMA_NUM_CTX"] = "16384"
    changed = trials.seal(changed)
    with pytest.raises(ValueError, match="effective settings"):
        trials.validate_saved_run(changed, spec, lock)


def test_inference_receives_question_only_and_intent_is_saved_before_provider(
    tmp_path, monkeypatch
):
    from backend import providers
    from backend.rag import pipeline

    case = trials.cases()[0]
    spec = trials.schedule()[0]
    monkeypatch.setattr(trials, "OUTPUT", tmp_path)
    monkeypatch.setattr(
        trials, "configure", lambda variant: {"request": {"mode": "hybrid", "limit": 8, "hops": 2}}
    )
    monkeypatch.setattr(trials, "observation", lambda: {"fixture": True})
    monkeypatch.setattr(
        providers,
        "request",
        lambda endpoint, payload: {"choices": [{"message": {"content": "fixture"}}]},
    )
    monkeypatch.setattr(
        pipeline,
        "generate",
        lambda *args, **kwargs: providers.request(
            "chat/completions", {"model": "fixture", "messages": []}
        ),
    )

    def answer(rid, question, **kwargs):
        assert question == case["question"] and "details" not in kwargs
        path = trials.row_path(spec)
        assert trials.read(path)["status"] == "in_progress"
        pipeline.generate(question, [{"source": "def f(): pass", "path": "a.py"}])
        return {"answer": "fixture", "generation_diagnostics": {"selected_attempt": 1}}

    monkeypatch.setattr(pipeline, "answer", answer)
    row = trials.run_one(spec, case, {"identity_sha256": "fixture-lock"})
    assert row["status"] == "completed" and len(row["requests"]) == 1
    assert trials.read(trials.row_path(spec))["record_sha256"] == trials.seal(row)["record_sha256"]
