"""Freeze checks fail closed without invoking a provider or target repository."""

import json
from copy import deepcopy

import pytest

from backend.qa_atomic import validate_atomic_collection, validate_cycle_manifest
from backend.qa_cases import canonical_hash
from scripts.freeze_compositional_benchmark import (
    INPUTS,
    current_manifest,
    planned_schedule,
    validate_source_review,
)
from tests.test_qa_atomic import SOURCE, fixture


def reviewed():
    case, _ = fixture()
    cases = [case]
    review = {
        "complete": True,
        "cases_hash": canonical_hash(cases),
        "reviews": [
            {
                "case_id": "one",
                "case_hash": canonical_hash(case),
                "decisions": [{"detail_id": "value", "supported": False}],
            }
        ],
    }
    adjudication = {
        "cases_hash": canonical_hash(cases),
        "disagreements": [
            {
                "case_id": "one",
                "detail_id": "value",
                "resolution": "supported_by_pinned_source",
                "reason": "return value passes through the input",
                "witnesses": [{"evidence_id": "return", "path": "pkg.py", "lines": [1, 4]}],
            }
        ],
        "unresolved": [],
    }
    return cases, review, adjudication


def test_review_must_be_complete_current_and_adjudicated():
    cases, review, adjudication = reviewed()
    validate_source_review(cases, review, adjudication)
    with pytest.raises(ValueError, match="stale"):
        validate_source_review(cases, review | {"cases_hash": "old"}, adjudication)
    with pytest.raises(ValueError, match="Unresolved"):
        validate_source_review(cases, review, adjudication | {"disagreements": []})
    changed = deepcopy(adjudication)
    changed["disagreements"][0]["witnesses"][0]["lines"] = [3]
    with pytest.raises(ValueError, match="coordinates"):
        validate_source_review(cases, review, changed)
    with pytest.raises(ValueError, match="set changed"):
        validate_source_review(cases, review | {"reviews": []}, adjudication)


def test_schedule_preserves_three_repeats_and_gates_holdout():
    cases = [
        {"id": "dev", "split": "development", "answerable": True},
        {"id": "guard", "split": "regression", "answerable": False},
        {"id": "fresh", "split": "holdout", "answerable": True},
    ]
    schedule = planned_schedule(cases)
    runs = schedule["development_and_seen_regression"]
    assert len(runs) == len({r["id"] for r in runs}) == 24
    assert {r["repeat"] for r in runs} == {1, 2, 3}
    assert all(r["case_id"] != "fresh" for r in runs)
    assert len(schedule["fresh_holdout_gated"]) == 2
    assert not schedule["optional_interaction"]["scheduled"]
    orders = [
        [r["variant"] for r in runs if r["case_id"] == "dev" and r["repeat"] == n]
        for n in (1, 2, 3)
    ]
    assert len({tuple(order) for order in orders}) == 3


def test_repository_roles_and_past_seen_holdout_are_rejected():
    case, snapshot = fixture()
    guard = deepcopy(case)
    guard.update(id="two", split="holdout", published_results_seen=False)
    sources = {"pkg": {"pkg.py": SOURCE}}
    with pytest.raises(ValueError, match="spans evaluation roles"):
        validate_atomic_collection([case, guard], {"pkg": snapshot}, sources)
    with pytest.raises(ValueError, match="previously seen"):
        validate_atomic_collection([guard], {"pkg": snapshot}, sources, previously_seen=["PKG"])


def test_manifest_recomputes_input_hashes_instead_of_trusting_saved_files(tmp_path):
    base = tmp_path / "evaluation" / "cycle"
    base.mkdir(parents=True)
    for name in INPUTS:
        path = base / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}")
    (base / "settings.json").write_text(
        json.dumps({"models": {"generator": "digest"}, "gates": {"latency": 1.2}})
    )
    for split in ("development", "holdout", "regression"):
        (base / f"{split}-cases.json").write_text(
            json.dumps({"cases": [{"repository": split, "split": split}]})
        )
    lock = current_manifest(base)
    validate_cycle_manifest(lock, current_manifest(base))
    (base / "development-cases.json").write_text(
        json.dumps({"cases": [{"repository": "changed", "split": "development"}]})
    )
    with pytest.raises(ValueError, match="files"):
        validate_cycle_manifest(lock, current_manifest(base))
