"""Reference published attrs results without rewriting their frozen rubric or scores."""

import json

from scripts.build_compositional_cases import BASE, ROOT, sha
from scripts.test_new_repositories import save

OLD = ROOT / "evaluation/qa-quality-2026-10-16"
HISTORICAL = (
    "case-freeze.json",
    "comparison-manifest.json",
    "holdout/qa-cases.json",
    "holdout/snapshots.json",
    "holdout/assessment-lock.json",
    "holdout/decision.json",
    "holdout/baseline/results.json",
    "holdout/baseline/source-review.json",
    "holdout/baseline/summary.json",
    "holdout/predicate-review/results.json",
    "holdout/predicate-review/source-review.json",
    "holdout/predicate-review/summary.json",
)


def verify_historical(lock):
    for relative, expected in lock.items():
        if sha(ROOT / relative) != expected:
            raise ValueError(f"Historical frozen input changed: {relative}")


def main():
    lock_path = BASE / "historical-input-lock.json"
    if lock_path.exists():
        lock = json.loads(lock_path.read_text())
    else:
        lock = {str((OLD / name).relative_to(ROOT)): sha(OLD / name) for name in HISTORICAL}
        save(lock_path, lock)
    verify_historical(lock)
    original = json.loads((OLD / "holdout/qa-cases.json").read_text())["cases"]
    reviews = {
        r["case_id"]: r
        for r in json.loads((OLD / "holdout/baseline/source-review.json").read_text())["cases"]
    }
    new = json.loads((BASE / "regression-cases.json").read_text())["cases"]
    by_original = {case["original_case_id"]: case for case in new}
    if set(by_original) != {case["id"] for case in original}:
        raise ValueError("All three published attrs cases must be registered")
    rows = []
    for old in original:
        case = by_original[old["id"]]
        if any(case[key] != old[key] for key in ("question", "commit", "fingerprint")):
            raise ValueError("Regression question or source identity changed")
        if not old["answerable"]:
            continue
        expected = {detail["id"] for detail in old["details"]}
        if {d["original_detail_id"] for d in case["details"]} != expected:
            raise ValueError("Atomic regression mapping is incomplete or unknown")
        for detail, covered in zip(
            old["details"], reviews[old["id"]]["required_detail_coverage"], strict=True
        ):
            rows.append(
                {
                    "original_case_id": old["id"],
                    "original_detail_id": detail["id"],
                    "original_detail": detail["text"],
                    "previously_covered": covered,
                    "atomic_case_id": case["id"],
                    "atomic_detail_ids": [
                        d["id"] for d in case["details"] if d["original_detail_id"] == detail["id"]
                    ],
                }
            )
    covered = sum(row["previously_covered"] for row in rows)
    if len(rows) != 14 or covered != 4:
        raise ValueError("Published ten-missing/four-covered rubric was not preserved")
    result = {
        "purpose": "Seen regression mapping, not a replacement score for old outputs",
        "historical_inputs": "historical-input-lock.json",
        "original_detail_count": 14,
        "original_covered": 4,
        "original_missing": 10,
        "case_count": len(new),
        "atomic_case_file_sha256": sha(BASE / "regression-cases.json"),
        "mappings": rows,
        "false_rejection_case": "attrs-evolve",
        "original_rubric_score_required": True,
    }
    path = BASE / "regression-map.json"
    if (BASE / "freeze.json").exists() and json.loads(path.read_text()) != result:
        raise ValueError("Frozen regression map changed")
    save(path, result)
    print(
        "Registered 3 seen cases: all 10 missing and 4 covered details; historical hashes unchanged"
    )


if __name__ == "__main__":
    main()
