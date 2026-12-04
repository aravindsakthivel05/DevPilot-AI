"""Controlled source/reviewer fixtures, not benchmark answer trials."""

import json
from copy import deepcopy

import pytest

from backend import providers
from backend.claim_audit import audit
from backend.rag import omission_review as review
from backend.rag.claim_repair import feedback, preserves
from backend.rag.source_checklist import build_checklist
from tests.test_source_checklist import claim, source

CODE = """def evolve(*args):
    try:
        (inst,) = args
    except ValueError:
        raise TypeError("one instance required") from None
    return inst
"""


def context(item):
    return providers.answer_request("What does evolve return?", [item])[1]


def test_exception_paths_bind_translation_unpacking_and_cause_without_executing():
    item = source(CODE, executable_complete=True)
    paths = review.exception_paths(context(item))
    assert len(paths) == 1
    assert paths[0]["caught"] == "ValueError"
    assert paths[0]["raised"].startswith("TypeError(")
    assert paths[0]["try_body"] == ["inst, = args"]
    assert paths[0]["cause"] == "None"
    assert paths[0]["context_complete"]
    assert paths[0]["witness_lines"] == [11, 12, 13, 14]
    sparse = context(item)
    sparse[0]["lines"] = [r for r in sparse[0]["lines"] if r["line"] != 12]
    sparse[0]["executable_complete"] = False
    assert review.exception_paths(sparse) == []  # missing try body is not reconstructed
    nested = source(
        """def f():
    try:
        run()
    except ValueError:
        try:
            fallback()
        except KeyError:
            raise TypeError() from None
""",
        executable_complete=True,
    )
    row = review.exception_paths(context(nested))[0]
    assert row["caught"] == "KeyError"
    assert row["try_body"] == ["fallback()"]


@pytest.mark.parametrize(
    "text,verdict",
    [
        ("evolve raises TypeError with zero or multiple positional instances.", "supported"),
        ("evolve raises TypeError when ValueError is caught during unpacking.", "supported"),
        ("evolve always raises TypeError for one positional instance.", "unsupported"),
    ],
)
def test_structural_reviewer_keeps_partial_paraphrase_and_can_reject_wrong_condition(
    monkeypatch, text, verdict
):
    monkeypatch.setenv("DEVPILOT_QA_OMISSION_REVIEW", "1")
    monkeypatch.setenv("DEVPILOT_VERIFY_CLAIMS", "1")
    monkeypatch.setenv("DEVPILOT_QA_PREDICATE_REVIEW", "0")
    item = source(CODE, qualified="pkg.evolve", executable_complete=True)
    plan = build_checklist("Which errors does evolve raise?", [item])
    calls = []

    def request(endpoint, payload):
        calls.append(endpoint)
        body = json.loads(payload["messages"][1]["content"])
        assert body["exception_paths"][0]["caught"] == "ValueError"
        assert "literal guard identifiers" in payload["messages"][0]["content"]
        return {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "decisions": [
                                    {
                                        "claim_index": 0,
                                        "verdict": verdict,
                                        "reason": "Fixture verdict from supplied try/unpack/handler/raise path.",
                                        "basis": [
                                            {"source_id": 1, "start_line": 12, "end_line": 14}
                                        ],
                                    }
                                ],
                                "coverage": [
                                    {
                                        "aspect_id": 1,
                                        "status": "partial",
                                        "missing_details": ["translation mechanism"],
                                    }
                                ],
                                "source_checklist_coverage": [],
                            }
                        )
                    }
                }
            ]
        }

    result, metrics, _ = audit(
        [claim(text, first=10, last=15)],
        ["Which errors does evolve raise?"],
        context(item),
        request,
        8192,
        source_checklist=plan,
    )
    assert len(calls) == metrics["provider_calls"] == 1
    assert (result[0]["status"] == "supported") == (verdict == "supported")
    assert not metrics["deterministic_guard_rejections"]
    assert metrics["coverage"][0]["status"] == "partial"


def omission_fixture():
    plan = build_checklist("What does helper return?", [source()])
    rows = [
        {
            "item_id": r["id"],
            "status": "missing",
            "claim_indices": [],
            "basis": [{"source_id": 1, "start_line": 11, "end_line": 11}],
        }
        for r in plan["items"]
    ]
    return plan, rows


def test_missing_return_requires_review_basis_and_repair_preserves_claims(monkeypatch):
    monkeypatch.setenv("DEVPILOT_QA_OMISSION_REVIEW", "1")
    plan, rows = omission_fixture()
    old = [claim("helper is defined.", first=10, last=10)]
    checked = review.reconcile_review(plan, rows, old)
    assert checked["items"][0]["repair_eligible"]
    msg = json.loads(feedback({"claims": old, "omission_review": checked}))
    assert msg["retained_claims"][0]["text"] == old[0]["text"]
    assert msg["source_supported_omissions"][0]["basis"]
    added = claim("helper returns value.")
    assert preserves(old, old + [added])
    assert not preserves(old, [added])
    assert not preserves(
        old,
        [added],
        [
            {
                "previous_text": old[0]["text"],
                "replacement_text": added["text"],
                "review_status": "supported",
                "basis": [],
            }
        ],
    )
    assert preserves(
        old,
        [added],
        [
            {
                "previous_text": old[0]["text"],
                "replacement_text": added["text"],
                "review_status": "supported",
                "basis": rows[0]["basis"],
            }
        ],
    )
    missing_basis = deepcopy(rows)
    missing_basis[0]["basis"] = []
    assert not review.repair_items(
        {"omission_review": review.reconcile_review(plan, missing_basis, old)}
    )
    assert (
        feedback(
            {"claims": old, "omission_review": review.reconcile_review(plan, missing_basis, old)}
        )
        is None
    )


@pytest.mark.parametrize(
    "mutation",
    [
        "unknown_id",
        "bool_index",
        "duplicate",
        "missing_source",
        "truncated",
        "wrong_basis",
        "covered_by_mention",
    ],
)
def test_invalid_or_uncertain_items_never_authorize_repair(mutation):
    plan, rows = omission_fixture()
    if mutation == "unknown_id":
        rows[0]["item_id"] = "invented"
    elif mutation == "bool_index":
        rows[0]["claim_indices"] = [False]
    elif mutation == "duplicate":
        rows += rows
    elif mutation == "missing_source":
        plan["items"][0]["source_candidates"] = []
    elif mutation == "truncated":
        plan["items"][0]["source_candidates"][0]["context_incomplete"] = True
    elif mutation == "wrong_basis":
        rows[0]["basis"][0]["end_line"] = 100
    elif mutation == "covered_by_mention":
        rows[0].update(status="covered", claim_indices=[0])
    result = review.reconcile_review(plan, rows, [claim("helper is defined.")])
    assert not any(r["repair_eligible"] for r in result["items"])
    assert all(r["status"] != "supported_model_reported" for r in result["items"])


def test_review_only_leaves_generator_payload_unchanged_and_rejects_older_experiments(monkeypatch):
    monkeypatch.setenv("DEVPILOT_QA_OMISSION_REVIEW", "0")
    baseline = providers.answer_request("What does helper return?", [source()])
    monkeypatch.setenv("DEVPILOT_QA_OMISSION_REVIEW", "1")
    assert providers.answer_request("What does helper return?", [source()]) == baseline
    review.validate_settings()
    for name in (
        "DEVPILOT_QA_PREDICATE_REVIEW",
        "DEVPILOT_QA_DETAIL_PLAN",
        "DEVPILOT_QA_CROSSFILE_READS",
    ):
        monkeypatch.setenv(name, "1")
        with pytest.raises(ValueError, match="separately"):
            review.validate_settings()
        monkeypatch.setenv(name, "0")


def test_missing_surrounding_source_remains_uncertain_and_invalid_review_keeps_claim(monkeypatch):
    monkeypatch.setenv("DEVPILOT_QA_OMISSION_REVIEW", "1")
    monkeypatch.setenv("DEVPILOT_VERIFY_CLAIMS", "1")
    item = source(
        '    raise TypeError("bad")\n', start_line=14, truncated=True, executable_complete=False
    )
    paths = review.exception_paths(context(item))
    assert not paths or not paths[0]["context_complete"]
    good = source(CODE, qualified="pkg.evolve", executable_complete=True)
    old = claim("evolve raises TypeError with zero positional instances.", first=10, last=15)

    def response(endpoint, payload):
        return {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "decisions": [
                                    {
                                        "claim_index": 0,
                                        "verdict": "supported",
                                        "reason": "Fixture source review.",
                                    }
                                ],
                                "coverage": [
                                    {"aspect_id": 1, "status": "partial", "missing_details": []}
                                ],
                                "source_checklist_coverage": "invalid",
                            }
                        )
                    }
                }
            ]
        }

    plan = build_checklist("Which errors does evolve raise?", [good])
    result, metrics, _ = audit(
        [old],
        ["Which errors does evolve raise?"],
        context(good),
        response,
        8192,
        source_checklist=plan,
    )
    assert result == [old]
    checked = review.reconcile_review(plan, metrics["source_checklist_coverage"], result)
    assert checked["review_status"] == "invalid_or_unavailable"
    assert not review.repair_items({"omission_review": checked})
    # Empty bounded plans are valid and add no bogus required item schema.
    empty = {**plan, "items": []}
    result, metrics, _ = audit(
        [old],
        ["Which errors does evolve raise?"],
        context(good),
        response,
        8192,
        source_checklist=empty,
    )
    assert result == [old] and metrics["status"] == "completed"


def test_review_aids_do_not_read_files_or_claim_runtime_truth(monkeypatch):
    import builtins
    from pathlib import Path

    plan, rows = omission_fixture()

    def fail(*args, **kwargs):
        raise AssertionError("Inference must use only supplied source")

    monkeypatch.setattr(builtins, "open", fail)
    monkeypatch.setattr(Path, "open", fail)
    paths = review.exception_paths([source(CODE, executable_complete=True)])
    checked = review.reconcile_review(plan, rows, [claim("helper is defined.")])
    assert paths[0]["structural_only"]
    assert not checked["semantic_support_proven"]
