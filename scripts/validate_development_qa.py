"""Check detailed development labels against their stored pinned snapshots."""

import json
import sqlite3
from pathlib import Path

from backend.qa_cases import validate_case

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "evaluation/qa-quality-2026-10-16"


def validate() -> dict:
    cases = json.loads((BASE / "development-cases.json").read_text())["cases"]
    snapshots = {}
    for group in ("networkx", "behavior"):
        snapshots.update(json.loads((BASE / f"baseline-{group}/snapshots.json").read_text()))
    checked = 0
    for case in cases:
        snapshot = snapshots[case["repository"]]
        db_group = (
            "networkx-2026-10-06" if case["repository"] == "networkx" else "behavior-2026-10-05"
        )
        db_path = ROOT / ".devpilot" / db_group / "devpilot.sqlite3"
        with sqlite3.connect(db_path) as connection:
            files = dict(
                connection.execute(
                    "SELECT path,content FROM files WHERE repo_id=?", (snapshot["id"],)
                )
            )
        validate_case(case, snapshot, source_files=files)
        checked += 1
    return {"cases": checked, "repositories": sorted({case["repository"] for case in cases})}


if __name__ == "__main__":
    print(json.dumps(validate()))
