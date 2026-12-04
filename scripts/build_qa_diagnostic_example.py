"""Build a small, source-derived example of opt-in answer diagnostics."""

import json
from pathlib import Path

from backend.rag.conditional_review import conditional_warning
from backend.rag.obligations import detail_source_plan, detail_status

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "evaluation/qa-quality-2026-10-16/diagnostic-example.json"


def example():
    question = (
        "Which conditions raise RuntimeError versus NetworkXUnfeasible in topological_generations?"
    )
    code = (
        "def topological_generations(G, indegree_map):\n"
        "    for node in G:\n"
        "        if node not in G:\n"
        "            raise RuntimeError('Graph changed during iteration')\n"
        "    if indegree_map:\n"
        "        raise NetworkXUnfeasible('Graph contains a cycle or graph changed')\n"
    )
    source = {
        "citation_number": 1,
        "qualified": "networkx.algorithms.dag.topological_generations",
        "path": "networkx/algorithms/dag.py",
        "source": code,
        "start_line": 289,
    }
    plan = detail_source_plan(question, [source])
    covered = {
        "items": [
            {
                "id": row["requirement_id"],
                "status": "covered" if row["dimension"] == "core" else "missing",
                "claim_indices": [0] if row["dimension"] == "core" else [],
            }
            for row in plan
        ]
    }
    broad = {"text": "NetworkXUnfeasible is raised if the graph changes."}
    review_source = {
        "lines": [
            {"line": number, "text": line} for number, line in enumerate(code.splitlines(), 289)
        ],
        "executable_complete": True,
    }
    warning = conditional_warning(broad, [review_source])
    return {
        "fixture": "illustrative source-derived diagnostic; not a scored model answer",
        "detail_status": detail_status(plan, covered),
        "generation_diagnostics": {
            "attempts": [
                {
                    "claim_audit": {
                        "factual_support_proven": False,
                        "deterministic_guard_rejections": [1],
                        "decisions": [
                            {
                                "claim_index": 1,
                                "verdict": "uncertain",
                                "reason": warning,
                            }
                        ],
                    }
                }
            ]
        },
        "claims": [
            {"text": "The function yields generation lists.", "status": "supported"},
            {
                "text": "Some requested details were not established by the cited source; supported details remain available.",
                "status": "insufficient_evidence",
            },
        ],
    }


if __name__ == "__main__":
    OUTPUT.write_text(json.dumps(example(), indent=2) + "\n")
