"""Compare frozen development runs case by case, including cost and evidence stages."""

import argparse
import json
from pathlib import Path

BASE = Path(__file__).resolve().parents[1] / "evaluation/qa-quality-2026-10-16"


def _answer_rows(variant):
    rows = {}
    for stage in ("networkx", "behavior"):
        path = BASE / f"{variant}-{stage}/results.json"
        run = json.loads(path.read_text())
        for row in run["results"]:
            rows[row["case_id"]] = row.get("result")
    return rows


def compare(left_path, right_path, *, allow_backend_difference=False):
    left = json.loads(Path(left_path).read_text())
    right = json.loads(Path(right_path).read_text())
    if left["manifest"] != right["manifest"]:
        raise ValueError("Different comparison manifests")
    for stage in ("networkx", "behavior"):
        first, second = left["run_metadata"][stage], right["run_metadata"][stage]
        for key in ("model", "embedding_model", "questions_sha256", "repeats"):
            if first[key] != second[key]:
                raise ValueError(f"Paired setting differs: {stage} {key}")
        if (
            first["backend_hashes_sha256"] != second["backend_hashes_sha256"]
            and not allow_backend_difference
        ):
            raise ValueError(f"Paired backend differs: {stage}")
        if not first["backend_unchanged"] or not second["backend_unchanged"]:
            raise ValueError("Backend changed within a run")
    left_cases = {row["case_id"]: row for row in left["summary"]["cases"]}
    right_cases = {row["case_id"]: row for row in right["summary"]["cases"]}
    if left_cases.keys() != right_cases.keys():
        raise ValueError("Scheduled case IDs differ")
    raw_left, raw_right = _answer_rows(left["variant"]), _answer_rows(right["variant"])
    rows = []
    for case_id, before in left_cases.items():
        after = right_cases[case_id]
        a, b = raw_left.get(case_id), raw_right.get(case_id)
        initial_a = {
            item["id"]
            for item in (a or {}).get("evidence_ledger", {}).get("sources", [])
            if "retrieved" in item["stages"]
        }
        initial_b = {
            item["id"]
            for item in (b or {}).get("evidence_ledger", {}).get("sources", [])
            if "retrieved" in item["stages"]
        }
        if initial_a != initial_b:
            raise ValueError(f"Initial retrieved pool differs: {case_id}")
        usage_a, usage_b = (a or {}).get("usage", {}), (b or {}).get("usage", {})
        trace_a = next(
            (x["evidence_trace"] for x in left["scored_rows"] if x["case_id"] == case_id),
            {},
        )
        trace_b = next(
            (x["evidence_trace"] for x in right["scored_rows"] if x["case_id"] == case_id),
            {},
        )
        stage_hits = {}
        for stage in ("indexed", "retrieved", "selected", "read", "context"):
            stage_hits[stage] = {
                "baseline": sum(
                    bool(e.get("stages", {}).get(stage)) for e in trace_a.get("evidence", [])
                ),
                "candidate": sum(
                    bool(e.get("stages", {}).get(stage)) for e in trace_b.get("evidence", [])
                ),
            }
        selected_sources = {}
        for label, trace in (("baseline", trace_a), ("candidate", trace_b)):
            selected_sources[label] = {
                "retained": [
                    item["evidence_id"]
                    for item in trace.get("evidence", [])
                    if item.get("stages", {}).get("selected")
                ],
                "dropped": [
                    {
                        "evidence_id": item["evidence_id"],
                        "path": item["path"],
                        "start_line": item["start_line"],
                        "end_line": item["end_line"],
                        "last_exclusion_reason": item.get("last_exclusion_reason"),
                    }
                    for item in trace.get("evidence", [])
                    if not item.get("stages", {}).get("selected")
                ],
            }
        rows.append(
            {
                "case_id": case_id,
                "status": [before["status"], after["status"]],
                "required_evidence": len(trace_a.get("evidence", [])),
                "stage_hits": stage_hits,
                "selected_required_evidence": selected_sources,
                "covered_details": [before.get("covered_details"), after.get("covered_details")],
                "fully_adequate": [before.get("fully_adequate"), after.get("fully_adequate")],
                "unsupported_claims": [
                    before.get("unsupported_claims"),
                    after.get("unsupported_claims"),
                ],
                "abstained": [before.get("abstained"), after.get("abstained")],
                "elapsed_ms": [(a or {}).get("elapsed_ms"), (b or {}).get("elapsed_ms")],
                "prompt_tokens": [usage_a.get("prompt_tokens"), usage_b.get("prompt_tokens")],
                "completion_tokens": [
                    usage_a.get("completion_tokens"),
                    usage_b.get("completion_tokens"),
                ],
                "total_tokens": [usage_a.get("total_tokens"), usage_b.get("total_tokens")],
            }
        )
    return {
        "baseline": str(left_path),
        "candidate": str(right_path),
        "baseline_backend_hashes": left["run_metadata"],
        "candidate_backend_hashes": right["run_metadata"],
        "baseline_aggregate": left["summary"],
        "candidate_aggregate": right["summary"],
        "paired_cases": rows,
        "limitations": [
            "These published development questions are not an unseen validation set.",
            "One run per case cannot distinguish model sampling noise from a small effect.",
            "Source reviews are manual Codex judgments without an independent human grader.",
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--diagnostic-different-backend", action="store_true")
    args = parser.parse_args()
    args.output.write_text(
        json.dumps(
            compare(
                args.baseline,
                args.candidate,
                allow_backend_difference=args.diagnostic_different_backend,
            ),
            indent=2,
        )
        + "\n"
    )
