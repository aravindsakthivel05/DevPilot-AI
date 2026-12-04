"""Atomic source witnesses retain v1 compatibility and expose real line gaps."""

from copy import deepcopy

import pytest

from backend.qa_atomic import (
    meaningful_python_lines,
    validate_atomic_case,
    validate_cycle_manifest,
    witness_coverage,
    witness_hash,
)

SOURCE = 'def f(value):\n    """Documentation."""\n    # comment\n    return value\n'


def fixture():
    evidence = {
        "id": "return",
        "path": "pkg.py",
        "owner": "f",
        "start_line": 1,
        "end_line": 4,
        "anchor_text": "return value",
        "witness_lines": [1, 4],
        "witness_sha256": witness_hash("pkg.py", SOURCE, [1, 4]),
    }
    snapshot = {"commit": "a" * 40, "fingerprint": "b" * 64}
    case = {
        "schema_version": 2,
        "id": "one",
        "repository": "pkg",
        "split": "development",
        **snapshot,
        "question": "What does f return?",
        "answerable": True,
        "patterns": ["pass_through"],
        "evidence": [evidence],
        "details": [
            {
                "id": "value",
                "fact_key": "return.value",
                "kind": "return",
                "text": "Returns the incoming value",
                "evidence_ids": ["return"],
            }
        ],
        "reviews": [
            {"reviewer": "source reader", "method": "pinned source reading", "independent": False}
        ],
    }
    return case, snapshot


def test_comments_and_docstrings_are_not_required_executable_witnesses():
    case, snapshot = fixture()
    validate_atomic_case(case, snapshot, source_files={"pkg.py": SOURCE})
    assert meaningful_python_lines(SOURCE) == {1, 4}
    coverage = witness_coverage(case["evidence"][0], [1, 4])
    assert coverage["executable_witness_complete"]
    assert not coverage["exact_range_complete"]
    assert witness_coverage(case["evidence"][0], [1])["missing_witness_lines"] == [4]


def test_reject_stale_source_duplicate_facts_and_bad_links():
    case, snapshot = fixture()
    with pytest.raises(ValueError, match="fingerprint"):
        validate_atomic_case(
            case, snapshot | {"fingerprint": "c" * 64}, source_files={"pkg.py": SOURCE}
        )
    with pytest.raises(ValueError, match="witness changed"):
        validate_atomic_case(
            case,
            snapshot,
            source_files={"pkg.py": SOURCE.replace("return value", "return value + 1")},
        )
    for mutation, message in (
        ("absent", "Missing"),
        ("comment", "not executable"),
        ("duplicate", "Duplicate"),
        ("link", "unknown"),
    ):
        changed = deepcopy(case)
        if mutation == "absent":
            changed["evidence"][0]["witness_lines"] = []
        elif mutation == "comment":
            changed["evidence"][0]["witness_lines"] = [3]
        elif mutation == "duplicate":
            changed["details"].append(changed["details"][0] | {"id": "other"})
        else:
            changed["details"][0]["evidence_ids"] = ["unknown"]
        with pytest.raises(ValueError, match=message):
            validate_atomic_case(changed, snapshot, source_files={"pkg.py": SOURCE})


def test_owner_and_frozen_role_setting_model_changes_are_rejected():
    case, snapshot = fixture()
    case["evidence"][0]["owner"] = "Different.f"
    with pytest.raises(ValueError, match="owner"):
        validate_atomic_case(case, snapshot, source_files={"pkg.py": SOURCE})
    lock = {
        "schema_version": 2,
        "files": {"cases": "frozen-hash"},
        "repository_roles": {"pkg": "holdout"},
        "models": {"generator": "digest"},
        "settings": {"repeats": 3},
        "gates": {"latency_ratio_max": 1.2},
        "schedule_sha256": "fixed-schedule",
    }
    validate_cycle_manifest(lock, deepcopy(lock))
    for key, value in (
        ("files", {"cases": "changed"}),
        ("repository_roles", {"pkg": "development"}),
        ("models", {"generator": "other"}),
        ("settings", {"repeats": 1}),
        ("gates", {"latency_ratio_max": 2}),
    ):
        with pytest.raises(ValueError, match=key):
            validate_cycle_manifest(lock, lock | {key: value})
