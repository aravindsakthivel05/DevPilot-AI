"""Freeze source-reviewed labels and a predeclared schedule without running QA."""

import argparse
import json
from datetime import datetime, timezone

import httpx

from backend.qa_atomic import validate_cycle_manifest
from backend.qa_cases import canonical_hash
from scripts.build_compositional_cases import BASE, sha
from scripts.test_new_repositories import save

SPLITS = ("development", "holdout", "regression")
FLAGS = {
    "composition": "DEVPILOT_QA_COMPOSITION_READS",
    "checklist": "DEVPILOT_QA_SOURCE_CHECKLIST",
    "review-repair": "DEVPILOT_QA_OMISSION_REVIEW",
}
MODEL_NAMES = {
    "generator": "qwen2.5-coder:14b",
    "answer_reviewer": "qwen2.5-coder:14b",
    "embedding": "nomic-embed-text:latest",
    "source_label_reviewer": "gemma3:12b",
}
INPUTS = (
    "case-definitions.json",
    "development-cases.json",
    "holdout-cases.json",
    "regression-cases.json",
    "snapshots.json",
    "coverage-matrix.json",
    "history-inventory.json",
    "historical-input-lock.json",
    "regression-map.json",
    "independent-source-review.json",
    "source-adjudication.json",
    "settings.json",
    "run-schedule.json",
    "../../backend/qa_atomic.py",
    "../../backend/qa_cases.py",
    "../../backend/qa_metrics.py",
    "../../scripts/author_compositional_cases.py",
    "../../scripts/build_compositional_cases.py",
    "../../scripts/review_compositional_labels.py",
    "../../scripts/register_compositional_regressions.py",
    "../../scripts/validate_compositional_benchmark.py",
    "../../scripts/freeze_compositional_benchmark.py",
)


def load_cases(base=BASE):
    return sum([json.loads((base / f"{s}-cases.json").read_text())["cases"] for s in SPLITS], [])


def validate_source_review(cases, review, adjudication):
    """Reject incomplete, stale, or unresolved reviews before sealing labels."""
    cases_hash = canonical_hash(cases)
    if not review.get("complete") or review.get("cases_hash") != cases_hash:
        raise ValueError("Incomplete or stale source review")
    if adjudication.get("cases_hash") != cases_hash:
        raise ValueError("Stale source adjudication")
    rows = review["reviews"]
    if len(rows) != len(cases) or {r["case_id"] for r in rows} != {c["id"] for c in cases}:
        raise ValueError("Source review case set changed")
    resolutions = adjudication["disagreements"]
    by_key = {(r["case_id"], r["detail_id"]): r for r in resolutions}
    if len(by_key) != len(resolutions):
        raise ValueError("Duplicate adjudication")
    required = set()
    for case in cases:
        row = next(r for r in rows if r["case_id"] == case["id"])
        decisions = row["decisions"]
        if row["case_hash"] != canonical_hash(case):
            raise ValueError("Stale reviewed case")
        if len(decisions) != len(case["details"]) or {d["detail_id"] for d in decisions} != {
            d["id"] for d in case["details"]
        }:
            raise ValueError("Incomplete detail review")
        for decision in decisions:
            if type(decision.get("supported")) is not bool:
                raise ValueError("Invalid review verdict")
            if decision["supported"]:
                continue
            key = (case["id"], decision["detail_id"])
            required.add(key)
            resolution = by_key.get(key, {})
            detail = next(d for d in case["details"] if d["id"] == decision["detail_id"])
            if (
                resolution.get("resolution") != "supported_by_pinned_source"
                or not resolution.get("reason")
                or not resolution.get("witnesses")
            ):
                raise ValueError("Unresolved source disagreement")
            evidence = {e["id"]: e for e in case["evidence"]}
            for witness in resolution["witnesses"]:
                if witness["evidence_id"] not in detail["evidence_ids"]:
                    raise ValueError("Adjudication cites unlinked evidence")
                pinned = evidence[witness["evidence_id"]]
                if (
                    witness["path"] != pinned["path"]
                    or not witness["lines"]
                    or not set(witness["lines"]) <= set(pinned["witness_lines"])
                ):
                    raise ValueError("Adjudication cites invalid source coordinates")
    if required != set(by_key) or adjudication.get("unresolved"):
        raise ValueError("Adjudication set differs from source disagreements")


def planned_settings(models):
    env = {
        "DEVPILOT_LLM_BASE_URL": "http://127.0.0.1:11434/v1",
        "DEVPILOT_LLM_MODEL": MODEL_NAMES["generator"],
        "DEVPILOT_EMBEDDING_BASE_URL": "http://127.0.0.1:11434/v1",
        "DEVPILOT_EMBEDDING_MODEL": MODEL_NAMES["embedding"],
        "DEVPILOT_EMBEDDING_REVISION": models["embedding"]["digest"],
        "DEVPILOT_DATA": ".devpilot/compositional-qa-data",
        "DEVPILOT_OLLAMA_NUM_CTX": "8192",
        "DEVPILOT_OLLAMA_NATIVE_API": "auto",
        "DEVPILOT_OLLAMA_KEEP_ALIVE": "10m",
        "DEVPILOT_OLLAMA_THINK": "0",
        "DEVPILOT_PROVIDER_TIMEOUT_SECONDS": "180",
        "DEVPILOT_SOURCE_TOKEN_BUDGET": "4096",
        "DEVPILOT_RETRIEVAL_CACHE": "1",
        "DEVPILOT_NEURAL_RERANKER": "",
        "DEVPILOT_LANGGRAPH_ENABLED": "0",
        "DEVPILOT_LEGACY_EXECUTION": "0",
        "DEVPILOT_QA_CROSSFILE_READS": "0",
        "DEVPILOT_QA_DETAIL_PLAN": "0",
        "DEVPILOT_QA_PREDICATE_REVIEW": "0",
        "DEVPILOT_REPAIR_REJECTED_CLAIMS": "1",
        "DEVPILOT_MODEL_SOURCE_SELECTION": "1",
        "DEVPILOT_RERANK": "1",
        "DEVPILOT_LEXICAL_WEIGHT": "2",
        "DEVPILOT_SEMANTIC_WEIGHT": "0.5",
        "DEVPILOT_GRAPH_WEIGHT": "0.5",
        "DEVPILOT_STRUCTURAL_WEIGHT": "0.002",
        "DEVPILOT_EXACT_BOOST": "50",
    }
    env.update({flag: "0" for flag in FLAGS.values()})
    gates = {
        "development": {
            "atomic_detail_gain": ">0",
            "fully_adequate_gain": ">0",
            "unsupported_claim_delta_max": 0,
            "false_abstention_delta_max": 0,
            "false_rejection_delta_max": 0,
            "correct_abstention_delta_min": 0,
            "answerable_p50_latency_ratio_max": 1.2,
            "positive_detail_and_adequacy_repeats_min": 2,
            "scheduled_repeats": 3,
            "inconsistent_small_gains": "inconclusive",
            "failed_unavailable_runs": "retain_in_scheduled_denominator",
        },
        "seen_regression": {
            "all_original_details": 14,
            "both_answers_fully_adequate_repeats_min": 2,
            "scheduled_repeats": 3,
            "unsupported_claims_max": 0,
            "original_four_details_preserved": True,
            "correct_typeerror_false_rejections_max": 0,
            "included_in_new_development_quality_numerator": False,
        },
        "holdout": {
            "eligible_locked_candidate_required": True,
            "atomic_detail_gain": ">0",
            "fully_adequate_gain": ">0",
            "unsupported_claim_delta_max": 0,
            "false_abstention_delta_max": 0,
            "false_rejection_delta_max": 0,
            "correct_abstention_delta_min": 0,
            "answerable_p50_latency_ratio_max": 1.2,
            "repeats": 1,
            "no_eligible_candidate": "do_not_generate_answers",
        },
        "promotion": "both_development_and_fresh_holdout_pass",
    }
    return {
        "schema_version": 2,
        "models": models,
        "environment": env,
        "request": {
            "mode": "hybrid",
            "limit": 8,
            "hops": 2,
            "temperature": 0,
            "use_model": True,
            "claim_review": "existing_pipeline_support_audit",
            "repair_rejected_claims": True,
        },
        "limits": {
            "composition_sources": 12,
            "composition_hops": 2,
            "composition_estimated_tokens": 6000,
            "composition_searches": 2,
            "composition_cooperative_ms": 1000,
            "source_tokens": 4096,
            "model_context_tokens": 8192,
            "checklist_items": 24,
            "sources_per_checklist_item": 2,
            "question_seconds": 600,
            "request_seconds": 180,
            "generations": 2,
            "provider_calls_including_selection_and_review": 5,
            "omission_retries": 1,
        },
        "variants": {"baseline": {}, **{name: {flag: "1"} for name, flag in FLAGS.items()}},
        "gates": gates,
        "backend_lock": "Phase 5 must pin one final backend/runner hash for all paired variants before any QA trial; Phase 1 does not freeze unimplemented code",
        "runtime_capture": "Reject ambient overrides; record all effective settings, model digests, hardware, cache state, provider availability, and final code/input hashes for every run",
    }


def planned_schedule(cases):
    dev = [c for c in cases if c["split"] != "holdout"]
    variants = ["baseline", *FLAGS]
    runs = []
    for repeat in range(1, 4):
        for index, case in enumerate(dev):
            offset = (index + repeat - 1) % len(variants)
            order = variants[offset:] + variants[:offset]
            if repeat == 2:
                order = list(reversed(order))
            for variant in order:
                runs.append(
                    {
                        "id": f"r{repeat}/{case['id']}/{variant}",
                        "repeat": repeat,
                        "case_id": case["id"],
                        "variant": variant,
                        "answerable": case["answerable"],
                        "split": case["split"],
                    }
                )
    holdout = []
    for index, case in enumerate(c for c in cases if c["split"] == "holdout"):
        for variant in (
            ["baseline", "locked-candidate"] if index % 2 == 0 else ["locked-candidate", "baseline"]
        ):
            holdout.append(
                {
                    "id": f"h1/{case['id']}/{variant}",
                    "repeat": 1,
                    "case_id": case["id"],
                    "variant": variant,
                    "answerable": case["answerable"],
                    "split": "holdout",
                }
            )
    return {
        "schema_version": 2,
        "development_and_seen_regression": runs,
        "fresh_holdout_gated": holdout,
        "holdout_condition": "Phase 5 eligible candidate lock; otherwise never schedule",
        "optional_interaction": {
            "scheduled": False,
            "condition": "Only after single-intervention results show a documented mechanism; predeclare exact settings/order before any additional answers",
            "additional_case_runs_if_scheduled": len(dev) * 3,
            "additional_answerable_runs_if_scheduled": sum(c["answerable"] for c in dev) * 3,
        },
        "resumption": "Run each scheduled ID once, persist failures/unavailable outcomes, resume missing IDs only; no best-of reruns",
    }


def current_manifest(base=BASE):
    settings = json.loads((base / "settings.json").read_text())
    roles = {c["repository"]: c["split"] for c in load_cases(base)}
    return {
        "schema_version": 2,
        "files": {name: sha(base / name) for name in INPUTS},
        "repository_roles": roles,
        "models": settings["models"],
        "settings": settings,
        "gates": settings["gates"],
        "schedule_sha256": sha(base / "run-schedule.json"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--prepare-settings",
        action="store_true",
        help="Read installed model digests and save settings/schedule only",
    )
    args = parser.parse_args()
    frozen = BASE / "freeze.json"
    if frozen.exists():
        validate_cycle_manifest(json.loads(frozen.read_text()), current_manifest())
        print("Existing freeze verified; no files rewritten")
        return
    cases = load_cases()
    if args.prepare_settings:
        tags = httpx.get("http://127.0.0.1:11434/api/tags", timeout=10).json()["models"]
        models = {
            role: {
                "name": name,
                "digest": next(row["digest"] for row in tags if row["name"] == name),
            }
            for role, name in MODEL_NAMES.items()
        }
        save(BASE / "settings.json", planned_settings(models))
        save(BASE / "run-schedule.json", planned_schedule(cases))
        print("Prepared model digests, settings and schedule; no QA answers generated")
        return
    from scripts.validate_compositional_benchmark import validate

    save(BASE / "coverage-matrix.json", validate())
    review = json.loads((BASE / "independent-source-review.json").read_text())
    adjudication = json.loads((BASE / "source-adjudication.json").read_text())
    validate_source_review(cases, review, adjudication)
    settings = json.loads((BASE / "settings.json").read_text())
    if review["model_digest"] != settings["models"]["source_label_reviewer"]["digest"]:
        raise ValueError("Reviewed labels use a different model digest")
    if (
        review["reviewer"] != settings["models"]["source_label_reviewer"]["name"]
        or review["reviewer"] == settings["models"]["generator"]["name"]
    ):
        raise ValueError("Source-label reviewer must be the declared separate model")
    if any(BASE.rglob("results.json")):
        raise ValueError("QA results found before benchmark freeze")
    lock = current_manifest() | {
        "frozen_at": datetime.now(timezone.utc).isoformat(),
        "state": "frozen_before_qa_trials",
        "qa_answer_trials_run": 0,
    }
    save(frozen, lock)
    print("Frozen benchmark; baseline/candidate QA trials = 0")


if __name__ == "__main__":
    main()
