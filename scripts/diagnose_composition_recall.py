"""Prepare pinned embeddings, then compare source reads offline without QA answers."""

import argparse
import copy
import hashlib
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import httpx

from backend.qa_cases import canonical_hash
from backend.qa_composition_recall import score_source_stages, source_cost, summarize_source_runs
from scripts.build_compositional_cases import BASE, ROOT, sha
from scripts.test_new_repositories import hashes, save
from scripts.validate_compositional_benchmark import validate

OUTPUT = BASE / "phase-2"


def cases_for_diagnostic():
    # Never pass holdout questions/labels/source to this diagnostic.
    return sum(
        [
            json.loads((BASE / f"{s}-cases.json").read_text())["cases"]
            for s in ("development", "regression")
        ],
        [],
    )


def configure():
    settings = json.loads((BASE / "settings.json").read_text())
    os.environ.update(settings["environment"])
    os.environ.update(DEVPILOT_MODEL_SOURCE_SELECTION="0", DEVPILOT_VERIFY_CLAIMS="0")
    from backend import db

    db.DB_PATH = ROOT / settings["environment"]["DEVPILOT_DATA"] / "devpilot.sqlite3"
    return settings


def vector_identity(cases, settings):
    return {
        "benchmark_freeze_sha256": sha(BASE / "freeze.json"),
        "questions_sha256": canonical_hash(
            [(c["id"], c["question"]) for c in cases if c["answerable"]]
        ),
        "model": settings["models"]["embedding"],
        "embedding_revision": settings["environment"]["DEVPILOT_EMBEDDING_REVISION"],
    }


def index_digest(repo_id):
    from backend import db

    digest = hashlib.sha256()
    with db.connection() as connection:
        for row in connection.execute(
            "SELECT e.symbol_id,e.model,e.signature,e.vector FROM embeddings e JOIN symbols s ON e.symbol_id=s.id WHERE s.repo_id=? ORDER BY e.symbol_id",
            (repo_id,),
        ):
            digest.update(json.dumps(list(row), separators=(",", ":")).encode())
    return digest.hexdigest()


def prepare_vectors(cases, settings):
    """Index/query embeddings only. Never invoke the generator or answer reviewer."""
    from backend import db, providers

    tags = httpx.get("http://127.0.0.1:11434/api/tags", timeout=10).json()["models"]
    expected = settings["models"]["embedding"]
    if next(r["digest"] for r in tags if r["name"] == expected["name"]) != expected["digest"]:
        raise ValueError("Installed embedding model differs from the benchmark")
    snapshots = json.loads((BASE / "snapshots.json").read_text())
    cache_path = OUTPUT / "query-vectors.json"
    identity = vector_identity(cases, settings)
    cache = (
        json.loads(cache_path.read_text())
        if cache_path.exists()
        else {"identity": identity, "queries": {}, "index_preparation": {}}
    )
    if cache["identity"] != identity:
        raise ValueError("Cached query vectors belong to changed inputs or model")
    for repo in sorted({c["repository"] for c in cases}):
        rid = snapshots[repo]["id"]
        with db.connection() as connection:
            existing = [
                dict(r)
                for r in connection.execute(
                    "SELECT e.* FROM embeddings e JOIN symbols s ON e.symbol_id=s.id WHERE s.repo_id=?",
                    (rid,),
                )
            ]
        before = sorted({r["signature"] for r in existing})
        if providers.index_embeddings(db.symbols(rid), cached_vectors=existing) != "ready":
            raise ValueError("Embedding preparation did not finish")
        cache["index_preparation"].setdefault(
            repo,
            {
                "before_signatures": before,
                "pinned_signature": providers.embedding_signature(),
                "reason": "Bind the existing source snapshot's dense index to the frozen explicit model revision; no source or labels changed",
            },
        )
        cache["index_preparation"][repo]["index_sha256"] = index_digest(rid)
        save(cache_path, cache)
        print(f"{repo}: pinned dense index ready", flush=True)
    for case in cases:
        if not case["answerable"] or case["id"] in cache["queries"]:
            continue
        cache["queries"][case["id"]] = {
            "question": case["question"],
            "vector": providers.embed([case["question"]], purpose="query")[0],
        }
        save(cache_path, cache)
    cache["complete"] = len(cache["queries"]) == sum(c["answerable"] for c in cases)
    cache["prepared_at"] = datetime.now(timezone.utc).isoformat()
    save(cache_path, cache)
    print("Pinned query vectors ready; QA answers generated = 0", flush=True)


def run_identity(cases, settings, cache):
    from backend import providers

    snapshots = json.loads((BASE / "snapshots.json").read_text())
    dense_indexes = {
        name: index_digest(snapshots[name]["id"])
        for name in sorted({c["repository"] for c in cases})
    }
    if any(
        value != cache["index_preparation"][name]["index_sha256"]
        for name, value in dense_indexes.items()
    ):
        raise ValueError("Prepared dense index changed")
    return {
        "benchmark_freeze_sha256": sha(BASE / "freeze.json"),
        "cases_sha256": canonical_hash(cases),
        "backend": hashes(),
        "runner_sha256": sha(Path(__file__)),
        "settings": settings,
        "query_vectors_sha256": sha(OUTPUT / "query-vectors.json"),
        "dense_indexes": dense_indexes,
        "embedding_signature": providers.embedding_signature(),
        "diagnostic_overrides": {
            "source_selection": "disabled equally for both variants; no model selection outputs",
            "claim_review": "not invoked",
            "answers": "not invoked",
            "query_embedding": "cached pinned vectors; network forbidden during diagnostic",
            "mode": "hybrid",
            "schedule": "one paired source-only diagnostic per case, not the three-repeat QA comparison",
        },
    }


def validate_resume(saved, current):
    if saved != current:
        raise ValueError(
            "Changed source diagnostic identity; retain this run and use a new output directory"
        )


def stored_sources(repo_id):
    from backend import db

    with db.connection() as connection:
        return dict(
            connection.execute("SELECT path,content FROM files WHERE repo_id=?", (repo_id,))
        )


def recompute(report, cases):
    """Re-score saved buffers against pinned source, with no retrieval or provider."""
    snapshots = json.loads((BASE / "snapshots.json").read_text())
    case_map = {c["id"]: c for c in cases}
    sources = {
        name: stored_sources(snapshots[name]["id"]) for name in {c["repository"] for c in cases}
    }
    expected = {(c["id"], variant) for c in cases for variant in ("baseline", "composition")}
    observed = [(r["case_id"], r["variant"]) for r in report["runs"]]
    if len(set(observed)) != len(observed) or set(observed) != expected:
        raise ValueError("Incomplete or duplicate diagnostic schedule")
    replay = copy.deepcopy(report["runs"])
    for row in replay:
        if row["status"] == "complete":
            case = case_map[row["case_id"]]
            row["score"] = score_source_stages(case, row["stages"], sources[case["repository"]])
            if row["score"] != next(
                r["score"]
                for r in report["runs"]
                if r["case_id"] == row["case_id"] and r["variant"] == row["variant"]
            ):
                raise ValueError("Saved source score does not reproduce")
            if source_cost(row["stages"], row["cost"]["read_ms"]) != row["cost"]:
                raise ValueError("Saved source costs do not reproduce from buffers")
    return summarize_source_runs(replay)


def run(cases, settings, output, *, verify_only=False):
    from backend import providers
    from backend.rag import pipeline

    cache = json.loads((OUTPUT / "query-vectors.json").read_text())
    if not cache.get("complete") or cache["identity"] != vector_identity(cases, settings):
        raise ValueError("Prepare complete pinned query vectors first")
    identity = run_identity(cases, settings, cache)
    path = output / "source-recall.json"
    report = (
        json.loads(path.read_text())
        if path.exists()
        else {"identity": identity, "runs": [], "qa_answers_generated": 0, "holdout_cases_run": 0}
    )
    validate_resume(report["identity"], identity)
    if verify_only:
        summary = recompute(report, cases)
        if summary != json.loads((output / "summary.json").read_text()):
            raise ValueError("Saved source summary does not reproduce")
        print("All source scores and aggregates reproduce from saved stage buffers")
        return
    by_question = {r["question"]: r["vector"] for r in cache["queries"].values()}
    snapshots = json.loads((BASE / "snapshots.json").read_text())
    done = {(r["case_id"], r["variant"]) for r in report["runs"]}

    def forbidden(*args, **kwargs):
        raise AssertionError("Provider/network calls are forbidden in the offline diagnostic")

    def cached_embed(texts, purpose=None):
        if purpose != "query" or any(q not in by_question for q in texts):
            raise ValueError("Unprepared query embedding")
        return [by_question[q] for q in texts]

    with (
        patch.object(pipeline, "embed", cached_embed),
        patch.object(providers, "request", forbidden),
        patch.object(pipeline, "generate", forbidden),
        patch.object(httpx.Client, "send", forbidden),
    ):
        for case in cases:
            rid = snapshots[case["repository"]]["id"]
            original = None
            completed = next(
                (
                    r
                    for r in report["runs"]
                    if r["case_id"] == case["id"] and r["status"] == "complete"
                ),
                None,
            )
            if completed:
                original = copy.deepcopy(completed["stages"]["retrieved"])
                retrieval_trace = completed["initial_retrieval_trace"]
            for variant in ("baseline", "composition"):
                key = (case["id"], variant)
                if key in done:
                    continue
                row = {
                    "case_id": case["id"],
                    "split": case["split"],
                    "variant": variant,
                    "answerable": case["answerable"],
                    "required_evidence_count": len(case["evidence"]),
                    "required_detail_count": len(case["details"]),
                    "status": "unavailable",
                }
                try:
                    if not case["answerable"]:
                        if not pipeline.asks_external_state(case["question"]):
                            raise ValueError("Guard predicate failed")
                        row["status"] = "guard_predicate_only"
                    else:
                        if original is None:
                            pool, warning, semantic = pipeline.retrieve(
                                rid, case["question"], mode="hybrid", limit=8, hops=2
                            )
                            retrieval_trace = copy.deepcopy(pipeline.TRACE.get())
                            if warning or not semantic:
                                raise ValueError(f"Pinned hybrid retrieval unavailable: {warning}")
                            original = pool
                        initial = copy.deepcopy(original)
                        # Offline source selection is intentionally identical: no
                        # selector model is called, and the common pool is retained.
                        selected = copy.deepcopy(initial)
                        os.environ["DEVPILOT_QA_COMPOSITION_READS"] = (
                            "1" if variant == "composition" else "0"
                        )
                        before = time.perf_counter()
                        gathered, trace = pipeline.read_selected_evidence(
                            rid, case["question"], copy.deepcopy(selected), source_limit=8
                        )
                        elapsed = (time.perf_counter() - before) * 1000
                        context = pipeline.generation_context(rid, case["question"], gathered)
                        stages = {
                            "retrieved": initial,
                            "selected": selected,
                            "gathered": gathered,
                            "supplied": context,
                        }
                        row.update(
                            status="complete",
                            stages=stages,
                            read_trace=trace,
                            initial_retrieval_trace=retrieval_trace,
                            score=score_source_stages(case, stages, stored_sources(rid)),
                            cost=source_cost(stages, round(elapsed, 3)),
                        )
                except (ValueError, OSError) as exc:
                    row["error"] = str(exc)
                report["runs"].append(row)
                save(path, report)
                print(case["id"], variant, row["status"], flush=True)
    # Initial retrieval must match byte-for-byte within every completed pair.
    for case in cases:
        pair = [
            r for r in report["runs"] if r["case_id"] == case["id"] and r["status"] == "complete"
        ]
        if len(pair) == 2 and pair[0]["stages"]["retrieved"] != pair[1]["stages"]["retrieved"]:
            raise ValueError("Paired initial retrieval differs")
    save(output / "summary.json", recompute(report, cases))
    print("Saved offline source diagnostic; QA answers generated = 0")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare-vectors", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--output", type=Path, default=OUTPUT / "diagnostic-final")
    args = parser.parse_args()
    validate()
    settings = configure()
    cases = cases_for_diagnostic()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    args.output.mkdir(parents=True, exist_ok=True)
    if args.prepare_vectors:
        prepare_vectors(cases, settings)
    else:
        run(cases, settings, args.output, verify_only=args.verify)


if __name__ == "__main__":
    main()
