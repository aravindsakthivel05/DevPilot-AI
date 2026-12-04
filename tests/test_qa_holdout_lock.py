"""A resumed holdout assessment must retain its code and frozen inputs."""

import pytest

from scripts import prepare_qa_holdout as holdout
from scripts.summarize_qa_holdout import score


def test_lock_rejects_changed_identity_or_runner_questions(tmp_path, monkeypatch):
    monkeypatch.setattr(holdout, "HOLDOUT", tmp_path)
    for variant in holdout.VARIANTS:
        folder = tmp_path / variant
        folder.mkdir()
        (folder / "questions.json").write_text("frozen questions")
        (folder / "snapshots.json").write_text("frozen snapshot")
    identity = {
        "backend_hashes_sha256": "backend-one",
        "snapshots_sha256": holdout.digest(tmp_path / "baseline/snapshots.json"),
        "models": {"generator": "frozen-digest"},
    }
    lock = {
        "identity": identity,
        "questions_sha256": holdout.digest(tmp_path / "baseline/questions.json"),
    }
    holdout.validate_lock(lock, identity.copy())
    for field, changed in (
        ("backend_hashes_sha256", "backend-two"),
        ("models", {"generator": "different-digest"}),
        ("snapshots_sha256", "changed-snapshot"),
    ):
        with pytest.raises(ValueError, match="Frozen holdout"):
            holdout.validate_lock(lock, identity | {field: changed})
    (tmp_path / "predicate-review/questions.json").write_text("changed question")
    with pytest.raises(ValueError, match="questions changed"):
        holdout.validate_lock(lock, identity)


def test_provider_fallback_is_unavailable_instead_of_a_scored_model_answer():
    cases = [
        {
            "id": "one",
            "answerable": True,
            "details": [{"id": "detail"}],
            "evidence": [{"id": "source"}],
        }
    ]
    run = {
        "results": [
            {
                "case_id": "one",
                "result": {
                    "generated": False,
                    "warning": "Operation not permitted",
                    "generation_diagnostics": {"attempts": [{"outcome": "provider_failure"}]},
                },
            }
        ]
    }
    reviews = {"cases": [{"case_id": "one", "correct": False, "required_detail_coverage": [False]}]}
    report = score(cases, run, reviews, {})
    assert report["summary"]["completed"] == 0
    assert report["summary"]["unavailable"] == ["one"]
    assert report["summary"]["covered_details"]["count"] == 0
