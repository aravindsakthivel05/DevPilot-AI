"""Validate frozen QA cases against an isolated indexed snapshot database."""

import argparse
import json
from pathlib import Path

from backend import db
from backend.qa_cases import validate_case, validate_collection


def validate(case_path: Path, snapshot_path: Path) -> dict:
    cases = json.loads(case_path.read_text())["cases"]
    snapshots = json.loads(snapshot_path.read_text())
    validate_collection(cases, snapshots)
    db.init()
    for case in cases:
        snapshot = snapshots[case["repository"]]
        repo = db.repository(snapshot["id"])
        if not repo or repo["fingerprint"] != snapshot["fingerprint"]:
            raise ValueError(f"Stored snapshot changed: {case['repository']}")
        with db.connection() as connection:
            files = {
                row["path"]: row["content"]
                for row in connection.execute(
                    "SELECT path,content FROM files WHERE repo_id=?", (snapshot["id"],)
                )
            }
        validate_case(case, snapshot, source_files=files)
    return {"case_count": len(cases), "repositories": sorted(snapshots)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", type=Path)
    parser.add_argument("snapshots", type=Path)
    args = parser.parse_args()
    print(json.dumps(validate(args.cases, args.snapshots)))
