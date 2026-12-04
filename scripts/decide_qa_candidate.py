"""Apply the frozen QA promotion rule to reviewed aggregate reports."""

import argparse
import json
from pathlib import Path

BASE = Path(__file__).resolve().parents[1] / "evaluation/qa-quality-2026-10-16"


def decide(baseline, candidate, gate):
    before, after = baseline["summary"], candidate["summary"]
    checks = {
        "complete_schedule": (
            before["scheduled"] == after["scheduled"]
            and before["completed"] == after["completed"] == before["scheduled"]
            and not before["failed_or_missing"]
            and not after["failed_or_missing"]
            and not before["unavailable"]
            and not after["unavailable"]
            and not before.get("missing_reviews")
            and not after.get("missing_reviews")
            and before["covered_details"]["denominator"] == after["covered_details"]["denominator"]
            and before["fully_adequate"]["denominator"] == after["fully_adequate"]["denominator"]
        ),
        "adequacy_gain": after["fully_adequate"]["count"] > before["fully_adequate"]["count"],
        "detail_gain": after["covered_details"]["count"] > before["covered_details"]["count"],
        "unsupported_nonincrease": (
            after["unsupported_claims"]["count"] <= before["unsupported_claims"]["count"]
        ),
        "false_abstention_nonincrease": (
            after["abstention"]["false"] <= before["abstention"]["false"]
        ),
        "correct_abstention_nondecrease": (
            after["abstention"]["correct"] >= before["abstention"]["correct"]
        ),
    }
    old_latency = before["latency"]["answerable_end_to_end_ms"]["p50"]
    new_latency = after["latency"]["answerable_end_to_end_ms"]["p50"]
    checks["median_latency_limit"] = (
        isinstance(old_latency, (float, int))
        and isinstance(new_latency, (float, int))
        and new_latency <= old_latency * gate["median_latency_ratio_max"]
    )
    checks["frozen_manifest"] = baseline["manifest"] == candidate["manifest"]
    if "run_metadata" in baseline and "run_metadata" in candidate:
        checks["paired_backend"] = baseline["run_metadata"].keys() == candidate[
            "run_metadata"
        ].keys() and all(
            baseline["run_metadata"][stage]["backend_hashes_sha256"]
            == candidate["run_metadata"][stage]["backend_hashes_sha256"]
            for stage in baseline["run_metadata"]
        )
    elif "run_metadata" in baseline or "run_metadata" in candidate:
        checks["paired_backend"] = False
    return {
        "accepted": all(checks.values()),
        "checks": checks,
        "latency_ratio": (
            round(new_latency / old_latency, 4)
            if isinstance(old_latency, (float, int))
            and isinstance(new_latency, (float, int))
            and old_latency
            else None
        ),
        "counts": {
            "adequate": [before["fully_adequate"]["count"], after["fully_adequate"]["count"]],
            "covered_details": [
                before["covered_details"]["count"],
                after["covered_details"]["count"],
            ],
            "unsupported_claims": [
                before["unsupported_claims"]["count"],
                after["unsupported_claims"]["count"],
            ],
            "false_abstentions": [before["abstention"]["false"], after["abstention"]["false"]],
            "correct_abstentions": [
                before["abstention"]["correct"],
                after["abstention"]["correct"],
            ],
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--gate", choices=("development", "holdout"), default="development")
    args = parser.parse_args()
    manifest = json.loads((BASE / "comparison-manifest.json").read_text())
    baseline = json.loads(args.baseline.read_text())
    candidate = json.loads(args.candidate.read_text())
    decision = decide(baseline, candidate, manifest["gate"][args.gate])
    decision.update(
        gate=args.gate,
        baseline=str(args.baseline),
        candidate=str(args.candidate),
        manifest="evaluation/qa-quality-2026-10-16/comparison-manifest.json",
    )
    args.output.write_text(json.dumps(decision, indent=2) + "\n")
