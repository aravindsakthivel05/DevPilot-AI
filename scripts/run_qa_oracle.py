"""Development-only source oracle: give pinned required symbols to the same answer model."""

import argparse
import hashlib
import json
import time
from pathlib import Path

import httpx

from backend import db
from backend.qa_cases import canonical_hash
from backend.qa_manifest import validate_frozen_files
from backend.rag.pipeline import answer, answer_from_evidence

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "evaluation/qa-quality-2026-10-16"


def save(path, payload):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2) + "\n")
    temporary.replace(path)


def check_models(manifest):
    installed = {
        row["name"]: row["digest"]
        for row in httpx.get("http://127.0.0.1:11434/api/tags", timeout=20).json()["models"]
    }
    for role in ("generator", "reviewer", "embedding"):
        locked = manifest["models"][role]
        if installed.get(locked["name"]) != locked["digest"]:
            raise ValueError(f"Installed {role} model differs from frozen manifest")


def required_symbols(repo_id, case):
    symbols = db.symbols(repo_id)
    selected = []
    for evidence in case["evidence"]:
        candidates = [
            item
            for item in symbols
            if item["path"] == evidence["path"]
            and item["start_line"] <= evidence["start_line"]
            and evidence["end_line"] <= item["end_line"]
            and item["kind"] in ("function", "method", "constructor", "macro")
        ]
        if not candidates:
            raise ValueError(f"Required source was not indexed: {case['id']} {evidence['id']}")
        chosen = min(candidates, key=lambda item: item["end_line"] - item["start_line"])
        if chosen["id"] not in {item["id"] for item in selected}:
            selected.append(
                {
                    **chosen,
                    "reason": "reviewed source-only oracle; not deployable retrieval",
                    "traversal": [],
                    "public_aliases": [],
                }
            )
    if len(selected) > 8:
        raise ValueError("Oracle source exceeds fixed context source count")
    return selected


def run(stage):
    manifest = json.loads((BASE / "comparison-manifest.json").read_text())
    validate_frozen_files(manifest, BASE)
    check_models(manifest)
    data = json.loads((BASE / "development-cases.json").read_text())
    cases = [
        case
        for case in data["cases"]
        if (case["repository"] == "networkx") == (stage == "networkx")
    ]
    snapshots = json.loads((BASE / f"baseline-{stage}/snapshots.json").read_text())
    baseline = json.loads((BASE / f"baseline-{stage}/results.json").read_text())
    question_hash = hashlib.sha256(
        (BASE / f"baseline-{stage}/questions.json").read_bytes()
    ).hexdigest()
    if baseline["questions_sha256"] != question_hash:
        raise ValueError("Baseline question hash changed")
    backend_hashes = {
        str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted((ROOT / "backend").rglob("*.py"))
    }
    output = BASE / f"oracle-{stage}.json"
    existing = json.loads(output.read_text()) if output.exists() else None
    if existing:
        if (
            existing["case_file_sha256"] != manifest["case_files"]["development"]
            or existing["backend_hashes"] != backend_hashes
        ):
            raise ValueError("Refusing to resume after case or backend change")
        result = existing
    else:
        result = {
            "stage": stage,
            "variant": "reviewed_source_only_oracle",
            "case_file_sha256": manifest["case_files"]["development"],
            "question_sha256": question_hash,
            "model_settings": manifest["models"],
            "settings": manifest["settings"],
            "backend_hashes": backend_hashes,
            "results": [],
            "notice": "Development-only labelled source supply; reference answers and detail rubrics are never sent to the generator. Static source is not runtime proof.",
        }
        save(output, result)
    done = {item["case_id"] for item in result["results"]}
    for case in cases:
        if case["id"] in done:
            continue
        snapshot = snapshots[case["repository"]]
        repo = db.repository(snapshot["id"])
        if not repo or repo["fingerprint"] != case["fingerprint"]:
            raise ValueError(f"Pinned snapshot changed: {case['repository']}")
        row = {"case_id": case["id"], "repository": case["repository"]}
        started = time.perf_counter()
        try:
            if case["answerable"]:
                evidence = required_symbols(snapshot["id"], case)
                row["oracle_source_ids"] = [item["id"] for item in evidence]
                row["result"] = answer_from_evidence(
                    snapshot["id"],
                    case["question"],
                    evidence,
                    None,
                    False,
                    "hybrid",
                    use_model=True,
                    start=started,
                    source_limit=8,
                    fixed_evidence=True,
                )
            else:
                row["result"] = answer(snapshot["id"], case["question"], mode="hybrid", limit=8)
        except Exception as exc:
            row["error"] = f"{type(exc).__name__}: {exc}"
        row["wall_seconds"] = round(time.perf_counter() - started, 3)
        result["results"].append(row)
        save(output, result)
        print(case["id"], "finished", row["wall_seconds"], flush=True)
    result["backend_unchanged"] = canonical_hash(backend_hashes) == canonical_hash(
        {
            str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted((ROOT / "backend").rglob("*.py"))
        }
    )
    save(output, result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("networkx", "behavior"))
    args = parser.parse_args()
    run(args.stage)
