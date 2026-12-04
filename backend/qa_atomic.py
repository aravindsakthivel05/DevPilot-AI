"""Version 2 QA facts and source witnesses; independent of the frozen v1 scorer."""

import ast
import io
import tokenize
from collections import defaultdict

from .qa_cases import canonical_hash, validate_case

PATTERNS = {
    "assignment_configuration",
    "composed_hooks",
    "helper_flow",
    "pass_through",
    "alias_mapping",
    "exception_translation",
    "constructor_kwargs",
}
FACT_KINDS = {
    "condition",
    "argument",
    "return",
    "order",
    "assignment",
    "exception",
    "alias",
    "construction",
    "abstention",
}


def meaningful_python_lines(source):
    """Token-bearing lines, excluding comments, whitespace and actual docstrings.

    Definitions and control-flow headers are structural witnesses, not evidence
    that a line ran. Multiline string data outside docstrings remains meaningful.
    """
    tree = ast.parse(source)
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = node.body
            if (
                body
                and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)
            ):
                docstrings.update(range(body[0].lineno, body[0].end_lineno + 1))
    ignored = {
        tokenize.COMMENT,
        tokenize.NL,
        tokenize.NEWLINE,
        tokenize.INDENT,
        tokenize.DEDENT,
        tokenize.ENDMARKER,
        tokenize.ENCODING,
    }
    return {
        line
        for token in tokenize.generate_tokens(io.StringIO(source).readline)
        if token.type not in ignored and token.string.strip()
        for line in range(token.start[0], token.end[0] + 1)
        if line not in docstrings
    }


def witness_hash(path, source, numbers):
    lines = source.splitlines()
    return canonical_hash({"path": path, "lines": [[n, lines[n - 1]] for n in numbers]})


def python_definition_ranges(source):
    found = defaultdict(list)

    def visit(node, prefix=""):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = prefix + child.name
                found[name].append((child.lineno, child.end_lineno))
                visit(child, name + ".")
            else:
                visit(child, prefix)

    visit(ast.parse(source))
    return found


def validate_cycle_manifest(lock, proposed):
    """A later trial must retain the Phase 1 data, settings, roles, and gates."""
    for field in (
        "schema_version",
        "files",
        "repository_roles",
        "models",
        "settings",
        "gates",
        "schedule_sha256",
    ):
        if field not in lock or field not in proposed or lock[field] != proposed[field]:
            raise ValueError(f"Frozen cycle {field} changed or missing")
    if lock["schema_version"] != 2:
        raise ValueError("Expected v2 cycle manifest")


def validate_atomic_case(case, snapshot, *, source_files):
    if case.get("schema_version") != 2:
        raise ValueError("Atomic cases require schema_version 2")
    if case.get("split") not in {"development", "holdout", "regression"}:
        raise ValueError("Invalid atomic case split")
    # Reuse v1's identity/link validation without extending or changing its API.
    legacy = dict(case)
    if case["split"] == "regression":
        if case.get("published_results_seen") is not True:
            raise ValueError("Regression cases must explicitly declare seen results")
        legacy["split"] = "historical_holdout"
    validate_case(legacy, snapshot, source_files=source_files)
    if case["split"] == "holdout" and case.get("published_results_seen") is not False:
        raise ValueError("Holdout must explicitly declare unseen answer results")
    tags = case.get("patterns")
    if not isinstance(tags, list) or len(set(tags)) != len(tags) or not set(tags) <= PATTERNS:
        raise ValueError("Invalid or duplicate pattern tags")
    if case["answerable"] and not tags:
        raise ValueError("Answerable cases require pattern tags")
    texts, keys = set(), set()
    for detail in case["details"]:
        text = " ".join(detail["text"].casefold().split())
        key = detail.get("fact_key")
        if not isinstance(key, str) or not key or key in keys or text in texts:
            raise ValueError("Duplicate or missing atomic fact")
        if detail.get("kind") not in FACT_KINDS:
            raise ValueError("Invalid atomic fact kind")
        texts.add(text)
        keys.add(key)
    for evidence in case["evidence"]:
        source = source_files[evidence["path"]]
        numbers = evidence.get("witness_lines")
        if (
            not isinstance(numbers, list)
            or not numbers
            or any(type(n) is not int for n in numbers)
            or numbers != sorted(set(numbers))
        ):
            raise ValueError("Missing or invalid executable witnesses")
        if any(not evidence["start_line"] <= n <= evidence["end_line"] for n in numbers):
            raise ValueError("Witness outside labelled source range")
        if not set(numbers) <= meaningful_python_lines(source):
            raise ValueError("Witness is not executable or structural Python source")
        if witness_hash(evidence["path"], source, numbers) != evidence.get("witness_sha256"):
            raise ValueError("Executable witness changed")
        owner = evidence.get("owner")
        if not isinstance(owner, str) or not owner:
            raise ValueError("Witness needs an owning definition")
        if owner != "<module>" and not any(
            first <= evidence["start_line"] <= evidence["end_line"] <= last
            for first, last in python_definition_ranges(source).get(owner, [])
        ):
            raise ValueError("Witness owner does not contain its source range")


def witness_coverage(evidence, supplied_lines):
    supplied = set(supplied_lines)
    exact = set(range(evidence["start_line"], evidence["end_line"] + 1))
    witnesses = set(evidence["witness_lines"])
    return {
        "exact_range_complete": exact <= supplied,
        "executable_witness_complete": witnesses <= supplied,
        "missing_witness_lines": sorted(witnesses - supplied),
        "missing_nonwitness_lines": sorted(exact - witnesses - supplied),
        "semantic_support_proven": False,
    }


def validate_atomic_collection(cases, snapshots, source_files, *, previously_seen=()):
    ids, roles = set(), {}
    patterns = defaultdict(set)
    counts = defaultdict(int)
    multi = cross = 0
    guards = defaultdict(set)
    for case in cases:
        repo, split = case["repository"], case["split"]
        if case["id"] in ids:
            raise ValueError("Duplicate case id")
        ids.add(case["id"])
        if repo not in snapshots or repo not in source_files:
            raise ValueError("Missing pinned repository")
        validate_atomic_case(case, snapshots[repo], source_files=source_files[repo])
        if repo in roles and roles[repo] != split:
            raise ValueError("Repository spans evaluation roles")
        roles[repo] = split
        if split == "holdout" and repo.casefold() in {r.casefold() for r in previously_seen}:
            raise ValueError("Holdout repository previously seen")
        counts[split + ("_answerable" if case["answerable"] else "_guards")] += 1
        if not case["answerable"]:
            guards[split].add(repo)
        if split == "development" and case["answerable"]:
            for pattern in case["patterns"]:
                patterns[pattern].add(repo)
            multi += len({(e["path"], e["owner"]) for e in case["evidence"]}) > 1
            cross += len({e["path"] for e in case["evidence"]}) > 1
    dev = {r for r, s in roles.items() if s == "development"}
    holdout = {r for r, s in roles.items() if s == "holdout"}
    if len(dev) < 3 or counts["development_answerable"] < 12 or "attrs" in dev:
        raise ValueError("Insufficient development cases or repositories")
    if any(len(patterns[p]) < 2 for p in PATTERNS):
        raise ValueError("Every pattern needs two development repositories")
    if multi * 2 < counts["development_answerable"] or cross < 4:
        raise ValueError("Insufficient multi-definition or cross-file questions")
    if len(holdout) < 2 or counts["holdout_answerable"] < 6:
        raise ValueError("Insufficient fresh holdout")
    if not dev <= guards["development"] or not holdout <= guards["holdout"]:
        raise ValueError("Each repository needs a live-state guard")
    return {
        "counts": dict(counts),
        "repositories": roles,
        "pattern_repositories": {p: sorted(patterns[p]) for p in sorted(PATTERNS)},
        "multi_definition_development": multi,
        "cross_file_development": cross,
    }
