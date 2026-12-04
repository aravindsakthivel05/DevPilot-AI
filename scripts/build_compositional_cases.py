"""Materialize source-authored v2 labels; never generate repository QA answers."""

import ast
import hashlib
import json
import re
from pathlib import Path

from backend.qa_atomic import meaningful_python_lines, witness_hash
from scripts.test_new_repositories import save

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "evaluation/compositional-qa-cycle"
CHECKOUTS = ROOT / ".devpilot/compositional-qa-checkouts"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def definitions(source):
    found = {}

    def walk(node, prefix=""):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = prefix + child.name
                if name not in found or child.end_lineno - child.lineno > (
                    found[name].end_lineno - found[name].lineno
                ):
                    found[name] = child
                walk(child, name + ".")
            else:
                walk(child, prefix)

    walk(ast.parse(source))
    return found


def materialize(raw, snapshots):
    repo = raw["repository"]
    result = {k: v for k, v in raw.items() if k not in {"evidence", "details"}}
    result.update(
        schema_version=2,
        commit=snapshots[repo]["commit"],
        fingerprint=snapshots[repo]["fingerprint"],
        repository_url=snapshots[repo]["url"],
        published_results_seen=raw["split"] == "regression",
        reviews=[
            {
                "reviewer": "Codex",
                "method": "pinned source reading before QA trials",
                "independent": False,
            }
        ],
    )
    result["evidence"] = []
    for item in raw["evidence"]:
        source = (CHECKOUTS / repo / item["path"]).read_text()
        lines = source.splitlines()
        if item["owner"] == "<module>":
            start, end = item["range"]
        else:
            node = definitions(source)[item["owner"]]
            start, end = node.lineno, node.end_lineno
            if "range" in item:
                start, end = item["range"]
                if not node.lineno <= start <= end <= node.end_lineno:
                    raise ValueError(f"Range outside owner: {item}")
        meaningful = meaningful_python_lines(source) & set(range(start, end + 1))
        witnesses = item.get("witness_lines", sorted(meaningful))
        if witnesses != sorted(set(witnesses)) or not set(witnesses) <= meaningful:
            raise ValueError(f"Invalid source-authored witness selection: {item}")
        if not witnesses:
            raise ValueError(f"No meaningful witnesses: {item}")
        result["evidence"].append(
            {
                "id": item["id"],
                "path": item["path"],
                "owner": item["owner"],
                "start_line": start,
                "end_line": end,
                "anchor_text": lines[witnesses[0] - 1].strip(),
                "witness_lines": witnesses,
                "witness_sha256": witness_hash(item["path"], source, witnesses),
            }
        )
    result["details"] = [
        dict(item, fact_key=raw["id"] + "." + item["id"]) for item in raw["details"]
    ]
    return result


def history_inventory():
    names, urls, records = set(), set(), {}
    scanned = 0
    for path in sorted((ROOT / "evaluation").rglob("*")):
        if (
            BASE in path.parents
            or not path.is_file()
            or path.suffix
            not in {
                ".json",
                ".jsonl",
                ".md",
                ".txt",
                ".csv",
                ".yaml",
                ".yml",
            }
        ):
            continue
        text = path.read_text(errors="replace")
        scanned += 1
        found_urls = set(re.findall(r"https?://github\.com/([\w.-]+/[\w.-]+)", text))
        found_names = set(re.findall(r'"(?:repository|repo_name)"\s*:\s*"([\w.-]+)"', text))
        if path.suffix == ".json":
            try:
                payload = json.loads(text)
                if isinstance(payload, dict):
                    found_names.update(
                        k
                        for k, v in payload.items()
                        if isinstance(v, dict) and "commit" in v and "fingerprint" in v
                    )
            except json.JSONDecodeError:
                pass
        normalized = {url.removesuffix(".git").casefold() for url in found_urls}
        found_names.update(url.split("/")[-1] for url in normalized)
        if normalized or found_names:
            records[str(path.relative_to(ROOT))] = {
                "sha256": sha(path),
                "repository_names": sorted(n.casefold() for n in found_names),
                "repository_slugs": sorted(normalized),
            }
        names.update(n.casefold() for n in found_names)
        urls.update(normalized)
    return {
        "method": "Conservative inventory of every repository reference in prior evaluation text; includes unscored references as seen.",
        "scanned_files": scanned,
        "repository_names": sorted(names),
        "repository_slugs": sorted(urls),
        "references": records,
    }


def main():
    if (BASE / "freeze.json").exists():
        raise ValueError("Already frozen; do not rebuild labels for this experiment")
    snapshots = {}
    for group in ("development", "holdout", "regression"):
        snapshots.update(json.loads((BASE / f"{group}-index/snapshots.json").read_text()))
    definitions_file = json.loads((BASE / "case-definitions.json").read_text())
    cases = [materialize(case, snapshots) for case in definitions_file["cases"]]
    save(BASE / "snapshots.json", snapshots)
    for split in ("development", "holdout", "regression"):
        save(
            BASE / f"{split}-cases.json",
            {
                "schema_version": 2,
                "split": split,
                "cases": [case for case in cases if case["split"] == split],
            },
        )
    # This inventory is fixed once; later reports legitimately mention the holdout.
    if not (BASE / "history-inventory.json").exists():
        save(BASE / "history-inventory.json", history_inventory())
    print({"cases": len(cases), "repositories": sorted(snapshots)})


if __name__ == "__main__":
    main()
