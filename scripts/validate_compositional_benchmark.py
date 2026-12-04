"""Validate v2 witnesses, repository separation, source readiness, and frozen inputs."""

import json
import sqlite3

from backend.qa_atomic import validate_atomic_collection, validate_cycle_manifest
from scripts.build_compositional_cases import BASE, ROOT, sha
from scripts.freeze_compositional_benchmark import current_manifest, validate_source_review
from scripts.register_compositional_regressions import verify_historical


def validate():
    snapshots = json.loads((BASE / "snapshots.json").read_text())
    cases = sum(
        [
            json.loads((BASE / f"{split}-cases.json").read_text())["cases"]
            for split in ("development", "holdout", "regression")
        ],
        [],
    )
    inventory = json.loads((BASE / "history-inventory.json").read_text())
    stored = {}
    with sqlite3.connect(ROOT / ".devpilot/compositional-qa-data/devpilot.sqlite3") as connection:
        for name, snapshot in snapshots.items():
            state = connection.execute(
                "SELECT fingerprint,status FROM repositories WHERE id=?", (snapshot["id"],)
            ).fetchone()
            if state != (snapshot["fingerprint"], "ready"):
                raise ValueError(f"Pinned ready snapshot missing: {name}")
            if not snapshot.get("index_status", {}).get("semantic_ready"):
                raise ValueError(f"Snapshot lacks embedding readiness: {name}")
            stored[name] = dict(
                connection.execute(
                    "SELECT path,content FROM files WHERE repo_id=?", (snapshot["id"],)
                )
            )
    result = validate_atomic_collection(
        cases, snapshots, stored, previously_seen=inventory["repository_names"]
    )
    verify_historical(json.loads((BASE / "historical-input-lock.json").read_text()))
    mapping = json.loads((BASE / "regression-map.json").read_text())
    if mapping["atomic_case_file_sha256"] != sha(BASE / "regression-cases.json"):
        raise ValueError("Regression map belongs to a changed rubric")
    frozen_path = BASE / "freeze.json"
    if frozen_path.exists():
        frozen = json.loads(frozen_path.read_text())
        checkpoint_path = BASE / "checkpoint.json"
        if checkpoint_path.exists():
            checkpoint = json.loads(checkpoint_path.read_text())
            if checkpoint.get("benchmark_freeze_sha256") != sha(frozen_path):
                raise ValueError("Benchmark freeze differs from saved checkpoint")
        validate_cycle_manifest(frozen, current_manifest())
        validate_source_review(
            cases,
            json.loads((BASE / "independent-source-review.json").read_text()),
            json.loads((BASE / "source-adjudication.json").read_text()),
        )
    return result


if __name__ == "__main__":
    print(json.dumps(validate(), indent=2))
