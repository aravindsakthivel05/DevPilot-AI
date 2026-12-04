"""The predeclared gate cannot accept a source-recall-only or slower candidate."""

from copy import deepcopy

from scripts.decide_qa_candidate import decide
from scripts.summarize_qa_holdout import promotion_decision


def summary(adequate=1, details=3, unsupported=0, latency=100):
    return {
        "manifest": "frozen-manifest",
        "summary": {
            "scheduled": 3,
            "completed": 3,
            "failed_or_missing": [],
            "unavailable": [],
            "fully_adequate": {"count": adequate, "denominator": 2},
            "covered_details": {"count": details, "denominator": 4},
            "unsupported_claims": {"count": unsupported},
            "abstention": {"false": 0, "correct": 1},
            "latency": {"answerable_end_to_end_ms": {"p50": latency}},
        },
    }


def test_gate_requires_all_quality_and_cost_checks():
    baseline = summary()
    candidate = summary(adequate=2, details=4, latency=119)
    gate = {"median_latency_ratio_max": 1.2}
    assert decide(baseline, candidate, gate)["accepted"]
    for mutation in (
        {"fully_adequate": {"count": 1, "denominator": 2}},
        {"covered_details": {"count": 3, "denominator": 4}},
        {"unsupported_claims": {"count": 1}},
        {"latency": {"answerable_end_to_end_ms": {"p50": 121}}},
    ):
        rejected = deepcopy(candidate)
        rejected["summary"].update(mutation)
        assert not decide(baseline, rejected, gate)["accepted"]
    rejected = deepcopy(candidate)
    rejected["summary"]["completed"] = 2
    assert not decide(baseline, rejected, gate)["accepted"]
    with_hashes = deepcopy(candidate)
    with_hashes["run_metadata"] = {
        stage: {"backend_hashes_sha256": "candidate"}
        for stage in ("networkx", "behavior")
    }
    baseline_hashes = deepcopy(baseline)
    baseline_hashes["run_metadata"] = {
        stage: {"backend_hashes_sha256": "baseline"}
        for stage in ("networkx", "behavior")
    }
    assert not decide(baseline_hashes, with_hashes, gate)["accepted"]


def test_holdout_gain_cannot_override_failed_development_gate():
    baseline = summary()
    candidate = summary(adequate=2, details=4, latency=110)
    for report in (baseline, candidate):
        report["run_metadata"] = {"holdout": {"backend_hashes_sha256": "locked-backend"}}
    gate = {"median_latency_ratio_max": 1.2}
    decision = promotion_decision(baseline, candidate, {"accepted": False}, gate)
    assert decision["holdout_gate"]["accepted"]
    assert not decision["promote"]
    assert decision["default"] == "baseline"
    candidate["run_metadata"] = {"different-stage": {"backend_hashes_sha256": "locked-backend"}}
    assert not decide(baseline, candidate, gate)["accepted"]
