"""Build a stage-level development QA report from freshly reviewed outputs."""

import argparse
import hashlib
import json
import sqlite3
from pathlib import Path

from backend.qa_cases import canonical_hash
from backend.qa_diagnosis import attribute_failures
from backend.qa_manifest import validate_frozen_files
from backend.qa_metrics import summarize_quality
from backend.qa_trace import trace_required_evidence

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "evaluation/qa-quality-2026-10-16"


def report(review_path: Path, variant="baseline") -> dict:
    if variant not in (
        "baseline",
        "crossfile",
        "selection-off",
        "paired-baseline",
        "detail-plan",
        "predicate-review",
        "combined",
    ):
        raise ValueError("Unsupported run variant")
    manifest = json.loads((BASE / "comparison-manifest.json").read_text())
    validate_frozen_files(manifest, BASE)
    cases = json.loads((BASE / "development-cases.json").read_text())["cases"]
    reviews = json.loads(review_path.read_text())
    by_review = {row["case_id"]: row for row in reviews["cases"]}
    if set(by_review) != {case["id"] for case in cases}:
        raise ValueError("Fresh source review must cover every development case")
    outputs = {}
    run_metadata = {}
    backend_hash = None
    for stage in ("networkx", "behavior"):
        path = BASE / f"{variant}-{stage}/results.json"
        data = json.loads(path.read_text())
        if not data.get("backend_unchanged"):
            raise ValueError(f"Backend changed during {stage} baseline")
        if (
            data["model"] != manifest["models"]["generator"]["name"]
            or data["embedding_model"] != manifest["models"]["embedding"]["name"]
        ):
            raise ValueError(f"Model settings differ from frozen comparison manifest: {stage}")
        question_bytes = (BASE / f"{variant}-{stage}/questions.json").read_bytes()
        if data["questions_sha256"] != hashlib.sha256(question_bytes).hexdigest():
            raise ValueError(f"Question set changed during {stage} baseline")
        digest = canonical_hash(data["backend_hashes"])
        if backend_hash is not None and digest != backend_hash:
            raise ValueError("Backend changed between paired development stages")
        backend_hash = digest
        run_metadata[stage] = {
            "model": data["model"],
            "embedding_model": data["embedding_model"],
            "questions_sha256": data["questions_sha256"],
            "backend_hashes_sha256": digest,
            "repeats": data["repeats"],
            "backend_unchanged": data["backend_unchanged"],
        }
        for row in data["results"]:
            if row["case_id"] in outputs:
                raise ValueError("Duplicate answer result")
            outputs[row["case_id"]] = row
    scored = []
    diagnoses = []
    for case in cases:
        row = outputs.get(case["id"])
        if row is None:
            scored.append({"case_id": case["id"], "status": "missing"})
            continue
        answer = row.get("result")
        if answer is None:
            scored.append({"case_id": case["id"], "status": "failed", "error": row.get("error")})
            continue
        repository = case["repository"]
        db_group = "networkx-2026-10-06" if repository == "networkx" else "behavior-2026-10-05"
        db_path = ROOT / ".devpilot" / db_group / "devpilot.sqlite3"
        repo_id = json.loads(
            (
                BASE
                / f"baseline-{'networkx' if repository == 'networkx' else 'behavior'}/snapshots.json"
            ).read_text()
        )[repository]["id"]
        with sqlite3.connect(db_path) as connection:
            stored = {
                path: content
                for path, content in connection.execute(
                    "SELECT path,content FROM files WHERE repo_id=?", (repo_id,)
                )
            }
        if case["answerable"]:
            evidence_trace = trace_required_evidence(case, answer, stored)
            diagnoses.append(attribute_failures(case, evidence_trace, by_review[case["id"]]))
        else:
            evidence_trace = {"case_id": case["id"], "evidence": []}
        scored.append(
            {
                "case_id": case["id"],
                "status": "completed",
                "abstained": answer.get("abstained"),
                "elapsed_ms": answer.get("elapsed_ms"),
                "stage_timings_ms": answer.get("stage_timings_ms", {}),
                "reviewed_claim_count": len(answer.get("claims", [])),
                "review": by_review[case["id"]],
                "evidence_trace": evidence_trace,
            }
        )
    summary = summarize_quality(cases, scored)
    return {
        "source_review": str(review_path.resolve().relative_to(ROOT)),
        "variant": variant,
        "manifest": "evaluation/qa-quality-2026-10-16/comparison-manifest.json",
        "run_metadata": run_metadata,
        "limitations": [
            "Published development questions and prior answers have been seen; this is paired development evidence only.",
            "Source labels and fresh answer judgments require manual review; model acceptance is not a truth label.",
            "Development detail links were manually refined from pinned source; labels may still miss useful supporting ranges.",
        ],
        "summary": summary,
        "scored_rows": scored,
        "diagnoses": diagnoses,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_review", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--variant",
        choices=(
            "baseline",
            "crossfile",
            "selection-off",
            "paired-baseline",
            "detail-plan",
            "predicate-review",
            "combined",
        ),
        default="baseline",
    )
    args = parser.parse_args()
    args.output.write_text(json.dumps(report(args.source_review, args.variant), indent=2) + "\n")
