"""Snapshot and source-link checks for reviewed QA labels."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from backend.qa_cases import validate_case, validate_collection
from backend.qa_manifest import validate_frozen_files, validate_run_manifest
from scripts.build_qa_manifest import build
from scripts.freeze_qa_cases import freeze
from scripts.import_historical_qa import FROZEN_HASHES, convert

COMMIT = "a" * 40
FINGERPRINT = "b" * 64
SNAPSHOT = {"commit": COMMIT, "fingerprint": FINGERPRINT}
SOURCE = {"pkg/module.py": "def run():\n    return 42\n"}


def sample_case():
    return {
        "id": "run-result",
        "repository": "example",
        "split": "development",
        "commit": COMMIT,
        "fingerprint": FINGERPRINT,
        "question": "What does run return?",
        "answerable": True,
        "evidence": [
            {
                "id": "source-1",
                "path": "pkg/module.py",
                "start_line": 2,
                "end_line": 2,
                "anchor_text": "return 42",
            }
        ],
        "details": [{"id": "detail-1", "text": "Returns 42", "evidence_ids": ["source-1"]}],
        "reviews": [{"reviewer": "reviewer-a", "method": "source review", "independent": True}],
    }


def test_valid_case_matches_pinned_stored_source():
    validate_case(sample_case(), SNAPSHOT, source_files=SOURCE)


@pytest.mark.parametrize(
    ("edit", "message"),
    [
        (lambda c: c.update(fingerprint="c" * 64), "fingerprint"),
        (lambda c: c.update(evidence=[]), "no required evidence"),
        (lambda c: c["details"][0].update(evidence_ids=["missing"]), "unknown evidence"),
        (lambda c: c["evidence"][0].update(start_line=3, end_line=3), "does not match"),
        (lambda c: c["evidence"][0].update(anchor_text="return 0"), "does not match"),
    ],
)
def test_rejects_stale_or_disconnected_labels(edit, message):
    case = deepcopy(sample_case())
    edit(case)
    with pytest.raises(ValueError, match=message):
        validate_case(case, SNAPSHOT, source_files=SOURCE)


def test_repositories_cannot_cross_development_and_holdout():
    development = sample_case()
    holdout = deepcopy(development)
    holdout.update(id="another", split="holdout")
    with pytest.raises(ValueError, match="spans development and holdout"):
        validate_collection([development, holdout], {"example": SNAPSHOT})


def test_published_cases_are_historical_and_preserve_frozen_detail_totals():
    imported = convert()
    assert imported["source_question_sha256"] == FROZEN_HASHES
    assert imported["case_count"] == 16
    assert imported["answerable_count"] == 11
    assert imported["answerable_detail_count"] == 71
    assert {
        case["repository"] for case in imported["cases"] if case["split"] == "historical_holdout"
    } == {
        "anyio",
        "pluggy",
    }
    assert all(case["published_results_seen"] for case in imported["cases"])
    assert all(
        detail["link_precision"] == "case_level_historical"
        for case in imported["cases"]
        for detail in case["details"]
    )


def test_new_holdout_is_disjoint_pinned_and_reviewed():
    root = Path(__file__).resolve().parents[1] / "evaluation/qa-quality-2026-10-16"
    frozen = freeze(
        root / "development-cases.json",
        root / "holdout/qa-cases.json",
        root / "holdout/independent-review.json",
        root / "holdout/review-adjudication.json",
    )
    assert frozen == json.loads((root / "case-freeze.json").read_text())
    assert set(frozen["repository_splits"]["development"]).isdisjoint(
        frozen["repository_splits"]["holdout"]
    )
    assert frozen["repository_splits"]["holdout"] == ["attrs"]


@pytest.mark.parametrize(
    ("field", "mutate"),
    [
        ("models", lambda m: m["models"]["generator"].update(digest="changed")),
        ("repositories", lambda m: m["repositories"]["attrs"].update(fingerprint="changed")),
        ("case_files", lambda m: m["case_files"].update(holdout="changed")),
        ("review_files", lambda m: m["review_files"].update(holdout_adjudication="changed")),
        ("gate", lambda m: m["gate"]["holdout"].update(median_latency_ratio_max=2.0)),
    ],
)
def test_manifest_rejects_model_snapshot_questions_rubric_or_gate_drift(field, mutate):
    lock = build()
    candidate = deepcopy(lock)
    mutate(candidate)
    with pytest.raises(ValueError, match=field):
        validate_run_manifest(lock, candidate)


def test_manifest_matches_frozen_files():
    root = Path(__file__).resolve().parents[1] / "evaluation/qa-quality-2026-10-16"
    lock = build()
    assert lock == json.loads((root / "comparison-manifest.json").read_text())
    validate_frozen_files(lock, root)
