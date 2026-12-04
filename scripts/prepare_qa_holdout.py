"""Lock and run the user-approved diagnostic holdout without changing promotion rules."""

import argparse
import hashlib
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen

from backend.qa_cases import canonical_hash
from backend.qa_manifest import validate_frozen_files
from scripts.test_new_repositories import hashes, save

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "evaluation/qa-quality-2026-10-16"
HOLDOUT = BASE / "holdout"
LOCK = HOLDOUT / "assessment-lock.json"
COMMON_ENV = {
    "DEVPILOT_DATA": str(ROOT / ".devpilot/qa-quality-data"),
    "DEVPILOT_LLM_BASE_URL": "http://127.0.0.1:11434/v1",
    "DEVPILOT_LLM_MODEL": "qwen2.5-coder:14b",
    "DEVPILOT_VERIFY_MODEL": "qwen2.5-coder:14b",
    "DEVPILOT_EMBEDDING_BASE_URL": "http://127.0.0.1:11434/v1",
    "DEVPILOT_EMBEDDING_MODEL": "nomic-embed-text:latest",
    "DEVPILOT_PROVIDER_TIMEOUT_SECONDS": "180",
    "DEVPILOT_VERIFY_CLAIMS": "1",
    "DEVPILOT_LANGGRAPH_ENABLED": "0",
    "DEVPILOT_LEGACY_EXECUTION": "0",
    "DEVPILOT_MODEL_SOURCE_SELECTION": "1",
    "DEVPILOT_QA_CROSSFILE_READS": "0",
    "DEVPILOT_QA_DETAIL_PLAN": "0",
}
VARIANTS = {
    "baseline": {"DEVPILOT_QA_PREDICATE_REVIEW": "0"},
    "predicate-review": {"DEVPILOT_QA_PREDICATE_REVIEW": "1"},
}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def identity():
    manifest = json.loads((BASE / "comparison-manifest.json").read_text())
    validate_frozen_files(manifest, BASE)
    development = json.loads((BASE / "predicate-review-networkx/results.json").read_text())
    backend = hashes()
    if backend != development["backend_hashes"]:
        raise ValueError("Backend differs from the development candidate")
    with urlopen("http://127.0.0.1:11434/api/tags", timeout=10) as response:
        available = {row["name"]: row["digest"] for row in json.load(response)["models"]}
    for model in manifest["models"].values():
        if available.get(model["name"]) != model["digest"]:
            raise ValueError(f"Frozen model unavailable or changed: {model['name']}")
    return {
        "backend_hashes": backend,
        "backend_hashes_sha256": canonical_hash(backend),
        "manifest_sha256": digest(BASE / "comparison-manifest.json"),
        "cases_sha256": digest(HOLDOUT / "qa-cases.json"),
        "snapshots_sha256": digest(HOLDOUT / "snapshots.json"),
        "runner_sha256": digest(ROOT / "scripts/test_new_repositories.py"),
        "launcher_sha256": digest(__file__),
        "development_decision_sha256": digest(BASE / "predicate-review-decision.json"),
        "models": manifest["models"],
        "common_environment": COMMON_ENV,
        "variants": VARIANTS,
    }


def prepare_questions():
    cases = json.loads((HOLDOUT / "qa-cases.json").read_text())["cases"]
    snapshots = json.loads((HOLDOUT / "snapshots.json").read_text())
    # Adapt labels only for the older runner's ancillary anchor diagnostics.
    # Final scoring uses every exact source range in the unchanged qa-cases.json.
    with sqlite3.connect(Path(COMMON_ENV["DEVPILOT_DATA"]) / "devpilot.sqlite3") as connection:
        connection.row_factory = sqlite3.Row
        questions = []
        for case in cases:
            sources = []
            for evidence in case["evidence"]:
                symbol = connection.execute(
                    "SELECT name FROM symbols WHERE repo_id=? AND path=? "
                    "AND start_line<=? AND end_line>=? "
                    "ORDER BY end_line-start_line LIMIT 1",
                    (
                        snapshots[case["repository"]]["id"],
                        evidence["path"],
                        evidence["start_line"],
                        evidence["end_line"],
                    ),
                ).fetchone()
                if symbol is None:
                    raise ValueError(f"No indexed symbol for {case['id']}: {evidence['id']}")
                sources.append(
                    {
                        "path": evidence["path"],
                        "name": symbol["name"],
                        "anchor_line": evidence["start_line"],
                        "anchor_text": evidence["anchor_text"],
                    }
                )
            questions.append(
                {
                    "id": case["id"],
                    "repository": case["repository"],
                    "question": case["question"],
                    "answerable": case["answerable"],
                    "difficulty": "multi-file" if case["answerable"] else "guard",
                    "expected_sources": sources,
                    "expected_answer": [detail["text"] for detail in case["details"]],
                }
            )
    return {"cases": questions}


def validate_lock(lock, current):
    if lock["identity"] != current:
        raise ValueError("Frozen holdout code, configuration, model, or input changed")
    for variant in VARIANTS:
        folder = HOLDOUT / variant
        if digest(folder / "questions.json") != lock["questions_sha256"]:
            raise ValueError("Derived runner questions changed")
        if digest(folder / "snapshots.json") != current["snapshots_sha256"]:
            raise ValueError("Runner snapshot identities changed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("lock", "check", "run"))
    parser.add_argument("--variant", choices=tuple(VARIANTS))
    args = parser.parse_args()
    os.environ.update(COMMON_ENV)
    from scripts.validate_qa_cases import validate

    validate(HOLDOUT / "qa-cases.json", HOLDOUT / "snapshots.json")
    current = identity()
    if args.action == "lock" and not LOCK.exists():
        for variant in VARIANTS:
            if (HOLDOUT / variant / "results.json").exists():
                raise ValueError("Holdout answers exist before the candidate lock")
            folder = HOLDOUT / variant
            folder.mkdir(exist_ok=True)
            save(folder / "questions.json", prepare_questions())
            (folder / "snapshots.json").write_bytes((HOLDOUT / "snapshots.json").read_bytes())
        save(
            LOCK,
            {
                "locked_at": datetime.now(timezone.utc).isoformat(),
                "assessment_type": "user_approved_diagnostic_holdout",
                "authorization": "User: Okay now continueb with the next phase I aprrove the handout",
                "interpretation": "Approval to continue with the frozen holdout assessment.",
                "candidate": "predicate-review",
                "selection_reason": "Best development adequacy/detail gain; failed latency gate.",
                "development_gate_passed": False,
                "promotion_eligible": False,
                "run_order": ["baseline", "predicate-review"],
                "identity": current,
                "questions_sha256": digest(HOLDOUT / "baseline/questions.json"),
            },
        )
    lock = json.loads(LOCK.read_text())
    validate_lock(lock, current)
    print(
        f"Holdout lock verified: {lock['candidate']}; development gate remains failed", flush=True
    )
    if args.action == "run":
        if args.variant is None:
            parser.error("run requires --variant")
        if args.variant == "predicate-review":
            baseline = json.loads((HOLDOUT / "baseline/results.json").read_text())
            if not baseline.get("backend_unchanged"):
                raise ValueError("Finish the locked baseline before the candidate")
        env = os.environ | COMMON_ENV | VARIANTS[args.variant]
        python = ROOT / ".venv/bin/python"
        os.execve(
            python,
            [
                str(python),
                "-m",
                "scripts.test_new_repositories",
                "run",
                "--output",
                str(HOLDOUT / args.variant),
                "--split",
                "holdout",
            ],
            env,
        )


if __name__ == "__main__":
    main()
