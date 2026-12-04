"""Question-derived, source-linked inspection items. No completeness certificate."""

import ast
import hashlib
import json
import math
import os
import re
import textwrap

from ..evidence import estimated_tokens, source_lines
from ..question_analysis import answer_aspects, symbol_references

DIMENSIONS = {
    "condition": r"\b(?:when|if|unless|conditions?|versus|otherwise|paths?)\b",
    "arguments": r"\b(?:arguments?|args|kwargs|passed?|forward\w*|receiv\w*|calls?)\b",
    "return": r"\b(?:return\w*|results?|yields?|values?)\b",
    "no_op": r"\b(?:no.op|unchanged|absent|disabled|none|nothing|skip\w*)\b",
    "alias": r"\b(?:alias\w*|names?|mapping|maps?|destination)\b",
    "keywords": r"\b(?:keywords?|kwargs|expanded|expansion)\b",
    "caught_exception": r"\b(?:exceptions?|errors?|caught|catch\w*|failure\w*)\b",
    "raised_exception": r"\b(?:exceptions?|errors?|rais\w*|failure\w*)\b",
    "exception_cause": r"\b(?:chain\w*|causes?|translated?|translation)\b",
    "order": r"\b(?:order|before|after|first|sequence|precedence)\b",
}
INSTRUCTION = (
    "Inspect each source_checklist item using only supplied lines. Explain the requested "
    "dimension and alternatives in actual cited claims; naming a helper is insufficient. "
    "Return source_checklist_coverage with item_id, covered/missing/uncertain status, and "
    "zero-based claim_indices. Source candidates and coverage judgments are fallible, "
    "not proof of correctness. Never guess missing evidence or omitted items."
)


def enabled():
    return os.environ.get("DEVPILOT_QA_SOURCE_CHECKLIST", "0").lower() in ("1", "true", "yes")


def words(text):
    return set(re.findall(r"[a-z_][a-z_0-9]*", text.lower()))


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def literal_metadata(node, *, implicit_none=False):
    values, uncertain = [], False

    class Literals(ast.NodeVisitor):
        def visit_Constant(self, value):
            values.append(value.value)

        def visit_UnaryOp(self, value):
            nonlocal uncertain
            try:
                values.append(ast.literal_eval(value))
            except (ValueError, TypeError):
                uncertain = True

    if node is not None:
        Literals().visit(node)
    elif implicit_none:
        values.append(None)
    if any(
        not isinstance(value, (type(None), bool, str, int, float))
        or isinstance(value, float)
        and not math.isfinite(value)
        for value in values
    ):
        values, uncertain = [], True
    return {"literal_values": values, **({"literal_check_uncertain": True} if uncertain else {})}


def inspection_items(question):
    """Stable item IDs depend on the question, never source rank or an answer key."""
    rows = []
    aspects = answer_aspects(question)
    for number, aspect in enumerate(aspects, 1):
        kinds = [
            kind for kind, pattern in DIMENSIONS.items() if re.search(pattern, aspect, re.I)
        ] or ["behavior"]
        pairs = re.findall(
            r"([\w.]+(?:-[\w]+)?)\s+(?:versus|vs\.?|or)\s+([\w.]+(?:-[\w]+)?)", aspect, re.I
        )
        alternatives = list(dict.fromkeys(term.strip(".?") for pair in pairs for term in pair))
        for kind in kinds:
            for alternative in alternatives or [None]:
                identity = [" ".join(question.split()), number, kind, alternative]
                rows.append(
                    {
                        "id": "sc." + digest(identity)[:16],
                        "aspect_id": number,
                        "dimension": kind,
                        "requested_detail": aspect[:600],
                        "alternative": alternative,
                    }
                )
    return rows


def structural_candidates(item):
    """Parse only supplied lines. Gaps never acquire invented source text."""
    lines = source_lines(item)
    if not lines:
        return []
    first, last = min(lines), max(lines)
    if last - first > 10000:
        return []
    try:
        tree = ast.parse(
            textwrap.dedent("\n".join(lines.get(n, "") for n in range(first, last + 1)))
        )
    except (SyntaxError, RecursionError):
        return []
    parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    output = []
    for node in ast.walk(tree):
        kind, expression = None, None
        if isinstance(node, (ast.Return, ast.Yield, ast.YieldFrom)):
            kind, expression = "return", ast.unparse(node.value) if node.value else "None"
        elif isinstance(node, ast.Call):
            kind, expression = "arguments", ast.unparse(node)
        elif isinstance(node, ast.If):
            kind, expression = "condition", ast.unparse(node.test)
        elif isinstance(node, ast.ExceptHandler):
            kind, expression = (
                "caught_exception",
                ast.unparse(node.type) if node.type else "BaseException",
            )
        elif isinstance(node, ast.Raise):
            kind, expression = "raised_exception", ast.unparse(node.exc) if node.exc else "reraise"
        elif isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value:
            kind, expression = "alias", ast.unparse(node)
        if not kind:
            continue
        # Headers carry conditions; their entire body is not one witness.
        end = (
            node.test.end_lineno
            if isinstance(node, ast.If)
            else (node.type.end_lineno if node.type else node.lineno)
            if isinstance(node, ast.ExceptHandler)
            else node.end_lineno
        )
        required = set(range(first + node.lineno - 1, first + end))
        guard_text = []
        owners = []
        parent = parents.get(node)
        while parent:
            if isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef)):
                owners.insert(0, parent.name)
            if isinstance(parent, ast.If):
                required.update(range(first + parent.lineno - 1, first + parent.test.end_lineno))
                branch = (
                    "else"
                    if any(node is child or node in ast.walk(child) for child in parent.orelse)
                    else "then"
                )
                guard_text.append({"test": ast.unparse(parent.test), "branch": branch})
            elif isinstance(parent, ast.ExceptHandler):
                end_header = parent.type.end_lineno if parent.type else parent.lineno
                required.update(range(first + parent.lineno - 1, first + end_header))
                guard_text.append(
                    {"caught": ast.unparse(parent.type) if parent.type else "BaseException"}
                )
            parent = parents.get(parent)
        if not required <= lines.keys():
            continue
        candidate = {
            "source_id": item.get("citation_number"),
            "source_identity": item.get("id"),
            "snapshot": item.get("snapshot"),
            "path": item["path"],
            "qualified": item.get("qualified", ""),
            "dimension": kind,
            "witness_lines": sorted(required),
            "statement_lines": list(range(first + node.lineno - 1, first + end)),
            "expression": expression[:240],
            "expression_truncated": len(expression) > 240,
            "guards": guard_text[:4],
            "guards_truncated": len(guard_text) > 4,
            "witness_sha256": digest([[n, lines[n]] for n in sorted(required)]),
            "structural_only": True,
            "context_incomplete": not item.get("executable_complete", False)
            and (bool(item.get("truncated")) or len(lines) != last - first + 1),
            "ownership_visible": bool(owners)
            or item.get("kind") in {"constant", "variable", "module"},
            **literal_metadata(
                node.test
                if isinstance(node, ast.If)
                else node.type
                if isinstance(node, ast.ExceptHandler)
                else node.exc
                if isinstance(node, ast.Raise)
                else node
                if isinstance(node, ast.Call)
                else node.value,
                implicit_none=isinstance(node, ast.Return),
            ),
        }
        if len(owners) > 1:
            candidate["qualified"] += "." + ".".join(owners[1:])
        output.append(candidate)
        if kind == "return" and (
            node.value is None or isinstance(node.value, (ast.Name, ast.Constant))
        ):
            output.append({**candidate, "dimension": "no_op"})
        if kind == "arguments" and node.keywords:
            output.append({**candidate, "dimension": "keywords"})
        if kind == "raised_exception" and node.cause:
            output.append(
                {
                    **candidate,
                    "dimension": "exception_cause",
                    "expression": ast.unparse(node.cause)[:240],
                    **literal_metadata(node.cause),
                }
            )
    return output


def prompt_view(plan):
    return {
        "version": plan["version"],
        "omitted_item_count": plan["omitted_item_count"],
        "source_input_truncated": plan["source_input_truncated"],
        "source_excerpt_truncated": plan.get("source_excerpt_truncated", False),
        "items": [
            {
                "id": row["id"],
                "aspect_id": row["aspect_id"],
                "dimension": row["dimension"],
                "alternative": row["alternative"],
                "source_candidates": [
                    {"source_id": c["source_id"], "witness_lines": c["witness_lines"]}
                    for c in row["source_candidates"]
                ],
                "omitted_source_candidates": row["omitted_source_candidates"],
            }
            for row in plan["items"]
        ],
    }


def prompt_cost(plan):
    return estimated_tokens(
        json.dumps(
            {"source_checklist": prompt_view(plan), "source_checklist_instruction": INSTRUCTION}
        )
    )


def build_checklist(question, evidence):
    requested = inspection_items(question)
    candidates = []
    for number, item in enumerate(evidence[:8], 1):
        candidates.extend(
            structural_candidates({**item, "citation_number": item.get("citation_number", number)})
        )
    output = []
    for row in requested[:24]:
        names = symbol_references(row["requested_detail"])
        names = names | {
            c["qualified"].rsplit(".", 1)[-1].lower()
            for c in candidates
            if c["qualified"]
            and re.search(
                r"(?<!\w)" + re.escape(c["qualified"].rsplit(".", 1)[-1]) + r"(?!\w)",
                row["requested_detail"],
                re.I,
            )
        }
        relevant = [
            c
            for c in candidates
            if c["dimension"] == row["dimension"] or row["dimension"] in {"order", "behavior"}
        ]

        def rank(candidate):
            identity = candidate["qualified"].lower()
            return (
                sum(identity == name or identity.endswith("." + name) for name in names),
                bool(
                    row["alternative"]
                    and row["alternative"].lower() in candidate["expression"].lower()
                ),
                len(words(row["requested_detail"]) & words(candidate["expression"])),
            )

        if names:
            exact = [c for c in relevant if rank(c)[0]]
            relevant = exact or [
                c
                for c in relevant
                if row["dimension"] in {"arguments", "keywords"}
                and any(name in c["expression"].lower() for name in names)
            ]
        if row["alternative"]:
            resolved = [
                c
                for c in relevant
                if row["alternative"].lower() in (c["expression"] + json.dumps(c["guards"])).lower()
            ]
            relevant = resolved or relevant
        ranked = sorted(
            relevant, key=lambda c: (*(-x for x in rank(c)), c["path"], c["witness_lines"])
        )
        linked = ranked[:2]
        output.append(
            {
                **row,
                "source_candidates": linked,
                "omitted_source_candidates": max(0, len(ranked) - 2),
                "status": "source_linked" if linked else "evidence_missing",
                "semantic_support_proven": False,
            }
        )
    plan = {
        "version": "source_checklist_v1",
        "items": output,
        "omitted_item_count": max(0, len(requested) - 24),
        "source_input_truncated": len(evidence) > 8,
        "source_excerpt_truncated": any(item.get("truncated", False) for item in evidence[:8]),
        "semantic_support_proven": False,
    }
    while plan["items"] and estimated_tokens(json.dumps(prompt_view(plan))) > 1024:
        plan["items"].pop()
        plan["omitted_item_count"] += 1
    return plan


def literals_explained(candidate, text):
    for value in candidate["literal_values"]:
        if value is None:
            if not re.search(r"\b(?:none|nothing)\b|no value", text):
                return False
        elif isinstance(value, bool):
            if str(value).lower() not in words(text):
                return False
        elif not re.search(r"(?<!\w)" + re.escape(str(value).lower()) + r"(?!\w)", text):
            return False
    return True


def coverage_schema(plan):
    ids = [item["id"] for item in plan["items"]]
    if not ids:
        return {"type": "array", "maxItems": 0, "items": {"type": "object"}}
    return {
        "type": "array",
        "minItems": len(ids),
        "maxItems": len(ids),
        "items": {
            "type": "object",
            "additionalProperties": False,
            "required": ["item_id", "status", "claim_indices"],
            "properties": {
                "item_id": {"type": "string", "enum": ids},
                "status": {"type": "string", "enum": ["covered", "missing", "uncertain"]},
                "claim_indices": {
                    "type": "array",
                    "maxItems": 6,
                    "items": {"type": "integer", "minimum": 0},
                },
            },
        },
    }


def reconcile_checklist(plan, claims, declared=None, *, draft_claims=None):
    """Conservative diagnostics only; never remove or rewrite a sound claim."""
    original = claims if draft_claims is None else draft_claims
    declarations, errors = {}, []
    expected = {row["id"] for row in plan["items"]}
    if declared is not None:
        if not isinstance(declared, list):
            errors.append("invalid_coverage_shape")
        else:
            for entry in declared:
                if (
                    not isinstance(entry, dict)
                    or set(entry) != {"item_id", "status", "claim_indices"}
                    or entry.get("item_id") not in expected
                    or entry.get("item_id") in declarations
                    or entry.get("status") not in {"covered", "missing", "uncertain"}
                    or not isinstance(entry.get("claim_indices"), list)
                    or len(entry["claim_indices"]) > 6
                    or len(set(i for i in entry["claim_indices"] if type(i) is int))
                    != len(entry["claim_indices"])
                    or any(
                        type(i) is not int or not 0 <= i < len(original)
                        for i in entry["claim_indices"]
                    )
                ):
                    errors.append("invalid_coverage_reference")
                    continue
                declarations[entry["item_id"]] = entry
            if set(declarations) != expected:
                errors.append("incomplete_item_coverage")
    if errors:
        declarations.clear()
    output = []
    for item in plan["items"]:
        declaration = declarations.get(item["id"], {})
        final_indices, draft_indices = [], declaration.get("claim_indices", [])
        for index, claim in enumerate(claims):
            if claim.get("aspect_id") != item["aspect_id"] or claim.get("status") != "supported":
                continue
            # Coverage indices from the model refer to the original draft. Audit
            # coalescing cannot redirect them to a different final claim.
            if any(
                original[i].get("status") == "supported"
                and original[i].get("text") == claim.get("text")
                and original[i].get("aspect_id") == claim.get("aspect_id")
                and original[i].get("citations") == claim.get("citations")
                for i in draft_indices
            ):
                final_indices.append(index)
        status, reason = "explanation_missing", "no_supported_explanation"
        if not item["source_candidates"]:
            status, reason = "evidence_missing", "no_supplied_structural_witness"
        elif not declaration:
            possible = [
                c
                for c in claims
                if c.get("aspect_id") == item["aspect_id"]
                and c.get("status") == "supported"
                and re.search(DIMENSIONS.get(item["dimension"], r"."), c.get("text", ""), re.I)
            ]
            status, reason = (
                ("support_uncertain", "model_coverage_unavailable")
                if possible
                else ("explanation_missing", "dimension_not_explained")
            )
        elif declaration.get("status") == "covered":
            status, reason = "support_uncertain", "claim_or_witness_not_established"
            matched = set()
            for index in final_indices:
                claim = claims[index]
                text = claim["text"].lower()
                cue = DIMENSIONS.get(item["dimension"], r"\b(?:does|uses|performs)\b")
                if not re.search(cue, text, re.I):
                    status, reason = "explanation_missing", "dimension_not_explained"
                    continue
                for candidate_index, candidate in enumerate(item["source_candidates"]):
                    cited = {
                        n
                        for n in candidate["witness_lines"]
                        if any(
                            citation.get("source_id") == candidate["source_id"]
                            and citation["start_line"] <= n <= citation["end_line"]
                            for citation in claim.get("citations", [])
                        )
                    }
                    operands = words(candidate["expression"]) - {
                        "return",
                        "raise",
                        "if",
                        "else",
                        "none",
                        "true",
                        "false",
                    }
                    alternative = item["alternative"]
                    complete = (
                        bool(candidate["snapshot"])
                        and candidate["ownership_visible"]
                        and not candidate["expression_truncated"]
                        and not candidate["guards_truncated"]
                        and not candidate.get("literal_check_uncertain")
                        and not candidate["context_incomplete"]
                        and not item["omitted_source_candidates"]
                    )
                    if (
                        complete
                        and literals_explained(candidate, text)
                        and set(candidate["witness_lines"]) <= cited
                        and (not operands or operands <= words(text))
                        and (
                            not alternative
                            or alternative.lower() in text
                            and alternative.lower()
                            in (candidate["expression"] + json.dumps(candidate["guards"])).lower()
                        )
                    ):
                        matched.add(candidate_index)
            if len(matched) == len(item["source_candidates"]):
                status, reason = (
                    "supported_model_reported",
                    "model_report_and_explanation_match_supplied_witness",
                )
            elif matched:
                status, reason = "explanation_missing", "incomplete_source_explanation"
        elif declaration.get("status") == "uncertain":
            status, reason = "support_uncertain", "model_reported_uncertainty"
        output.append(
            {
                **item,
                "status": status,
                "reason": reason,
                "claim_indices": final_indices,
                "draft_claim_indices": draft_indices,
                "semantic_support_proven": False,
            }
        )
    return {**plan, "items": output, "coverage_errors": errors, "semantic_support_proven": False}
