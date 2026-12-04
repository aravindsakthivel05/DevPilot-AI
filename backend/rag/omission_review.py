"""Source-only review aids and validated omission feedback, never entailment proof."""

import ast
import os
import textwrap

from ..evidence import source_lines


def enabled():
    return os.environ.get("DEVPILOT_QA_OMISSION_REVIEW", "0").lower() in ("1", "true", "yes")


def validate_settings():
    if enabled() and any(
        os.environ.get(name, "0").lower() in ("1", "true", "yes")
        for name in (
            "DEVPILOT_QA_CROSSFILE_READS",
            "DEVPILOT_QA_DETAIL_PLAN",
            "DEVPILOT_QA_PREDICATE_REVIEW",
        )
    ):
        raise ValueError("Omission review and older experiments must be declared separately.")


def exception_paths(sources):
    """Inspect lexical try/handler/raise ownership; do not execute or infer dispatch."""
    rows = []
    for source in sources[:8]:
        lines = (
            {row["line"]: row["text"] for row in source["lines"]}
            if "lines" in source
            else source_lines(source)
        )
        if not lines or max(lines) - min(lines) > 10000:
            continue
        first, last = min(lines), max(lines)
        try:
            tree = ast.parse(
                textwrap.dedent("\n".join(lines.get(n, "") for n in range(first, last + 1)))
            )
        except (SyntaxError, RecursionError):
            continue
        parents = {c: p for p in ast.walk(tree) for c in ast.iter_child_nodes(p)}
        for node in ast.walk(tree):
            if not isinstance(node, ast.Raise):
                continue
            ancestors, parent = [], parents.get(node)
            while parent:
                ancestors.append(parent)
                if isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                    break
                parent = parents.get(parent)
            handler = next((p for p in ancestors if isinstance(p, ast.ExceptHandler)), None)
            owner = parents.get(handler) if handler else None
            witness = set(range(first + node.lineno - 1, first + node.end_lineno))
            if handler:
                witness.update(
                    range(
                        first + handler.lineno - 1,
                        first + (handler.type.end_lineno if handler.type else handler.lineno),
                    )
                )
            if isinstance(owner, (ast.Try, ast.TryStar)):
                witness.add(first + owner.lineno - 1)
                for statement in owner.body:
                    witness.update(
                        range(first + statement.lineno - 1, first + statement.end_lineno)
                    )
            guards = []
            for ancestor in ancestors:
                if isinstance(ancestor, ast.If):
                    witness.update(
                        range(first + ancestor.lineno - 1, first + ancestor.test.end_lineno)
                    )
                    guards.append(
                        {
                            "test": ast.unparse(ancestor.test)[:240],
                            "branch": "else"
                            if any(node in ast.walk(c) for c in ancestor.orelse)
                            else "then",
                        }
                    )
            rows.append(
                {
                    "source_id": source.get("source_id", source.get("citation_number")),
                    "raised": ast.unparse(node.exc)[:240] if node.exc else "reraise",
                    "caught": ast.unparse(handler.type)[:240]
                    if handler and handler.type
                    else "BaseException"
                    if handler
                    else None,
                    "cause": ast.unparse(node.cause)[:120] if node.cause else None,
                    "try_body": [ast.unparse(s)[:240] for s in owner.body[:4]]
                    if isinstance(owner, (ast.Try, ast.TryStar))
                    else [],
                    "guards": guards[:4],
                    "witness_lines": sorted(witness),
                    "context_complete": witness <= lines.keys()
                    and bool(
                        source.get("executable_complete", source.get("excerpt_complete", False))
                    ),
                    "structural_only": True,
                }
            )
            if len(rows) >= 16:
                return rows
    return rows


def reconcile_review(plan, declared, claims, final_claims=None):
    """Missing items need explicit reviewer basis within all supplied witnesses."""
    rows = plan["items"]
    expected = {r["id"] for r in rows}
    valid = (
        isinstance(declared, list)
        and len(declared) == len(rows)
        and all(
            isinstance(r, dict)
            and isinstance(r.get("item_id"), str)
            and r.get("status") in ("covered", "missing", "uncertain")
            and isinstance(r.get("claim_indices"), list)
            and len(r["claim_indices"]) <= 6
            and all(type(i) is int and 0 <= i < len(claims) for i in r["claim_indices"])
            for r in declared
        )
        and {r["item_id"] for r in declared} == expected
    )
    lookup = {r["item_id"]: r for r in declared} if valid else {}
    from .source_checklist import reconcile_checklist

    reconciled = reconcile_checklist(
        plan,
        final_claims if final_claims is not None else claims,
        [{k: r[k] for k in ("item_id", "status", "claim_indices")} for r in declared]
        if valid
        else None,
        draft_claims=claims,
    )
    matched = {r["id"]: r for r in reconciled["items"]}
    output = []
    for item in rows:
        review = lookup.get(item["id"], {})
        candidates = item["source_candidates"]
        supplied = (
            bool(candidates)
            and not item["omitted_source_candidates"]
            and all(
                c["snapshot"]
                and c["ownership_visible"]
                and not c["context_incomplete"]
                and not c["expression_truncated"]
                and not c["guards_truncated"]
                and not c.get("literal_check_uncertain")
                for c in candidates
            )
        )
        # Explicit alternatives must actually occur in source, not just the question.
        if item["alternative"]:
            supplied = supplied and any(
                item["alternative"].lower() in (c["expression"] + str(c["guards"])).lower()
                for c in candidates
            )
        basis = review.get("basis", [])
        required = {(c["source_id"], n) for c in candidates for n in c["witness_lines"]}
        valid_basis = (
            isinstance(basis, list)
            and 1 <= len(basis) <= 2
            and all(
                isinstance(b, dict)
                and all(type(b.get(k)) is int for k in ("source_id", "start_line", "end_line"))
                and 1 <= b["start_line"] <= b["end_line"] < b["start_line"] + 80
                and all(
                    (b["source_id"], n) in required
                    for n in range(b["start_line"], b["end_line"] + 1)
                )
                for b in basis
            )
            and required
            <= {
                (b["source_id"], n)
                for b in basis
                for n in range(b["start_line"], b["end_line"] + 1)
            }
        )
        linked = review.get("claim_indices", [])
        covered = matched[item["id"]]["status"] == "supported_model_reported"
        status = "evidence_missing" if not candidates else "support_uncertain"
        if supplied and review.get("status") == "missing" and valid_basis:
            status = "explanation_missing"
        elif supplied and review.get("status") == "covered" and covered:
            status = "supported_model_reported"
        output.append(
            {
                **item,
                "status": status,
                "review_status": review.get("status", "unavailable"),
                "repair_eligible": status == "explanation_missing",
                "reason": "reviewed_supplied_omission"
                if status == "explanation_missing"
                else "reviewed_claim_explanation"
                if status == "supported_model_reported"
                else "no_supplied_witness"
                if status == "evidence_missing"
                else "unverified_or_incomplete_support",
                "basis": basis if valid_basis else [],
                "draft_claim_indices": linked,
                "claim_indices": matched[item["id"]]["claim_indices"],
                "semantic_support_proven": False,
            }
        )
    return {
        **plan,
        "items": output,
        "review_status": "reviewed" if valid else "invalid_or_unavailable",
        "semantic_support_proven": False,
    }


def repair_items(metrics):
    return [
        r for r in metrics.get("omission_review", {}).get("items", []) if r.get("repair_eligible")
    ]


def progress_key(metrics):
    return frozenset(
        r["id"]
        for r in metrics.get("omission_review", {}).get("items", [])
        if r["status"] == "supported_model_reported"
    )
