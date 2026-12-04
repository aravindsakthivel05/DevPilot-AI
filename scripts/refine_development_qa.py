"""Add exact source ranges for each published development detail before trials."""

import json
import subprocess
from pathlib import Path

from backend.qa_cases import validate_case

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "evaluation/qa-quality-2026-10-16"
CHECKOUTS = {
    "networkx": ROOT / ".devpilot/networkx-2026-10-06-checkouts/networkx",
    "tenacity": ROOT / ".devpilot/behavior-2026-10-05-checkouts/tenacity",
    "boltons": ROOT / ".devpilot/behavior-2026-10-05-checkouts/boltons",
}
NX_CONNECTED = "networkx/algorithms/components/connected.py"
NX_DAG = "networkx/algorithms/dag.py"
NX_PATH = "networkx/algorithms/shortest_paths/generic.py"
TENACITY = "tenacity/retry.py"
BOLTONS_PATH = "boltons/iterutils.py"
BOLTONS_CACHE = "boltons/cacheutils.py"

# Each row is one rubric detail; a detail may require more than one source span.
LINKS = {
    "networkx-easy": [
        [(NX_CONNECTED, 88, 88)],
        [(NX_CONNECTED, 84, 85)],
        [(NX_CONNECTED, 83, 86), (NX_CONNECTED, 265, 280)],
        [(NX_CONNECTED, 87, 88)],
    ],
    "networkx-medium": [
        [(NX_DAG, 287, 290), (NX_DAG, 303, 303)],
        [(NX_DAG, 285, 285), (NX_DAG, 297, 297)],
        [(NX_DAG, 292, 294)],
        [(NX_DAG, 296, 299)],
        [(NX_DAG, 305, 308)],
    ],
    "networkx-hard": [
        [(NX_PATH, 135, 138)],
        [(NX_PATH, 138, 138)],
        [(NX_PATH, 150, 151)],
        [(NX_PATH, 152, 153)],
        [(NX_PATH, 154, 155)],
        [(NX_PATH, 156, 157)],
        [(NX_PATH, 158, 160)],
        [(NX_PATH, 159, 160), (NX_PATH, 178, 178)],
    ],
    "tenacity-result": [
        [(TENACITY, 207, 209), (TENACITY, 223, 225)],
        [(TENACITY, 211, 213), (TENACITY, 227, 229)],
        [(TENACITY, 211, 213), (TENACITY, 227, 229)],
        [(TENACITY, 211, 212), (TENACITY, 227, 228)],
        [(TENACITY, 227, 228)],
    ],
    "tenacity-cause": [
        [(TENACITY, 185, 195)],
        [(TENACITY, 193, 193)],
        [(TENACITY, 191, 195)],
        [(TENACITY, 187, 195)],
        [(TENACITY, 181, 183)],
        [(TENACITY, 185, 197)],
        [(TENACITY, 191, 197)],
    ],
    "boltons-path": [
        [(BOLTONS_PATH, 1358, 1359)],
        [(BOLTONS_PATH, 1367, 1372)],
        [(BOLTONS_PATH, 1363, 1366)],
        [(BOLTONS_PATH, 1373, 1377), (BOLTONS_PATH, 72, 76)],
        [(BOLTONS_PATH, 1378, 1380)],
        [(BOLTONS_PATH, 1378, 1381)],
        [(BOLTONS_PATH, 1382, 1382)],
    ],
    "boltons-cache": [
        [(BOLTONS_CACHE, 365, 367)],
        [(BOLTONS_CACHE, 368, 368), (BOLTONS_CACHE, 170, 183)],
        [(BOLTONS_CACHE, 376, 377)],
        [(BOLTONS_CACHE, 369, 370)],
        [(BOLTONS_CACHE, 371, 372)],
        [(BOLTONS_CACHE, 373, 374), (BOLTONS_CACHE, 225, 231)],
        [(BOLTONS_CACHE, 369, 374)],
    ],
}


def refine() -> dict:
    historical = json.loads((BASE / "historical-cases.json").read_text())
    cases = [case for case in historical["cases"] if case["split"] == "development"]
    for case in cases:
        if not case["answerable"]:
            continue
        paths = LINKS[case["id"]]
        if len(paths) != len(case["details"]):
            raise ValueError(f"Detail mapping count differs: {case['id']}")
        checkout = CHECKOUTS[case["repository"]]
        commit = subprocess.run(
            ["git", "-C", str(checkout), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        if commit != case["commit"]:
            raise ValueError(f"Checkout changed: {case['repository']}")
        source_files = {
            path: (checkout / path).read_text() for detail in paths for path, _, _ in detail
        }
        identity = {}
        evidence = []
        for detail, spans in zip(case["details"], paths, strict=True):
            ids = []
            for path, first, last in spans:
                key = path, first, last
                if key not in identity:
                    eid = f"evidence-{len(evidence) + 1}"
                    identity[key] = eid
                    lines = source_files[path].splitlines()
                    anchor = next(line.strip() for line in lines[first - 1 : last] if line.strip())
                    evidence.append(
                        {
                            "id": eid,
                            "path": path,
                            "start_line": first,
                            "end_line": last,
                            "anchor_text": anchor,
                        }
                    )
                ids.append(identity[key])
            detail["evidence_ids"] = ids
            detail["link_precision"] = "source_reviewed_detail"
        case["evidence"] = evidence
        case["reviews"].append(
            {
                "reviewer": "Codex exact source-range linkage",
                "method": "manual inspection of pinned source before candidate trials",
                "independent": False,
            }
        )
        validate_case(case, case, source_files=source_files)
    return {"schema_version": 2, "role": "development_detail_source_labels", "cases": cases}


if __name__ == "__main__":
    (BASE / "development-cases.json").write_text(
        json.dumps(refine(), indent=2, ensure_ascii=False) + "\n"
    )
