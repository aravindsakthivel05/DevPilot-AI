"""Locked, resumable development trials. Never schedules fresh holdout answers."""

import argparse
import copy
import fcntl
import hashlib
import json
import os
import platform
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import httpx

from backend.qa_cases import canonical_hash

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "evaluation/compositional-qa-cycle"
OUTPUT = BASE / "phase-5"
CODE = (
    "scripts/compositional_trials.py",
    "scripts/review_compositional_trials.py",
    "scripts/summarize_compositional_trials.py",
)
EXPLICIT_DEFAULTS = {"DEVPILOT_VERIFY_CLAIMS": "1", "DEVPILOT_VERIFY_MODEL": "qwen2.5-coder:14b"}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w") as stream:
        stream.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


def read(path):
    return json.loads(path.read_text())


def now():
    return datetime.now(timezone.utc).isoformat()


def cases():
    return [
        c
        for split in ("development", "regression")
        for c in read(BASE / f"{split}-cases.json")["cases"]
    ]


def schedule():
    rows = read(BASE / "run-schedule.json")["development_and_seen_regression"]
    allowed = {c["id"]: c for c in cases()}
    ids = []
    for row in rows:
        case = allowed.get(row["case_id"])
        if not case or row["split"] != case["split"] or row["split"] == "holdout":
            raise ValueError("Development schedule contains an unapproved case")
        ids.append(row["id"])
    if len(ids) != len(set(ids)) or len(ids) != 216:
        raise ValueError("Changed or duplicate frozen schedule")
    return rows


def configure(variant="baseline", *, reject_ambient=False):
    settings = read(BASE / "settings.json")
    env = {**settings["environment"], **EXPLICIT_DEFAULTS, **settings["variants"][variant]}
    if reject_ambient:
        for key, value in os.environ.items():
            if key.startswith("DEVPILOT_") and (key not in env or value != env[key]):
                raise ValueError(f"Unfrozen ambient setting: {key}")
    os.environ.update(env)
    from backend import db

    db.DB_PATH = ROOT / env["DEVPILOT_DATA"] / "devpilot.sqlite3"
    return settings


def effective_environment():
    # Credentials are neither required for this local protocol nor persisted.
    return {
        k: v
        for k, v in sorted(os.environ.items())
        if k.startswith("DEVPILOT_") and k != "DEVPILOT_API_KEY"
    }


def model_state():
    response = httpx.get("http://127.0.0.1:11434/api/tags", timeout=10)
    response.raise_for_status()
    tags = {m["name"]: m["digest"] for m in response.json()["models"]}
    for role, model in read(BASE / "settings.json")["models"].items():
        if tags.get(model["name"]) != model["digest"]:
            raise ValueError(f"Installed model identity differs: {role}")
    return {m["name"]: tags[m["name"]] for m in read(BASE / "settings.json")["models"].values()}


def observation():
    data = {
        "at": now(),
        "hardware": {
            "platform": platform.platform(),
            "machine": platform.machine(),
            "cpu_count": os.cpu_count(),
        },
    }
    try:
        response = httpx.get("http://127.0.0.1:11434/api/ps", timeout=5)
        response.raise_for_status()
        data["loaded_models"] = response.json()
        data["provider_available"] = True
    except (httpx.HTTPError, ValueError) as exc:
        data.update(provider_available=False, error_type=type(exc).__name__)
    return data


def index_identity():
    from backend import db

    snapshots = read(BASE / "snapshots.json")
    result = {}
    # Fresh holdout source/index contents are not consumed here.
    with db.connection() as connection:
        for name in sorted({c["repository"] for c in cases()}):
            rid = snapshots[name]["id"]
            state = connection.execute(
                "SELECT fingerprint,status FROM repositories WHERE id=?", (rid,)
            ).fetchone()
            if tuple(state) != (snapshots[name]["fingerprint"], "ready"):
                raise ValueError(f"Snapshot is not pinned/ready: {name}")
            parts = {}
            for table, query in {
                "files": "SELECT path,content,language FROM files WHERE repo_id=? ORDER BY path",
                "symbols": "SELECT * FROM symbols WHERE repo_id=? ORDER BY id",
                "edges": "SELECT * FROM edges WHERE repo_id=? ORDER BY source,target,kind,line,label",
                "chunks": "SELECT * FROM chunks WHERE repo_id=? ORDER BY id",
                "embeddings": "SELECT e.* FROM embeddings e JOIN symbols s ON e.symbol_id=s.id WHERE s.repo_id=? ORDER BY e.symbol_id",
            }.items():
                parts[table] = canonical_hash(
                    [list(row) for row in connection.execute(query, (rid,))]
                )
            result[name] = parts
    return result


def identity():
    return {
        "freeze_sha256": sha(BASE / "freeze.json"),
        "backend": {
            str(p.relative_to(ROOT)): sha(p) for p in sorted((ROOT / "backend").rglob("*.py"))
        },
        "runner": {p: sha(ROOT / p) for p in CODE},
        "files": {
            name: sha(BASE / name)
            for name in (
                "development-cases.json",
                "regression-cases.json",
                "regression-map.json",
                "settings.json",
                "run-schedule.json",
                "snapshots.json",
            )
        },
        "indexes": index_identity(),
        "models": read(BASE / "settings.json")["models"],
        "effective_baseline_environment": {
            **read(BASE / "settings.json")["environment"],
            **EXPLICIT_DEFAULTS,
        },
        "protocol": {
            "source_review_model": "gemma3:12b",
            "review_context": 8192,
            "review_max_output": 2048,
            "review_request_seconds": 180,
            "review_batch_tasks": 8,
            "review_retries": 0,
            "qa_reruns": 0,
            "holdout_answers": "forbidden",
            "cache_policy": "fresh lexical cache per case; provider model cache observed, frozen counterbalanced order",
            "in_progress_on_resume": "record interrupted; never regenerate",
        },
    }


def validate_lock(lock, current):
    if lock["identity"] != current:
        raise ValueError("Frozen trial identity changed; incompatible resume rejected")
    if lock["schedule"] != schedule():
        raise ValueError("Locked schedule changed")


def row_path(row):
    return OUTPUT / "runs" / (row["id"].replace("/", "__") + ".json")


def seal(row):
    return {
        **row,
        "record_sha256": canonical_hash({k: v for k, v in row.items() if k != "record_sha256"}),
    }


def validate_saved_run(row, spec, lock):
    if row.get("identity_sha256") != lock["identity_sha256"] or any(
        row.get(k) != v for k, v in spec.items()
    ):
        raise ValueError("Saved run identity differs from locked schedule")
    if (
        row.get("status") != "in_progress"
        and row.get("record_sha256") != seal(row)["record_sha256"]
    ):
        raise ValueError("Saved terminal outcome changed")
    expected = {
        **lock["identity"]["effective_baseline_environment"],
        **read(BASE / "settings.json")["variants"][spec["variant"]],
    }
    if row.get("effective_environment") != expected:
        raise ValueError("Saved effective settings differ from locked variant")


def recover_interrupted(row):
    if row.get("status") == "in_progress":
        return seal(
            {
                **row,
                "status": "interrupted",
                "finished_at": now(),
                "error": "Interrupted scheduled attempt retained without regeneration",
            }
        )
    return row


@contextmanager
def single_writer():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with (OUTPUT / ".active.lock").open("a") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("A Phase 5 writer is already active") from exc
        yield


def prepare():
    from scripts.validate_compositional_benchmark import validate

    configure(reject_ambient=True)
    validate()
    checkpoint = read(BASE / "phase-4/checkpoint/checkpoint.json")
    for key in ("frozen_inputs", "outputs_sha256"):
        for name, digest in checkpoint[key].items():
            if sha(BASE / name) != digest:
                raise ValueError(f"Checkpoint input/output changed: {name}")
    current = identity()
    if current["backend"] != checkpoint["phase_4_backend_sha256"]:
        raise ValueError("Backend changed since Phase 4; do not silently redefine candidate")
    installed = model_state()
    lock = {
        "created_at": now(),
        "identity": current,
        "identity_sha256": canonical_hash(current),
        "schedule": schedule(),
        "installed_models": installed,
        "observation": observation(),
        "source_review": "Independent pinned model, not human adjudication; uncertain/unavailable reviews block eligibility",
    }
    path = OUTPUT / "trial-lock.json"
    if path.exists():
        lock = read(path)
        validate_lock(lock, current)
    else:
        save(path, lock)
    return lock


def run_one(spec, case, lock):
    from backend import providers
    from backend.rag import pipeline, retrieval_cache
    from backend.rag.question_budget import CURRENT

    settings = configure(spec["variant"])
    record = {
        **spec,
        "repository": case["repository"],
        "question": case["question"],
        "status": "in_progress",
        "started_at": now(),
        "identity_sha256": lock["identity_sha256"],
        "effective_environment": effective_environment(),
        "runtime_before": observation(),
        "stages": {},
        "generation_contexts": [],
        "requests": [],
    }
    path = row_path(spec)
    save(path, record)  # Durable intent before any answer/provider work.
    with retrieval_cache._LOCK:
        retrieval_cache._CACHE.clear()
    original_retrieve, original_read, original_generate, original_request = (
        pipeline.retrieve,
        pipeline.read_selected_evidence,
        pipeline.generate,
        providers.request,
    )

    def retrieve(*args, **kwargs):
        result = original_retrieve(*args, **kwargs)
        if "retrieved" not in record["stages"]:
            record["stages"]["retrieved"] = copy.deepcopy(result[0])
            record["initial_trace"] = copy.deepcopy(pipeline.TRACE.get())
        return result

    def read_sources(*args, **kwargs):
        record["stages"]["selected"] = copy.deepcopy(args[2])
        result = original_read(*args, **kwargs)
        record["stages"]["gathered"] = copy.deepcopy(result[0])
        return result

    def generate(question, evidence, **kwargs):
        record["generation_contexts"].append(copy.deepcopy(evidence))
        save(path, record)
        return original_generate(question, evidence, **kwargs)

    def request(endpoint, payload):
        budget = CURRENT.get()
        before = len(budget.calls) if budget else 0
        event = {
            "endpoint": endpoint,
            "request_sha256": canonical_hash(payload),
            "model": payload.get("model"),
            "started_at": now(),
        }
        try:
            response = original_request(endpoint, payload)
            event.update(status="returned", response=response)
            return response
        except Exception as exc:
            event.update(status="failed", error_type=type(exc).__name__, error=str(exc))
            raise
        finally:
            event["transport_calls"] = len(budget.calls) - before if budget else None
            record["requests"].append(event)
            save(path, record)

    started = time.perf_counter()
    try:
        with (
            patch.object(pipeline, "retrieve", retrieve),
            patch.object(pipeline, "read_selected_evidence", read_sources),
            patch.object(pipeline, "generate", generate),
            patch.object(providers, "request", request),
        ):
            pinned = read(BASE / "snapshots.json")[case["repository"]]
            answer = pipeline.answer(
                pinned["id"],
                case["question"],
                mode=settings["request"]["mode"],
                limit=settings["request"]["limit"],
                hops=settings["request"]["hops"],
                use_model=True,
            )
        record.update(status="completed", result=answer)
        selected = answer.get("generation_diagnostics", {}).get("selected_attempt")
        if selected and selected <= len(record["generation_contexts"]):
            record["stages"]["supplied"] = record["generation_contexts"][selected - 1]
        else:
            record["stages"]["supplied"] = []
    except Exception as exc:
        record.update(status="failed", error_type=type(exc).__name__, error=str(exc))
    record.update(wall_seconds=round(time.perf_counter() - started, 3), finished_at=now())
    record = seal(record)
    save(path, record)
    return record


def run(limit=None):
    configure(reject_ambient=True)
    lock = read(OUTPUT / "trial-lock.json")
    validate_lock(lock, identity())
    model_state()
    by_case = {c["id"]: c for c in cases()}
    executed = 0
    for spec in lock["schedule"]:
        path = row_path(spec)
        if path.exists():
            row = read(path)
            if row["identity_sha256"] != lock["identity_sha256"] or any(
                row[k] != v for k, v in spec.items()
            ):
                raise ValueError("Saved run identity differs from locked schedule")
            validate_saved_run(row, spec, lock)
            recovered = recover_interrupted(row)
            if recovered != row:
                save(path, recovered)
            continue
        if limit is not None and executed >= limit:
            break
        validate_lock(lock, identity())
        model_state()
        row = run_one(spec, by_case[spec["case_id"]], lock)
        executed += 1
        print(f"{spec['id']}: {row['status']}, {row['wall_seconds']}s", flush=True)
        validate_lock(lock, identity())
    print("Saved scheduled outcomes; fresh holdout remains closed.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "run", "verify"))
    parser.add_argument(
        "--limit",
        type=int,
        help="Run at most this many missing scheduled IDs; never rerun existing IDs",
    )
    args = parser.parse_args()
    with single_writer():
        if args.action == "prepare":
            lock = prepare()
            print("Locked", lock["identity_sha256"], "scheduled", len(lock["schedule"]))
        elif args.action == "run":
            run(args.limit)
        else:
            configure(reject_ambient=True)
            validate_lock(read(OUTPUT / "trial-lock.json"), identity())
            print("Trial identity verified")


if __name__ == "__main__":
    main()
