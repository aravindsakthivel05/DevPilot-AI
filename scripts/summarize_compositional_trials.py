"""Reproduce paired Phase 5 quality/cost decisions without opening holdout answers."""

import argparse
import math
from statistics import median

from backend.qa_cases import canonical_hash
from backend.qa_composition_recall import score_source_stages
from scripts.compositional_trials import (
    BASE,
    OUTPUT,
    cases,
    configure,
    identity,
    read,
    row_path,
    save,
    single_writer,
    validate_lock,
    validate_saved_run,
)
from scripts.review_compositional_trials import stored, tasks_for

VARIANTS = ("baseline", "composition", "checklist", "review-repair")


def percentile(values, proportion):
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, math.ceil(len(ordered) * proportion) - 1)]


def score(case, run, review, mapping):
    answer = run.get("result", {})
    tasks = tasks_for(case, run) if run.get("status") == "completed" else []
    judgments = {
        r["id"]: r
        for b in (review or {}).get("batches", [])
        if b["status"] == "completed"
        for r in b["judgments"]
    }
    complete = bool(review and review.get("complete")) and set(judgments) == {
        t["id"] for t in tasks
    }
    final = [t for t in tasks if t["kind"] == "final_claim"]
    rejected = [t for t in tasks if t["kind"] == "rejected_claim"]
    truth = {
        t["id"]: judgments.get(t["id"], {}).get("verdict", "unavailable") for t in final + rejected
    }
    details = {}
    for d in case["details"]:
        j = judgments.get("d." + d["id"], {})
        details[d["id"]] = (
            bool(
                j.get("verdict") == "supported"
                and j.get("claim_ids")
                and all(truth.get(i) == "supported" for i in j["claim_ids"])
            )
            if case["answerable"]
            else False
        )
    unsupported = [t["id"] for t in final if truth[t["id"]] == "unsupported"]
    uncertain = [
        t["id"] for t in final + rejected if truth[t["id"]] in ("uncertain", "unavailable")
    ]
    false_rejected = [
        {
            "id": t["id"],
            "text": t["claim"]["text"],
            "recovered_in_final": t["recovered_in_final"],
            "typeerror_outcome": judgments[t["id"]]["typeerror_outcome"],
        }
        for t in rejected
        if truth[t["id"]] == "supported"
    ]
    abstained = bool(answer.get("abstained") or not answer.get("generated"))
    original = {
        m["original_detail_id"]: all(details.get(d, False) for d in m["atomic_detail_ids"])
        for m in mapping["mappings"]
        if m["atomic_case_id"] == case["id"]
    }
    evidence = None
    if case["answerable"] and run.get("stages", {}).get("retrieved") is not None:
        stages = {
            k: run["stages"].get(k, []) for k in ("retrieved", "selected", "gathered", "supplied")
        }
        evidence = score_source_stages(case, stages, stored(case))
    flags = answer.get("generation_diagnostics", {})
    initial = run.get("stages", {}).get("retrieved")
    return {
        "id": run["id"],
        "case_id": case["id"],
        "variant": run["variant"],
        "repeat": run["repeat"],
        "split": case["split"],
        "answerable": case["answerable"],
        "run_status": run.get("status"),
        "review_complete": complete,
        "details": details,
        "covered_details": sum(details.values()) if case["answerable"] else 0,
        "required_details": len(case["details"]) if case["answerable"] else 0,
        "fully_adequate": bool(
            case["answerable"]
            and complete
            and details
            and all(details.values())
            and not unsupported
            and not uncertain
            and not abstained
        ),
        "unsupported_claims": unsupported,
        "uncertain_claims": uncertain,
        "final_claims": len(final),
        "false_rejections": false_rejected,
        "false_abstention": bool(case["answerable"] and abstained),
        "correct_abstention": bool(
            not case["answerable"]
            and answer.get("abstained")
            and judgments.get("guard", {}).get("verdict") == "supported"
        ),
        "original_details": original,
        "evidence": evidence,
        "latency_ms": run.get("wall_seconds", 0) * 1000
        if run.get("wall_seconds") is not None
        else None,
        "stage_timings_ms": answer.get("stage_timings_ms", {}),
        "usage": answer.get("usage", {}),
        "attempts": flags.get("attempt_count", 0),
        "provider_calls": flags.get("provider_calls", 0),
        "review_ms": sum(m.get("review_ms", 0) for m in flags.get("attempts", [])),
        "omission_retry": bool(
            len(flags.get("attempts", [])) == 2
            and flags.get("attempts", [])[0].get("omission_review")
        ),
        "stopping_reason": flags.get("stopping_reason"),
        "initial_pool_sha256": canonical_hash(
            [
                {k: r.get(k) for k in ("id", "path", "start_line", "end_line", "source", "score")}
                for r in initial
            ]
        )
        if initial is not None
        else None,
    }


def aggregate(rows):
    answerable = [r for r in rows if r["answerable"]]
    latencies = [r["latency_ms"] for r in answerable if r["latency_ms"] is not None]
    evidence = [e for r in answerable for e in (r.get("evidence") or {}).get("evidence", [])]
    total_evidence = sum(
        len(c["evidence"]) for r in answerable for c in cases() if c["id"] == r["case_id"]
    )
    return {
        "scheduled": len(rows),
        "answerable": len(answerable),
        "guards": len(rows) - len(answerable),
        "failed_or_unavailable": sum(r["run_status"] != "completed" for r in rows),
        "missing_reviews": sum(not r["review_complete"] for r in rows),
        "covered_details": sum(r["covered_details"] for r in answerable),
        "required_details": sum(r["required_details"] for r in answerable),
        "fully_adequate": sum(r["fully_adequate"] for r in answerable),
        "unsupported_claims": sum(len(r["unsupported_claims"]) for r in rows),
        "uncertain_claims": sum(len(r["uncertain_claims"]) for r in rows),
        "false_rejections": sum(len(r["false_rejections"]) for r in rows),
        "false_abstentions": sum(r["false_abstention"] for r in answerable),
        "correct_abstentions": sum(r["correct_abstention"] for r in rows),
        "latency": {
            "count": len(latencies),
            "p50": median(latencies) if latencies else None,
            "p95": percentile(latencies, 0.95),
        },
        "evidence": {
            stage: {
                "executable_hits": sum(
                    e["coverage"][stage]["executable_witness_complete"] for e in evidence
                ),
                "exact_range_hits": sum(
                    e["coverage"][stage]["exact_range_complete"] for e in evidence
                ),
                "denominator": total_evidence,
            }
            for stage in ("indexed", "retrieved", "selected", "gathered", "supplied")
        },
        "provider_calls": sum(r["provider_calls"] for r in rows),
        "generation_attempts": sum(r["attempts"] for r in rows),
        "review_ms": sum(r["review_ms"] for r in rows),
        "two_attempt_review_runs": sum(r["omission_retry"] for r in rows),
        "usage": {
            k: sum(r["usage"].get(k, 0) for r in rows)
            for k in ("prompt_tokens", "completion_tokens", "total_tokens")
        },
    }


def candidate_gate(
    baseline, candidate, repeats, regressions, baseline_regressions, mapping, *, paired_integrity
):
    delta = {
        k: candidate[k] - baseline[k]
        for k in (
            "covered_details",
            "fully_adequate",
            "unsupported_claims",
            "false_rejections",
            "false_abstentions",
            "correct_abstentions",
        )
    }
    ratio = (
        candidate["latency"]["p50"] / baseline["latency"]["p50"]
        if baseline["latency"]["p50"] and candidate["latency"]["p50"] is not None
        else None
    )
    positive = sum(
        c["covered_details"] > b["covered_details"] and c["fully_adequate"] > b["fully_adequate"]
        for b, c in repeats
    )
    original_passes = []
    for repeat in (1, 2, 3):
        rr = [r for r in regressions if r["repeat"] == repeat and r["answerable"]]
        original_passes.append(
            len(rr) == 2
            and sum(sum(r["original_details"].values()) for r in rr) == 14
            and all(
                r["review_complete"]
                and not r["unsupported_claims"]
                and not r["uncertain_claims"]
                and not r["false_abstention"]
                for r in rr
            )
        )
    four = [m for m in mapping["mappings"] if m["previously_covered"]]
    retained = all(
        sum(
            bool(r["original_details"].get(m["original_detail_id"]))
            for r in regressions
            if r["case_id"] == m["atomic_case_id"]
        )
        >= 2
        for m in four
    )
    by_base = {(r["case_id"], r["repeat"]): r for r in baseline_regressions}
    no_four_loss = all(
        not by_base.get((r["case_id"], r["repeat"]), {})
        .get("original_details", {})
        .get(m["original_detail_id"])
        or r["original_details"].get(m["original_detail_id"])
        for r in regressions
        for m in four
        if r["case_id"] == m["atomic_case_id"]
    )
    checks = {
        "paired_initial_pools_match": paired_integrity,
        "scheduled_denominators": baseline["scheduled"] == candidate["scheduled"] == 45,
        "all_reviews_available": baseline["missing_reviews"] == candidate["missing_reviews"] == 0
        and baseline["failed_or_unavailable"] == candidate["failed_or_unavailable"] == 0,
        "claim_truth_resolved": baseline["uncertain_claims"] == candidate["uncertain_claims"] == 0,
        "atomic_detail_gain": delta["covered_details"] > 0,
        "adequacy_gain": delta["fully_adequate"] > 0,
        "positive_repeat_count": positive >= 2,
        "unsupported_no_worse": delta["unsupported_claims"] <= 0,
        "false_rejections_no_worse": delta["false_rejections"] <= 0,
        "false_abstention_no_worse": delta["false_abstentions"] <= 0,
        "correct_abstention_retained": delta["correct_abstentions"] >= 0,
        "latency": ratio is not None
        and ratio <= 1.2
        and candidate["latency"]["count"] == baseline["latency"]["count"] == 36,
        "regression_all14_in_two_repeats": sum(original_passes) >= 2,
        "original_four_preserved": retained and no_four_loss,
        "regression_no_unsupported": all(not r["unsupported_claims"] for r in regressions),
        "regression_reviews_resolved": len(regressions) == 9
        and all(r["review_complete"] and not r["uncertain_claims"] for r in regressions),
        "typeerror_no_false_rejection": not any(
            f["typeerror_outcome"]
            for r in regressions
            if r["case_id"] == mapping["false_rejection_case"]
            for f in r["false_rejections"]
        ),
    }
    return {
        "eligible": all(checks.values()),
        "checks": checks,
        "paired_development_delta": delta,
        "positive_repeats": positive,
        "latency_ratio": ratio,
        "original_all14_pass_repeats": sum(original_passes),
        "decision": "eligible"
        if all(checks.values())
        else "inconclusive"
        if not checks["all_reviews_available"]
        or not checks["claim_truth_resolved"]
        or not checks["regression_reviews_resolved"]
        else "rejected",
    }


def summarize():
    configure(reject_ambient=True)
    lock = read(OUTPUT / "trial-lock.json")
    validate_lock(lock, identity())
    mapping = read(BASE / "regression-map.json")
    by_case = {c["id"]: c for c in cases()}
    rows = []
    for spec in lock["schedule"]:
        path = row_path(spec)
        run = read(path) if path.exists() else {**spec, "status": "missing", "wall_seconds": None}
        if run.get("identity_sha256") not in (None, lock["identity_sha256"]):
            raise ValueError("Run belongs to another lock")
        if path.exists():
            validate_saved_run(run, spec, lock)
        rp = OUTPUT / "reviews" / path.name
        review = read(rp) if rp.exists() else None
        if review and (
            review["identity"]["trial_identity"] != lock["identity_sha256"]
            or review["identity"]["run_sha256"] != canonical_hash(run)
        ):
            raise ValueError("Review belongs to another answer")
        rows.append(score(by_case[spec["case_id"]], run, review, mapping))
    summaries = {
        split: {
            variant: aggregate([r for r in rows if r["split"] == split and r["variant"] == variant])
            for variant in VARIANTS
        }
        for split in ("development", "regression")
    }
    pairs = []
    pool_mismatches = []
    lookup = {(r["case_id"], r["repeat"], r["variant"]): r for r in rows}
    for variant in VARIANTS[1:]:
        for case in cases():
            for repeat in (1, 2, 3):
                b, c = (lookup[(case["id"], repeat, v)] for v in ("baseline", variant))
                pool_match = (
                    not case["answerable"]
                    or b["initial_pool_sha256"] is not None
                    and b["initial_pool_sha256"] == c["initial_pool_sha256"]
                )
                if not pool_match:
                    pool_mismatches.append(c["id"])
                pairs.append(
                    {
                        "case_id": case["id"],
                        "repeat": repeat,
                        "variant": variant,
                        "split": case["split"],
                        "initial_pool_match": pool_match,
                        "detail_delta": c["covered_details"] - b["covered_details"],
                        "adequacy_delta": int(c["fully_adequate"]) - int(b["fully_adequate"]),
                        "unsupported_delta": len(c["unsupported_claims"])
                        - len(b["unsupported_claims"]),
                        "false_rejection_delta": len(c["false_rejections"])
                        - len(b["false_rejections"]),
                        "latency_delta_ms": c["latency_ms"] - b["latency_ms"]
                        if c["latency_ms"] is not None and b["latency_ms"] is not None
                        else None,
                    }
                )
    decisions = {}
    for variant in VARIANTS[1:]:
        repeats = [
            tuple(
                aggregate(
                    [
                        r
                        for r in rows
                        if r["split"] == "development" and r["repeat"] == i and r["variant"] == v
                    ]
                )
                for v in ("baseline", variant)
            )
            for i in (1, 2, 3)
        ]
        decisions[variant] = candidate_gate(
            summaries["development"]["baseline"],
            summaries["development"][variant],
            repeats,
            [r for r in rows if r["split"] == "regression" and r["variant"] == variant],
            [r for r in rows if r["split"] == "regression" and r["variant"] == "baseline"],
            mapping,
            paired_integrity=all(p["initial_pool_match"] for p in pairs if p["variant"] == variant),
        )
    eligible = [v for v, d in decisions.items() if d["eligible"]]
    chosen = (
        max(
            eligible,
            key=lambda v: (
                summaries["development"][v]["fully_adequate"],
                summaries["development"][v]["covered_details"],
                -summaries["development"][v]["latency"]["p50"],
            ),
        )
        if eligible
        else None
    )
    decision = {
        "trial_identity_sha256": lock["identity_sha256"],
        "candidate": chosen,
        "variants": decisions,
        "eligible_candidates": eligible,
        "holdout": "unopened; Phase 6 eligibility check required"
        if chosen
        else "unopened; no candidate eligible",
        "promotion": "not assessed; baseline retained",
        "selection_rule": "eligible gate then adequacy, atomic coverage, lower median latency",
    }
    result = {
        "identity_sha256": lock["identity_sha256"],
        "scheduled": 216,
        "present_outcomes": sum(row_path(s).exists() for s in lock["schedule"]),
        "summaries": summaries,
        "case_scores": rows,
        "paired_deltas": pairs,
        "initial_pool_mismatches": pool_mismatches,
        "decision": decision,
        "review_limitations": "Separate pinned model review, not human ground truth. Uncertain/unavailable claim review blocks eligibility.",
    }
    save(OUTPUT / "summary.json", result)
    save(OUTPUT / "decision.json", decision)
    if chosen:
        save(
            OUTPUT / "candidate-lock.json",
            {
                "candidate": chosen,
                "trial_identity": lock["identity"],
                "trial_identity_sha256": lock["identity_sha256"],
                "settings": read(BASE / "settings.json")["variants"][chosen],
                "decision_sha256": canonical_hash(decision),
                "summary_sha256": canonical_hash(result),
            },
        )
    return result


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    with single_writer():
        result = summarize()
        print(
            "Outcomes",
            result["present_outcomes"],
            "/216; candidate:",
            result["decision"]["candidate"],
        )


if __name__ == "__main__":
    main()
