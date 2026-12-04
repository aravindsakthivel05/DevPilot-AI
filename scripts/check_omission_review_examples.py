"""Reproduce synthetic source-only Phase 4 examples; no model/benchmark access."""

import argparse
import json
from pathlib import Path

from backend.rag.claim_repair import preserves
from backend.rag.omission_review import exception_paths, reconcile_review
from backend.rag.source_checklist import build_checklist

DESTINATION = Path("evaluation/compositional-qa-cycle/phase-4/examples.json")


def examples():
    source = {
        "id": "synthetic-helper",
        "snapshot": "synthetic-snapshot",
        "citation_number": 1,
        "path": "example.py",
        "qualified": "example.helper",
        "kind": "function",
        "source": "def helper(value):\n    return value\n",
        "start_line": 1,
        "executable_complete": True,
    }
    old = {
        "text": "helper is defined.",
        "aspect_id": 1,
        "status": "supported",
        "citations": [{"source_id": 1, "start_line": 1, "end_line": 1}],
    }
    added = {
        **old,
        "text": "helper returns value.",
        "citations": [{"source_id": 1, "start_line": 2, "end_line": 2}],
    }
    plan = build_checklist("What does helper return?", [source])
    missing = [
        {
            "item_id": r["id"],
            "status": "missing",
            "claim_indices": [],
            "basis": [{"source_id": 1, "start_line": 2, "end_line": 2}],
        }
        for r in plan["items"]
    ]
    covered = [{**r, "status": "covered", "claim_indices": [1]} for r in missing]
    before = reconcile_review(plan, missing, [old])
    after = reconcile_review(plan, covered, [old, added])
    unresolved_plan = build_checklist("What does absent_helper return?", [source])
    unresolved = reconcile_review(unresolved_plan, [], [old])
    translated = {
        **source,
        "qualified": "example.unpack",
        "source": 'def unpack(*args):\n    try:\n        (value,) = args\n    except ValueError:\n        raise TypeError("one value required") from None\n    return value\n',
    }
    return {
        "synthetic_only": True,
        "provider_calls": 0,
        "semantic_support_proven": False,
        "omitted_return": {
            "before": before,
            "after": after,
            "retains_accepted_claim": preserves([old], [old, added]),
            "dropping_accepted_claim_is_eligible": preserves([old], [added]),
        },
        "missing_source": unresolved,
        "exception_translation": exception_paths([translated]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    result = examples()
    if args.write:
        DESTINATION.parent.mkdir(parents=True, exist_ok=True)
        DESTINATION.write_text(json.dumps(result, indent=2) + "\n")
    else:
        assert json.loads(DESTINATION.read_text()) == result, "Saved Phase 4 examples changed"
    assert result["omitted_return"]["before"]["items"][0]["repair_eligible"]
    assert result["omitted_return"]["after"]["items"][0]["status"] == "supported_model_reported"
    assert not result["omitted_return"]["dropping_accepted_claim_is_eligible"]
    assert not any(r["repair_eligible"] for r in result["missing_source"]["items"])
    print("Three synthetic examples verified; zero provider calls or QA answer trials.")


if __name__ == "__main__":
    main()
