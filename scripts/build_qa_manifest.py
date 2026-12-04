"""Create the reviewed QA comparison lock before candidate trials."""

import json
from pathlib import Path

from backend.qa_manifest import validate_run_manifest

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "evaluation/qa-quality-2026-10-16"
HISTORICAL_SETTINGS = ROOT / "evaluation/requirements-2026-10-06/final-run-settings.json"


def build() -> dict:
    frozen = json.loads((BASE / "case-freeze.json").read_text())
    old = json.loads(HISTORICAL_SETTINGS.read_text())
    result = {
        "schema_version": 1,
        "case_files": {
            "development": frozen["development"]["sha256"],
            "holdout": frozen["holdout"]["sha256"],
        },
        "review_files": {
            "holdout_independent": frozen["independent_review_sha256"],
            "holdout_adjudication": frozen["adjudication_sha256"],
        },
        "repositories": frozen["repositories"],
        "models": {
            "generator": {
                "name": "qwen2.5-coder:14b",
                "digest": old["models"]["qwen2.5-coder:14b"],
            },
            "reviewer": {
                "name": "qwen2.5-coder:14b",
                "digest": old["models"]["qwen2.5-coder:14b"],
            },
            "embedding": {
                "name": "nomic-embed-text:latest",
                "digest": old["models"]["nomic-embed-text:latest"],
            },
        },
        "settings": {
            "retrieval_mode": "hybrid",
            "retrieval_limit": 8,
            "graph_hops": 2,
            "temperature": 0,
            "max_generation_attempts": 2,
            "source_selection": True,
            "claim_review": True,
            "langgraph": False,
            "repeats": 1,
            "provider_timeout_seconds": 180,
        },
        "gate": {
            split: {
                "fully_adequate_delta": "positive",
                "detail_coverage_delta": "positive",
                "unsupported_claim_count_delta": "nonpositive",
                "false_abstention_count_delta": "nonpositive",
                "correct_abstention_count_delta": "nonnegative",
                "median_latency_ratio_max": 1.2,
            }
            for split in ("development", "holdout")
        },
    }
    validate_run_manifest(result, result)
    return result


if __name__ == "__main__":
    (BASE / "comparison-manifest.json").write_text(json.dumps(build(), indent=2) + "\n")
