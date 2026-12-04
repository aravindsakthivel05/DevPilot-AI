"""Score the locked diagnostic holdout from fresh, explicit source reviews."""

import json
import sqlite3
from pathlib import Path

from backend.qa_cases import canonical_hash
from backend.qa_diagnosis import attribute_failures
from backend.qa_manifest import validate_frozen_files
from backend.qa_metrics import summarize_quality
from backend.qa_trace import trace_required_evidence
from scripts.decide_qa_candidate import decide
from scripts.prepare_qa_holdout import BASE, HOLDOUT, ROOT, VARIANTS, digest, validate_lock
from scripts.test_new_repositories import hashes, save


def score(cases, run, reviews, stored):
    by_review = {row["case_id"]: row for row in reviews["cases"]}
    outputs = {row["case_id"]: row for row in run["results"]}
    expected = {case["id"] for case in cases}
    if set(by_review) != expected or len(by_review) != len(reviews["cases"]):
        raise ValueError("Source reviews must cover every scheduled holdout case exactly once")
    if not set(outputs) <= expected or len(outputs) != len(run["results"]):
        raise ValueError("Unexpected or duplicate holdout answer")
    scored, diagnoses = [], []
    for case in cases:
        row = outputs.get(case["id"], {})
        answer = row.get("result")
        result = {"case_id": case["id"], "status": "missing"}
        if row.get("error") or (row and answer is None):
            result.update(status="failed", error=row.get("error"))
        elif answer is not None:
            attempts = answer.get("generation_diagnostics", {}).get("attempts", [])
            if not answer.get("generated") and any(
                attempt.get("outcome") == "provider_failure" for attempt in attempts
            ):
                result.update(status="unavailable", error=answer.get("warning"))
                scored.append(result)
                continue
            trace = (
                trace_required_evidence(case, answer, stored)
                if case["answerable"]
                else {"case_id": case["id"], "evidence": []}
            )
            if case["answerable"]:
                diagnoses.append(attribute_failures(case, trace, by_review[case["id"]]))
            result.update(
                status="completed",
                abstained=answer.get("abstained"),
                elapsed_ms=answer.get("elapsed_ms"),
                stage_timings_ms=answer.get("stage_timings_ms", {}),
                reviewed_claim_count=len(answer.get("claims", [])),
                evidence_trace=trace,
                review=by_review[case["id"]],
            )
        scored.append(result)
    return {
        "summary": summarize_quality(cases, scored),
        "scored_rows": scored,
        "diagnoses": diagnoses,
    }


def promotion_decision(baseline, candidate, development, gate):
    result = decide(baseline, candidate, gate)
    return {
        "assessment_type": "user_approved_diagnostic_holdout",
        "development_gate_passed": development["accepted"],
        "holdout_gate": result,
        "promote": development["accepted"] and result["accepted"],
        "default": "predicate-review"
        if development["accepted"] and result["accepted"]
        else "baseline",
    }


def main():
    manifest = json.loads((BASE / "comparison-manifest.json").read_text())
    validate_frozen_files(manifest, BASE)
    lock = json.loads((HOLDOUT / "assessment-lock.json").read_text())
    identity = lock["identity"]
    validate_lock(lock, identity)
    if hashes() != identity["backend_hashes"]:
        raise ValueError("Backend changed after the holdout lock")
    for path, key in (
        (BASE / "comparison-manifest.json", "manifest_sha256"),
        (HOLDOUT / "qa-cases.json", "cases_sha256"),
        (HOLDOUT / "snapshots.json", "snapshots_sha256"),
        (ROOT / "scripts/test_new_repositories.py", "runner_sha256"),
        (ROOT / "scripts/prepare_qa_holdout.py", "launcher_sha256"),
        (BASE / "predicate-review-decision.json", "development_decision_sha256"),
    ):
        if digest(path) != identity[key]:
            raise ValueError(f"Locked input changed: {path}")
    cases = json.loads((HOLDOUT / "qa-cases.json").read_text())["cases"]
    snapshots = json.loads((HOLDOUT / "snapshots.json").read_text())
    with sqlite3.connect(
        Path(identity["common_environment"]["DEVPILOT_DATA"]) / "devpilot.sqlite3"
    ) as connection:
        stored = dict(
            connection.execute(
                "SELECT path,content FROM files WHERE repo_id=?", (snapshots["attrs"]["id"],)
            )
        )
    reports, raw = {}, {}
    for variant in VARIANTS:
        run = json.loads((HOLDOUT / variant / "results.json").read_text())
        if (
            run["backend_hashes"] != identity["backend_hashes"]
            or not run.get("backend_unchanged")
            or run["questions_sha256"] != lock["questions_sha256"]
            or run["split"] != "holdout"
            or run["repeats"] != 1
            or run["model"] != identity["models"]["generator"]["name"]
            or run["embedding_model"] != identity["models"]["embedding"]["name"]
        ):
            raise ValueError(f"Holdout run differs from lock: {variant}")
        reviews = json.loads((HOLDOUT / variant / "source-review.json").read_text())
        report = score(cases, run, reviews, stored)
        report.update(
            variant=variant,
            manifest="evaluation/qa-quality-2026-10-16/comparison-manifest.json",
            assessment_lock_sha256=digest(HOLDOUT / "assessment-lock.json"),
            source_review_sha256=digest(HOLDOUT / variant / "source-review.json"),
            run_metadata={
                "holdout": {
                    "backend_hashes_sha256": canonical_hash(run["backend_hashes"]),
                    "questions_sha256": run["questions_sha256"],
                    "models": identity["models"],
                    "repeats": 1,
                    "backend_unchanged": run["backend_unchanged"],
                }
            },
        )
        reports[variant] = report
        raw[variant] = {row["case_id"]: row for row in run["results"]}
        save(HOLDOUT / variant / "summary.json", report)
    paired = []
    for case in cases:
        cid = case["id"]
        item = {"case_id": cid}
        pools = []
        for variant in VARIANTS:
            answer = raw[variant].get(cid, {}).get("result", {})
            pools.append(
                {
                    source["id"]
                    for source in answer.get("evidence_ledger", {}).get("sources", [])
                    if "retrieved" in source["stages"]
                }
            )
            item[variant] = {
                "outcome": next(
                    row for row in reports[variant]["summary"]["cases"] if row["case_id"] == cid
                ),
                "usage": answer.get("usage", {}),
                "elapsed_ms": answer.get("elapsed_ms"),
            }
        item["same_initial_retrieved_pool"] = pools[0] == pools[1]
        paired.append(item)
    development = json.loads((BASE / "predicate-review-decision.json").read_text())
    decision = promotion_decision(
        reports["baseline"], reports["predicate-review"], development, manifest["gate"]["holdout"]
    )
    decision["same_initial_retrieved_pools"] = all(
        row["same_initial_retrieved_pool"] for row in paired
    )
    if not decision["same_initial_retrieved_pools"]:
        decision["holdout_gate"]["accepted"] = False
        decision["promote"] = False
        decision["default"] = "baseline"
    decision["assessment_lock_sha256"] = digest(HOLDOUT / "assessment-lock.json")
    save(HOLDOUT / "comparison.json", {"paired_cases": paired, "reports": reports})
    save(HOLDOUT / "decision.json", decision)
    print(json.dumps(decision, indent=2))


if __name__ == "__main__":
    main()
