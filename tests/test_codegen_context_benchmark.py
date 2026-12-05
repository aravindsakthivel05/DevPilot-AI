import json

import pytest

from backend.evidence import estimated_tokens
from scripts import evaluate_codegen_context as bench


def test_context_budget_and_range_recall_use_supplied_lines():
    evidence = [
        {
            "id": "function",
            "path": "pricing.py",
            "start_line": 8,
            "source": "def total():\n    value = 1\n    return value\n",
        },
        {
            "id": "helper",
            "path": "rules.py",
            "start_line": 4,
            "source": "limit = 10\n",
        },
    ]
    labels = [
        {"path": "pricing.py", "start": 8, "end": 10},
        {"path": "rules.py", "start": 4, "end": 4},
    ]
    supplied = bench.code_blocks(evidence, 64)
    assert estimated_tokens(json.dumps(supplied, ensure_ascii=False)) <= 64
    assert bench.range_recall(evidence, labels, retrieved=True) == (1, [True, True])
    assert bench.range_recall(supplied, labels) == (0.5, [True, False])


def test_unseen_and_test_edits_are_rejected():
    blocks = [
        {"path": "pricing.py", "source": "    return 0\n"},
        {"path": "tests/test_pricing.py", "source": "    assert False\n"},
    ]
    for path, old in [
        ("pricing.py", "    return 1"),
        ("tests/test_pricing.py", "    assert False"),
        (".", "anything"),
    ]:
        with pytest.raises(ValueError, match="implementation text"):
            bench.exact_edits({"edits": [{"path": path, "old": old, "new": ""}]}, blocks)


def test_existing_tests_cannot_disappear_from_a_verified_fix():
    baseline = {
        "exit_code": 1,
        "test_report": {
            "available": True,
            "cases": [
                {"id": "regression", "status": "failed"},
                {"id": "existing", "status": "passed"},
            ],
        },
    }
    result = {
        "exit_code": 0,
        "test_report": {
            "available": True,
            "passed": 1,
            "cases": [{"id": "regression", "status": "passed"}],
        },
    }
    assert not bench.verified_fix(baseline, result)
    result["test_report"]["cases"].append({"id": "existing", "status": "passed"})
    assert bench.verified_fix(baseline, result)


def test_paired_deltas_preserve_missing_usage_and_unavailable_runs():
    rows = [
        {
            "task": "a",
            "repeat": 1,
            "variant": "small",
            "correct": False,
            "usage": {"total_tokens": 100},
        },
        {
            "task": "a",
            "repeat": 1,
            "variant": "large",
            "correct": True,
            "usage": {"total_tokens": 160},
        },
        {"task": "b", "repeat": 1, "variant": "small", "correct": False},
        {"task": "b", "repeat": 1, "variant": "large", "correct": None},
    ]
    summary, paired = bench.compare(rows, ["small", "large"])
    assert summary["large"]["graded"] == 1
    assert paired[0]["metrics"]["correct"] == {"mean_delta": 1, "pairs": 1}
    assert paired[0]["metrics"]["total_tokens"] == {"mean_delta": 60, "pairs": 1}
    assert paired[0]["metrics"]["prompt_tokens"] == {"mean_delta": None, "pairs": 0}
