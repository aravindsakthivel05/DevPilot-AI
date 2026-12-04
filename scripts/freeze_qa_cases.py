"""Pin repository-separated development and unseen QA holdout labels."""

import argparse
import hashlib
import json
from pathlib import Path

from backend.qa_cases import canonical_hash, validate_collection


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def freeze(development: Path, holdout: Path, independent_review: Path, adjudication: Path) -> dict:
    dev_cases = json.loads(development.read_text())["cases"]
    holdout_cases = json.loads(holdout.read_text())["cases"]
    reviews = json.loads(independent_review.read_text())
    decisions = json.loads(adjudication.read_text())
    if any(case["split"] != "development" for case in dev_cases):
        raise ValueError("Development set contains a non-development case")
    if any(
        case["split"] != "holdout" or case.get("published_results_seen") for case in holdout_cases
    ):
        raise ValueError("Holdout set contains a seen or non-holdout case")
    snapshots = {
        case["repository"]: {"commit": case["commit"], "fingerprint": case["fingerprint"]}
        for case in dev_cases + holdout_cases
    }
    validate_collection(dev_cases + holdout_cases, snapshots)
    if reviews["cases_hash"] != canonical_hash(holdout_cases):
        raise ValueError("Independent review targets a different holdout rubric")
    if decisions["case_hash_reviewed"] != reviews["cases_hash"]:
        raise ValueError("Adjudication targets a different holdout rubric")
    if decisions["remaining_unresolved_disagreements"]:
        raise ValueError("Holdout has unresolved source-review disagreements")
    reviewed = {row["case_id"] for row in reviews["reviews"]}
    answerable = {case["id"] for case in holdout_cases if case["answerable"]}
    if reviewed != answerable:
        raise ValueError("Independent review does not cover every answerable holdout case")
    return {
        "schema_version": 1,
        "state": "frozen_before_candidate_runs",
        "human_reviewed": False,
        "development": {"sha256": sha256_file(development), "cases": len(dev_cases)},
        "holdout": {"sha256": sha256_file(holdout), "cases": len(holdout_cases)},
        "independent_review_sha256": sha256_file(independent_review),
        "adjudication_sha256": sha256_file(adjudication),
        "repositories": {
            name: {"commit": value["commit"], "fingerprint": value["fingerprint"]}
            for name, value in sorted(snapshots.items())
        },
        "repository_splits": {
            "development": sorted({case["repository"] for case in dev_cases}),
            "holdout": sorted({case["repository"] for case in holdout_cases}),
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("development", type=Path)
    parser.add_argument("holdout", type=Path)
    parser.add_argument("independent_review", type=Path)
    parser.add_argument("adjudication", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = freeze(args.development, args.holdout, args.independent_review, args.adjudication)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
