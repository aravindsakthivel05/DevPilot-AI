"""Narrow necessary-condition checks for an opt-in claim review experiment."""

import ast
import re
import textwrap


def _guard_for_raise(lines, position):
    current = lines[position]["text"]
    indent = len(current) - len(current.lstrip())
    for earlier in reversed(lines[:position]):
        text = earlier["text"]
        if not text.strip():
            continue
        old_indent = len(text) - len(text.lstrip())
        if old_indent < indent and re.match(r"\s*(?:if|elif|except)\b", text):
            return text.strip()
        if old_indent == 0 and re.match(r"\s*(?:def|class)\b", text):
            break
    return None


def _condition_names(guard):
    guard = re.sub(r"(['\"]).*?\1", "", guard)
    guard = re.sub(r"\bas\s+\w+", "", guard)
    guard = re.sub(r"\b\w+\.(\w+)", r"\1", guard)
    names = re.findall(r"\b[A-Za-z_]\w*\b", guard)
    return {
        name.lower()
        for name in names
        if name.lower()
        not in {"if", "elif", "except", "as", "not", "in", "is", "none", "and", "or"}
        and len(name) > 1
    }


def _boolean_return_guards(source):
    try:
        tree = ast.parse(textwrap.dedent(source))
    except SyntaxError:
        return []
    rows = []

    def visit(node, guards):
        if isinstance(node, ast.If):
            test = ast.unparse(node.test)
            for child in node.body:
                visit(child, [*guards, test])
            for child in node.orelse:
                visit(child, [*guards, "not (" + test + ")"])
        elif isinstance(node, ast.Return) and isinstance(node.value, ast.Constant):
            if type(node.value.value) is bool:
                rows.append((node.value.value, guards))
        else:
            for child in ast.iter_child_nodes(node):
                visit(child, guards)

    visit(tree, [])
    return rows


def conditional_warning(claim, sources):
    """Return an uncertainty warning only for observed predicate/scope conflicts."""
    sentence = claim["text"]
    lowered = sentence.lower()
    if re.search(r"\b(?:always|never|every path|all cases)\b", lowered) and any(
        not source.get("executable_complete", source.get("excerpt_complete", False))
        for source in sources
    ):
        return "An incomplete implementation excerpt cannot establish this universal scope."

    error = re.search(r"\b([A-Z][A-Za-z0-9_]*(?:Error|Exception|Unfeasible))\b", sentence)
    if (
        error
        and re.search(r"\b(?:raise|raises|raised|re-raises|wraps)\b", lowered)
        and not re.search(r"\bre-rais(?:es|ed)\b", lowered)
    ):
        guards = []
        for source in sources:
            lines = sorted(source.get("lines", []), key=lambda row: row["line"])
            for index, line in enumerate(lines):
                if re.search(r"\braise\b.*\b" + re.escape(error[1]) + r"\b", line["text"]):
                    guard = _guard_for_raise(lines, index)
                    if guard:
                        guards.append(guard)
        claim_names = {name.lower() for name in re.findall(r"\b\w+\b", sentence)}
        if guards and not any(_condition_names(guard) <= claim_names for guard in guards):
            return (
                f"The stated {error[1]} trigger omits the cited executable guard; "
                "an error message or general event is not the predicate."
            )

    if (
        "typeerror" in lowered
        and "wrap" in lowered
        and not re.search(
            r"(?:conversion|fallback|integer|retry).{0,40}(?:fail|unsuccessful)|"
            r"(?:fail|unsuccessful).{0,40}(?:conversion|fallback|integer|retry)",
            lowered,
        )
    ):
        code = "\n".join(line["text"] for source in sources for line in source.get("lines", []))
        if re.search(r"except\s+TypeError", code) and re.search(r"(?:int\(|try:)", code):
            return "A TypeError enters an integer-index fallback that can succeed before wrapping."

    claimed_value = re.search(r"\breturns?\s+(True|False)\b", sentence, re.I)
    says_success = bool(
        re.search(r"\b(?:successful|succeeded|success|not failed|failed is False)\b", lowered)
    )
    if claimed_value and says_success:
        requested = claimed_value[1].lower() == "true"
        for source in sources:
            code = "\n".join(line["text"] for line in source.get("lines", []))
            matching = [
                guards for value, guards in _boolean_return_guards(code) if value == requested
            ]
            if matching and all(
                any(
                    re.search(r"\boutcome\.failed\b", guard) and not guard.startswith("not ")
                    for guard in guards
                )
                for guards in matching
            ):
                return "The cited boolean return is guarded by a failed outcome, not success."
    return None
