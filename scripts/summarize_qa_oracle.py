"""Summarize the development-only reviewed-source oracle without treating it as retrieval."""

import argparse
import hashlib
import json
import sqlite3
from pathlib import Path

from backend.qa_manifest import validate_frozen_files
from backend.qa_metrics import summarize_quality
from backend.qa_trace import trace_required_evidence

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "evaluation/qa-quality-2026-10-16"


def report(review_path):
    manifest = json.loads((BASE / "comparison-manifest.json").read_text())
    validate_frozen_files(manifest, BASE)
    cases = json.loads((BASE / "development-cases.json").read_text())["cases"]
    reviews = json.loads(Path(review_path).read_text())
    by_review = {row["case_id"]: row for row in reviews["cases"]}
    if set(by_review) != {case["id"] for case in cases}:
        raise ValueError("Every oracle output needs a source review")
    runs = {}
    outputs = {}
    for stage in ("networkx", "behavior"):
        run = json.loads((BASE / f"oracle-{stage}.json").read_text())
        if not run.get("backend_unchanged"):
            raise ValueError("Oracle backend changed during run")
        if run["model_settings"] != manifest["models"] or run["settings"] != manifest["settings"]:
            raise ValueError("Oracle model or run settings changed")
        question_path = BASE / f"baseline-{stage}/questions.json"
        if run["question_sha256"] != hashlib.sha256(question_path.read_bytes()).hexdigest():
            raise ValueError("Oracle questions differ from baseline")
        runs[stage] = {
            "question_sha256": run["question_sha256"],
            "backend_hashes": run["backend_hashes"],
            "model_settings": run["model_settings"],
            "scheduled": len(run["results"]),
        }
        for row in run["results"]:
            if row["case_id"] in outputs:
                raise ValueError("Duplicate oracle case")
            outputs[row["case_id"]] = row
    scored = []
    for case in cases:
        row = outputs.get(case["id"])
        if row is None:
            scored.append({"case_id": case["id"], "status": "missing"})
            continue
        answer = row.get("result")
        if answer is None:
            scored.append({"case_id": case["id"], "status": "failed", "error": row.get("error")})
            continue
        if case["answerable"]:
            stage = "networkx" if case["repository"] == "networkx" else "behavior"
            db_group = "networkx-2026-10-06" if stage == "networkx" else "behavior-2026-10-05"
            repo_id = json.loads((BASE / f"baseline-{stage}/snapshots.json").read_text())[
                case["repository"]
            ]["id"]
            with sqlite3.connect(ROOT / ".devpilot" / db_group / "devpilot.sqlite3") as conn:
                stored = {
                    path: content
                    for path, content in conn.execute(
                        "SELECT path,content FROM files WHERE repo_id=?", (repo_id,)
                    )
                }
            evidence_trace = trace_required_evidence(case, answer, stored)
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
        "variant": "reviewed_source_only_oracle",
        "runs": runs,
        "summary": summary,
        "scored_rows": scored,
        "stage_caveat": "The oracle supplies reviewed source definitions directly. Its retrieved and selected trace fields mean supplied, not deployable retrieval. Compare context coverage and answer quality, not oracle retrieval recall.",
        "limitations": [
            "Only source definitions were sent to the generator; answers and detail labels were withheld.",
            "Source-only context is an upstream ceiling experiment and cannot be promoted as a retrieval system.",
            "Answer reviews are Codex source judgments, not independent human grades.",
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_review", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(report(args.source_review), indent=2) + "\n")
