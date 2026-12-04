"""Reproduce synthetic checklist examples without models or benchmark labels."""

import argparse
import json
from pathlib import Path

from backend.rag.source_checklist import build_checklist, reconcile_checklist

OUTPUT = (
    Path(__file__).resolve().parents[1] / "evaluation/compositional-qa-cycle/phase-3/examples.json"
)


def examples():
    source = {
        "id": "synthetic-helper",
        "citation_number": 1,
        "snapshot": "synthetic-fixture-snapshot",
        "path": "example.py",
        "qualified": "example.helper",
        "start_line": 10,
        "source": "def helper(value):\n    return value\n",
    }
    rows = []
    for name, question, text, line in (
        ("omitted-return", "What does helper return?", "helper is defined.", 10),
        (
            "unresolved-alternatives",
            "What does helper return when absent versus present?",
            "helper returns value.",
            11,
        ),
        ("reported-return", "What does helper return?", "helper returns value.", 11),
    ):
        plan = build_checklist(question, [source])
        claims = [
            {
                "aspect_id": 1,
                "status": "supported",
                "text": text,
                "citations": [{"source_id": 1, "start_line": line, "end_line": line}],
            }
        ]
        declared = [
            {"item_id": i["id"], "status": "covered", "claim_indices": [0]} for i in plan["items"]
        ]
        result = reconcile_checklist(plan, claims, declared)
        returns = [r for r in result["items"] if r["dimension"] == "return"]
        expected = {
            "omitted-return": "explanation_missing",
            "unresolved-alternatives": "support_uncertain",
            "reported-return": "supported_model_reported",
        }[name]
        assert returns and all(r["status"] == expected for r in returns)
        assert all(not r["semantic_support_proven"] for r in result["items"])
        rows.append(
            {
                "name": name,
                "question": question,
                "source": source,
                "fixture_claims": claims,
                "fixture_model_coverage": declared,
                "checklist": result,
                "expected_return_status": expected,
            }
        )
    return {"synthetic_only": True, "model_calls": 0, "qa_answer_trials": 0, "examples": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    result = examples()
    if args.write:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_text(json.dumps(result, indent=2) + "\n")
    elif json.loads(OUTPUT.read_text()) != result:
        raise ValueError("Saved checklist examples do not reproduce")
    print("Three synthetic examples verified; model calls and QA answer trials = 0")


if __name__ == "__main__":
    main()
