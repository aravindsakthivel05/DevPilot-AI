"""Checklist diagnostics never turn source presence into answer correctness."""

import json
from copy import deepcopy

from backend.rag.source_checklist import build_checklist, inspection_items, reconcile_checklist


def source(code="def helper(value):\n    return value\n", **extra):
    return {
        "id": "helper-source",
        "citation_number": 1,
        "snapshot": "f" * 64,
        "path": "pkg.py",
        "qualified": "pkg.helper",
        "start_line": 10,
        "source": code,
        **extra,
    }


def claim(text, first=11, last=11, **extra):
    return {
        "text": text,
        "aspect_id": 1,
        "status": "supported",
        "citations": [{"source_id": 1, "start_line": first, "end_line": last}],
        **extra,
    }


def declared(plan, **extra):
    return [
        {"item_id": item["id"], "status": "covered", "claim_indices": [0], **extra}
        for item in plan["items"]
    ]


def test_stable_question_items_separate_dimensions_and_alternatives_and_bound_output():
    question = "Which conditions raise RuntimeError versus ValueError, which arguments and keyword names are forwarded, and what value is returned unchanged?"
    rows = inspection_items(question)
    assert {r["dimension"] for r in rows} >= {
        "condition",
        "raised_exception",
        "arguments",
        "keywords",
        "alias",
        "return",
        "no_op",
    }
    assert {r["alternative"] for r in rows} >= {"RuntimeError", "ValueError"}
    assert len({r["id"] for r in rows}) == len(rows)
    assert rows == inspection_items(question)
    many = "Which conditions arguments returns unchanged aliases kwargs exceptions chaining order apply to A versus B, C versus D, E versus F?"
    assert len(inspection_items(many)) > 24
    plan = build_checklist(many, [source()] * 10)
    assert len(plan["items"]) <= 24
    assert plan["source_input_truncated"]
    assert plan["omitted_item_count"] > 0
    assert all(len(r["source_candidates"]) <= 2 for r in plan["items"])


def test_return_witness_has_snapshot_path_and_original_lines_and_missing_source_is_explicit():
    plan = build_checklist("What does helper return?", [source()])
    row = next(r for r in plan["items"] if r["dimension"] == "return")
    witness = row["source_candidates"][0]
    assert witness["snapshot"] == "f" * 64
    assert witness["path"] == "pkg.py" and witness["witness_lines"] == [11]
    assert witness["witness_sha256"]
    absent = build_checklist("What does missing_helper return?", [source()])
    assert all(r["status"] == "evidence_missing" for r in absent["items"])
    gap = source("def helper(value):\n    return value", source_line_numbers=[10, 12])
    assert build_checklist("What does helper return?", [gap])["items"][0]["source_candidates"][0][
        "witness_lines"
    ] == [12]


def test_helper_mention_is_not_a_return_explanation_and_unsupported_claim_cannot_cover():
    plan = build_checklist("What does helper return?", [source()])
    original = claim("The implementation uses helper.")
    result = reconcile_checklist(plan, [original], declared(plan))
    assert result["items"][0]["status"] == "explanation_missing"
    assert original["status"] == "supported"
    result = reconcile_checklist(plan, [claim("helper returns value.")], declared(plan))
    assert result["items"][0]["status"] == "supported_model_reported"
    assert not result["semantic_support_proven"]
    result = reconcile_checklist(
        plan, [claim("helper returns value.", status="insufficient_evidence")], declared(plan)
    )
    assert result["items"][0]["status"] == "support_uncertain"


def test_source_literals_missing_citations_and_unresolved_alternatives_stay_uncertain():
    plan = build_checklist("What does helper return?", [source("def helper():\n    return None\n")])
    result = reconcile_checklist(plan, [claim("helper returns 5.")], declared(plan))
    assert result["items"][0]["status"] == "support_uncertain"
    result = reconcile_checklist(
        plan, [claim("helper returns None.", first=10, last=10)], declared(plan)
    )
    assert result["items"][0]["status"] == "support_uncertain"
    plan = build_checklist("What does helper return for absent versus present?", [source()])
    assert all(
        r["status"] != "supported_model_reported"
        for r in reconcile_checklist(
            plan, [claim("helper returns value for absent versus present.")], declared(plan)
        )["items"]
    )


def test_two_return_paths_cannot_be_covered_by_one_explanation_and_indices_survive_audit():
    plan = build_checklist(
        "What does helper return?",
        [
            source(
                "def helper(value):\n    if value is None:\n        return None\n    return value\n"
            )
        ],
    )
    result = reconcile_checklist(
        plan, [claim("helper returns value.", first=13, last=13)], declared(plan)
    )
    assert result["items"][0]["status"] == "explanation_missing"
    plan = build_checklist("What does helper return?", [source()])
    draft = [claim("Wrong earlier claim."), claim("helper returns value.")]
    final = [deepcopy(draft[1])]
    result = reconcile_checklist(plan, final, declared(plan, claim_indices=[1]), draft_claims=draft)
    assert result["items"][0]["claim_indices"] == [0]
    assert result["items"][0]["draft_claim_indices"] == [1]


def test_invalid_coverage_never_removes_claims_or_fabricates_completion():
    plan = build_checklist("What does helper return?", [source()])
    claims = [claim("helper returns value.")]
    before = deepcopy(claims)
    result = reconcile_checklist(plan, claims, declared(plan, claim_indices=[True]))
    assert result["coverage_errors"]
    assert result["items"][0]["status"] == "support_uncertain"
    assert claims == before


def test_nested_helper_return_and_negative_literal_do_not_cover_wrong_owner_or_value():
    plan = build_checklist(
        "What does helper return?",
        [source("def helper():\n    def nested():\n        return 9\n    return -1\n")],
    )
    row = plan["items"][0]
    assert len(row["source_candidates"]) == 1
    assert row["source_candidates"][0]["expression"] == "-1"
    result = reconcile_checklist(
        plan, [claim("helper returns 1.", first=13, last=13)], declared(plan)
    )
    assert result["items"][0]["status"] == "support_uncertain"
    result = reconcile_checklist(
        plan, [claim("helper returns -1.", first=13, last=13)], declared(plan)
    )
    assert result["items"][0]["status"] == "supported_model_reported"


def test_arguments_need_actual_operands_and_exception_paths_remain_distinct():
    plan = build_checklist(
        "Which arguments does helper pass?",
        [source("def helper(value):\n    return callback(value)\n")],
    )
    result = reconcile_checklist(plan, [claim("helper calls callback.")], declared(plan))
    assert result["items"][0]["status"] != "supported_model_reported"
    exceptions = build_checklist(
        "Which error does helper catch and which exception does it raise?",
        [
            source(
                "def helper():\n    try:\n        work()\n    except ValueError:\n        raise TypeError from None\n"
            )
        ],
    )
    caught = next(r for r in exceptions["items"] if r["dimension"] == "caught_exception")
    raised = next(r for r in exceptions["items"] if r["dimension"] == "raised_exception")
    assert caught["id"] != raised["id"]
    assert caught["source_candidates"][0]["witness_lines"] == [13]
    assert raised["source_candidates"][0]["witness_lines"] == [13, 14]


def test_missing_guard_context_and_non_json_literals_cannot_certify_coverage():
    evidence = source(
        "def helper(value):\n        return value",
        source_line_numbers=[10, 12],
        truncated=True,
        executable_complete=False,
    )
    plan = build_checklist("What does helper return?", [evidence])
    result = reconcile_checklist(
        plan, [claim("helper returns value.", first=12, last=12)], declared(plan)
    )
    assert result["items"][0]["status"] == "support_uncertain"
    assert plan["source_excerpt_truncated"]
    for expression in ("b'\\xff'", "1e999", "2j", "..."):
        plan = build_checklist(
            "What does helper return?", [source(f"def helper():\n    return {expression}\n")]
        )
        json.dumps(plan, allow_nan=False)
        assert plan["items"][0]["source_candidates"][0]["literal_check_uncertain"]


def test_wrong_literal_argument_cannot_satisfy_a_reported_call_item():
    plan = build_checklist(
        "Which arguments does helper pass?", [source("def helper():\n    return callback(-1)\n")]
    )
    result = reconcile_checklist(plan, [claim("helper calls callback with 1.")], declared(plan))
    assert result["items"][0]["status"] == "support_uncertain"
    result = reconcile_checklist(plan, [claim("helper calls callback with -1.")], declared(plan))
    assert result["items"][0]["status"] == "supported_model_reported"
