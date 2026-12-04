"""Convert the published October 6 benchmark to immutable regression labels."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from backend.qa_cases import canonical_hash, validate_collection

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "evaluation/requirements-2026-10-06"
OUTPUT = ROOT / "evaluation/qa-quality-2026-10-16/historical-cases.json"
DATASETS = ("networkx-final", "behavior-final", "holdout")
FROZEN_HASHES = {
    "networkx-final": "70f5fd08603782494c54bb8cfc614bc8ee8a45d13258b62c38f3f1500d62cd50",
    "behavior-final": "81a258c49654d5fdba6241dff33656bab4745a673f0b2e6272521e1b5659a683",
    "holdout": "5e86109ad8dab67535dfbcd6a045beb3347da4eb6efcc662346e3f3480ae7618",
}


def convert() -> dict:
    cases = []
    snapshots = {}
    source_hashes = {}
    for dataset in DATASETS:
        question_path = BASE / dataset / "questions.json"
        digest = hashlib.sha256(question_path.read_bytes()).hexdigest()
        if digest != FROZEN_HASHES[dataset]:
            raise ValueError(f"Published questions changed: {dataset}")
        source_hashes[dataset] = digest
        questions = json.loads(question_path.read_text())
        reviews = json.loads((BASE / dataset / "source-review.json").read_text())
        by_case = {row["case_id"]: row for row in reviews["cases"]}
        snapshot_data = json.loads((BASE / dataset / "snapshots.json").read_text())
        snapshots.update(snapshot_data)
        for old in questions["cases"]:
            repo = old["repository"]
            source = snapshot_data[repo]
            review = by_case[old["id"]]
            if old["answerable"] and len(review["required_detail_coverage"]) != len(
                old["required_details"]
            ):
                raise ValueError(f"Reviewed detail count changed: {old['id']}")
            evidence = [
                {
                    "id": f"evidence-{i}",
                    "path": row["path"],
                    "start_line": row["anchor_line"],
                    "end_line": row["anchor_line"],
                    "anchor_text": row["anchor_text"],
                    "name": row["name"],
                }
                for i, row in enumerate(old["expected_sources"], 1)
            ]
            cases.append(
                {
                    "id": old["id"],
                    "repository": repo,
                    "repository_url": source["url"],
                    "split": "historical_holdout" if dataset == "holdout" else "development",
                    "historical": True,
                    "published_results_seen": True,
                    "commit": source["commit"],
                    "fingerprint": source["fingerprint"],
                    "question": old["question"],
                    "answerable": old["answerable"],
                    "evidence": evidence,
                    "details": [
                        {
                            "id": f"detail-{i}",
                            "text": detail,
                            # Historical anchors were labelled per case, not per detail.
                            # Keep this imprecision explicit rather than inventing links.
                            "evidence_ids": [row["id"] for row in evidence],
                            "link_precision": "case_level_historical",
                        }
                        for i, detail in enumerate(old["required_details"], 1)
                    ],
                    "reviews": [
                        {
                            "reviewer": reviews["reviewer"],
                            "method": "Codex source review of generated answer",
                            "independent": False,
                        }
                    ],
                    "historical_review": {
                        "correct": review["correct"],
                        "required_detail_coverage": review.get("required_detail_coverage"),
                        "unsupported_claims": review["unsupported_claims"],
                        "abstention_correct": review.get("abstention_correct"),
                        "unnecessary_abstention": review.get("unnecessary_abstention"),
                    },
                    "source_dataset": dataset,
                }
            )
    pinned = {
        name: {"commit": row["commit"], "fingerprint": row["fingerprint"]}
        for name, row in snapshots.items()
    }
    validate_collection(cases, pinned)
    answerable = [case for case in cases if case["answerable"]]
    if len(answerable) != 11 or sum(len(case["details"]) for case in answerable) != 71:
        raise ValueError("Historical benchmark detail totals changed")
    return {
        "schema_version": 1,
        "role": "published_historical_regression_only",
        "source_question_sha256": source_hashes,
        "case_count": len(cases),
        "answerable_count": len(answerable),
        "answerable_detail_count": 71,
        "cases_hash": canonical_hash(cases),
        "cases": cases,
    }


if __name__ == "__main__":
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(convert(), indent=2, ensure_ascii=False) + "\n")
    print(OUTPUT.relative_to(ROOT))
