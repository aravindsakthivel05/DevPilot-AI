"""Immutable comparison inputs for repository QA experiments."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from pathlib import Path

REQUIRED_LOCK_FIELDS = (
    "case_files",
    "review_files",
    "repositories",
    "models",
    "settings",
    "gate",
)


def validate_run_manifest(lock: Mapping, run: Mapping) -> None:
    """Refuse a comparison after any frozen input or decision rule changes."""
    for field in REQUIRED_LOCK_FIELDS:
        if field not in lock or field not in run:
            raise ValueError(f"Missing comparison manifest field: {field}")
        if run[field] != lock[field]:
            raise ValueError(f"Comparison {field} differs from frozen manifest")
    gate = lock["gate"]
    if gate != {
        "development": {
            "fully_adequate_delta": "positive",
            "detail_coverage_delta": "positive",
            "unsupported_claim_count_delta": "nonpositive",
            "false_abstention_count_delta": "nonpositive",
            "correct_abstention_count_delta": "nonnegative",
            "median_latency_ratio_max": 1.2,
        },
        "holdout": {
            "fully_adequate_delta": "positive",
            "detail_coverage_delta": "positive",
            "unsupported_claim_count_delta": "nonpositive",
            "false_abstention_count_delta": "nonpositive",
            "correct_abstention_count_delta": "nonnegative",
            "median_latency_ratio_max": 1.2,
        },
    }:
        raise ValueError("Frozen promotion gate differs from the reviewed design")


def validate_frozen_files(lock: Mapping, base: Path) -> None:
    """Reject edits to the pinned questions, details, or review decisions."""
    paths = {
        "development": base / "development-cases.json",
        "holdout": base / "holdout/qa-cases.json",
        "holdout_independent": base / "holdout/independent-review.json",
        "holdout_adjudication": base / "holdout/review-adjudication.json",
    }
    expected = {**lock["case_files"], **lock["review_files"]}
    for name, path in paths.items():
        if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != expected[name]:
            raise ValueError(f"Frozen question or rubric file changed: {name}")
