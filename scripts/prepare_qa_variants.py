"""Copy frozen questions and snapshot identities for paired QA runs."""

import shutil
from pathlib import Path

BASE = Path(__file__).resolve().parents[1] / "evaluation/qa-quality-2026-10-16"
VARIANTS = ("paired-baseline", "detail-plan", "predicate-review", "combined")


def prepare():
    for variant in VARIANTS:
        for stage in ("networkx", "behavior"):
            destination = BASE / f"{variant}-{stage}"
            destination.mkdir(parents=True, exist_ok=True)
            for name in ("questions.json", "snapshots.json"):
                original = BASE / f"baseline-{stage}" / name
                target = destination / name
                if target.exists() and target.read_bytes() != original.read_bytes():
                    raise ValueError(f"Frozen {name} changed: {target}")
                if not target.exists():
                    shutil.copyfile(original, target)


if __name__ == "__main__":
    prepare()
