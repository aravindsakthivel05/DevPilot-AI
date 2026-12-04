"""Opt-in claim guards catch wrong conditions while keeping sound partial claims."""

import json

from backend.claim_audit import audit
from backend.rag.conditional_review import conditional_warning
from backend.rag.support_checks import support_warning


def source(code, qualified="pkg.fn"):
    return {
        "source_id": 1,
        "qualified": qualified,
        "path": "pkg.py",
        "executable_complete": True,
        "lines": [
            {"line": number, "text": line} for number, line in enumerate(code.splitlines(), 1)
        ],
    }


def test_exception_claim_needs_executable_guard_not_error_message():
    item = source(
        "def topological_generations(indegree_map):\n"
        "    if indegree_map:\n"
        "        raise NetworkXUnfeasible('graph contains a cycle or graph changed')\n"
    )
    broad = {"text": "NetworkXUnfeasible is raised if the graph changes."}
    narrow = {"text": "NetworkXUnfeasible is raised if indegree_map remains nonempty."}
    assert conditional_warning(broad, [item])
    assert conditional_warning(narrow, [item]) is None
    runtime = source(
        "def step(node, graph):\n"
        "    if node not in graph:\n"
        "        raise RuntimeError('graph changed')\n"
    )
    assert conditional_warning({"text": "RuntimeError is raised if the graph changes."}, [runtime])
    assert not conditional_warning(
        {"text": "RuntimeError is raised if node is absent from graph."}, [runtime]
    )


def test_wrong_boolean_outcome_and_typeerror_fallback_are_flagged():
    outcome = source(
        "def check(retry_state):\n"
        "    if retry_state.outcome.failed:\n"
        "        if retry_state.outcome.exception():\n"
        "            return True\n"
        "    return False\n"
    )
    assert conditional_warning({"text": "A successful outcome returns True."}, [outcome])
    fallback = source(
        "def get_path(cur, seg):\n"
        "    try:\n"
        "        return cur[seg]\n"
        "    except TypeError:\n"
        "        try:\n"
        "            return cur[int(seg)]\n"
        "        except (ValueError, TypeError):\n"
        "            raise PathAccessError()\n"
    )
    assert conditional_warning(
        {"text": "get_path wraps TypeError in PathAccessError when accessing nested elements."},
        [fallback],
    )
    assert not conditional_warning(
        {"text": "get_path wraps TypeError if the integer fallback fails."}, [fallback]
    )


def test_subject_and_universal_scope_are_checked(monkeypatch):
    monkeypatch.setenv("DEVPILOT_QA_PREDICATE_REVIEW", "1")
    item = source("def get(self):\n    return self.value\n", "pkg.AlphaHandler.get")
    assert support_warning({"text": "BetaHandler.get returns the value."}, [item])
    item["executable_complete"] = False
    assert conditional_warning({"text": "AlphaHandler.get always returns the value."}, [item])


def test_audit_keeps_supported_claim_when_broad_condition_is_inconclusive(monkeypatch):
    monkeypatch.setenv("DEVPILOT_VERIFY_CLAIMS", "1")
    monkeypatch.setenv("DEVPILOT_QA_PREDICATE_REVIEW", "1")
    item = source(
        "def check(indegree_map):\n"
        "    result = list(indegree_map)\n"
        "    if indegree_map:\n"
        "        raise NetworkXUnfeasible('graph changed')\n"
        "    return result\n"
    )
    claims = [
        {
            "text": "check builds a list from indegree_map.",
            "aspect_id": 1,
            "status": "supported",
            "citations": [{"source_id": 1, "start_line": 2, "end_line": 2}],
        },
        {
            "text": "NetworkXUnfeasible is raised if the graph changes.",
            "aspect_id": 2,
            "status": "supported",
            "citations": [{"source_id": 1, "start_line": 3, "end_line": 4}],
        },
    ]

    def request(*_):
        return {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "decisions": [
                                    {
                                        "claim_index": 0,
                                        "verdict": "supported",
                                        "reason": "assignment",
                                    },
                                    {"claim_index": 1, "verdict": "supported", "reason": "error"},
                                ],
                                "coverage": [
                                    {"aspect_id": 1, "status": "complete", "missing_details": []},
                                    {"aspect_id": 2, "status": "complete", "missing_details": []},
                                ],
                            }
                        )
                    }
                }
            ]
        }

    revised, diagnostics, _ = audit(
        claims, ["list result", "exception trigger"], [item], request, 8192
    )
    assert revised[0]["text"] == claims[0]["text"]
    assert revised[1]["status"] == "insufficient_evidence"
    assert diagnostics["deterministic_guard_rejections"] == [1]
