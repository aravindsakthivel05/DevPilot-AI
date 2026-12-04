"""Validation for pinned, source-reviewed repository QA cases.

Case labels are research inputs. Passing validation establishes identity and
internal consistency, not the correctness of a reviewer's interpretation.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from pathlib import PurePosixPath


def canonical_hash(value: object) -> str:
    """Hash a JSON value independently of whitespace and key order."""
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be nonempty text")
    return value


def _digest(value: object, name: str, length: int) -> str:
    if not isinstance(value, str) or not re.fullmatch(rf"[0-9a-f]{{{length}}}", value):
        raise ValueError(f"{name} must be a {length}-character lowercase hex digest")
    return value


def validate_case(
    case: Mapping[str, object],
    snapshot: Mapping[str, str],
    *,
    source_files: Mapping[str, str] | None = None,
) -> None:
    """Reject stale snapshots and unsupported or disconnected evidence labels.

    ``source_files`` is optional for importing historical cases whose indexed
    snapshot is offline. Live evaluation must supply stored snapshot files so
    source coordinates and anchor text can be checked before scoring.
    """
    _text(case.get("id"), "case id")
    _text(case.get("repository"), "repository")
    _text(case.get("question"), "question")
    _digest(case.get("commit"), "commit", 40)
    _digest(case.get("fingerprint"), "fingerprint", 64)
    if case["commit"] != snapshot.get("commit") or case["fingerprint"] != snapshot.get(
        "fingerprint"
    ):
        raise ValueError("Case commit or fingerprint differs from its pinned snapshot")
    if case.get("answerable") is not True and case.get("answerable") is not False:
        raise ValueError("answerable must be boolean")
    if case.get("split") not in ("development", "holdout", "historical_holdout"):
        raise ValueError("Invalid case split")
    evidence = case.get("evidence")
    details = case.get("details")
    if not isinstance(evidence, list) or not isinstance(details, list) or not details:
        raise ValueError("Case needs evidence and required detail lists")
    if case["answerable"] and not evidence:
        raise ValueError("Answerable case has no required evidence")
    if not case["answerable"] and evidence:
        raise ValueError("Unanswerable case must not label required source evidence")
    evidence_ids = set()
    for item in evidence:
        if not isinstance(item, dict):
            raise ValueError("Evidence must be an object")
        identity = _text(item.get("id"), "evidence id")
        if identity in evidence_ids:
            raise ValueError("Duplicate evidence id")
        evidence_ids.add(identity)
        path = _text(item.get("path"), "evidence path")
        if path.startswith("/") or ".." in PurePosixPath(path).parts or "\\" in path:
            raise ValueError("Evidence path must be snapshot-relative")
        start, end = item.get("start_line"), item.get("end_line")
        if type(start) is not int or type(end) is not int or start < 1 or end < start:
            raise ValueError("Invalid evidence range")
        anchor = _text(item.get("anchor_text"), "anchor text")
        if source_files is not None:
            source = source_files.get(path)
            if source is None:
                raise ValueError(f"Missing indexed source: {path}")
            lines = source.splitlines()
            if end > len(lines) or anchor not in "\n".join(lines[start - 1 : end]):
                raise ValueError(f"Evidence range does not match stored source: {path}")
    detail_ids = set()
    for item in details:
        if not isinstance(item, dict):
            raise ValueError("Detail must be an object")
        identity = _text(item.get("id"), "detail id")
        if identity in detail_ids:
            raise ValueError("Duplicate detail id")
        detail_ids.add(identity)
        _text(item.get("text"), "detail text")
        links = item.get("evidence_ids")
        if not isinstance(links, list) or any(not isinstance(link, str) for link in links):
            raise ValueError("Detail evidence_ids must be a list of ids")
        if case["answerable"] and not links:
            raise ValueError("Answerable detail has no evidence link")
        if not case["answerable"] and links:
            raise ValueError("Unanswerable detail cannot link source evidence")
        if len(links) != len(set(links)) or not set(links) <= evidence_ids:
            raise ValueError("Detail has duplicate or unknown evidence link")
    reviews = case.get("reviews")
    if not isinstance(reviews, list) or not reviews:
        raise ValueError("Case needs source review provenance")
    for review in reviews:
        if not isinstance(review, dict):
            raise ValueError("Review must be an object")
        _text(review.get("reviewer"), "reviewer")
        _text(review.get("method"), "review method")
        if review.get("independent") is not True and review.get("independent") is not False:
            raise ValueError("Review independence must be explicit")


def validate_collection(cases: list[dict], snapshots: Mapping[str, Mapping[str, str]]) -> None:
    """Check identities and enforce repository separation across active splits."""
    seen_ids: set[str] = set()
    repository_splits: dict[str, str] = {}
    for case in cases:
        repository = case.get("repository")
        if repository not in snapshots:
            raise ValueError(f"No pinned snapshot for {repository}")
        validate_case(case, snapshots[repository])
        if case["id"] in seen_ids:
            raise ValueError(f"Duplicate case id: {case['id']}")
        seen_ids.add(case["id"])
        split = case["split"]
        if split != "historical_holdout":
            previous = repository_splits.setdefault(repository, split)
            if previous != split:
                raise ValueError(f"Repository spans development and holdout: {repository}")
