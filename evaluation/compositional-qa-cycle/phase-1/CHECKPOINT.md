# Phase 1 checkpoint — benchmark frozen

**Change:** `improve-compositional-qa-coverage`  
**Completed:** Phase 1, tasks 1.1–1.6 (6 of 28 implementation tasks).  
**Next:** Phase 2 only — bounded evidence gathering.  
**QA answer trials run:** 0. Fresh holdout answer outputs remain unseen.

## Saved work

- New v2 atomic facts and executable source witnesses, with v1 compatibility.
- 12 development questions and three guards across click, werkzeug and pluggy:
  92 answer details, all seven patterns in at least two repositories each,
  ten questions using multiple definitions and six spanning files.
- Six fresh holdout questions and two guards across blinker and cachetools:
  39 answer details, pinned and indexed after the recorded history check.
- Three seen attrs regressions: 21 atomic answer facts mapped to all ten
  previously missing and four covered original details. The original questions,
  source identities, rubric and published results are preserved.
- Separate Gemma source-only review of all 158 labels (152 answer facts and six
  abstention labels), with current case hashes and retained superseded drafts.
  All final verdicts support the labels; no unresolved disagreements or overrides.
- Immutable `freeze.json` protecting cases, witnesses, provenance, source/schema
  tools, repository roles, installed model digests, common settings and gates.
- Predeclared three-repeat schedule: 216 development/regression case runs,
  including 168 answerable runs. The 16 holdout runs are gated on an eligible
  locked candidate. No interaction trial is scheduled.
- Dataset, cost estimates, commands and limitations in [README.md](README.md).

`checkpoint.json` contains the benchmark freeze hash, output hashes and exact
resume instruction. Retain the ignored local database/checkouts under
`.devpilot/compositional-qa-data` and `.devpilot/compositional-qa-checkouts`.
These contain the indexed source snapshots needed for offline validation.

## Verification

- Full pytest suite: **313 passed, 1 skipped**.
- `ruff check backend scripts tests`: passed.
- Formatting check for the nine new Phase 1 Python files: passed.
- OpenSpec strict validation: passed.
- Frozen benchmark validation and idempotent freeze verification: passed.
- Historical regression registration: all 12 protected input/result hashes
  unchanged, all 14 original detail mappings complete.
- All six guards match the existing live/private-state predicate; checked
  without calling the QA pipeline.
- Tests reject stale snapshots/witnesses, comment-only witnesses, duplicate
  facts, invalid links/owners, overlapping roles, previously seen holdouts,
  changed files/settings/models/gates, and stale or unresolved label reviews.

## Limits and remaining work

This phase prepares evaluation; it does not implement retrieval improvements or
demonstrate an accuracy gain. Source review uses a separate model and the primary
author, not an independent human. Line presence is not proof of semantic support
or runtime execution. Python-only questions from a few repositories cannot
guarantee broader adequacy. Holdout repositories may exist in model training
data; their answer outputs have not been evaluated in this project.

The intervention switches and shared limits in `settings.json` are declared
requirements for later implementation. Phase 5 must lock one final backend and
runner hash across all paired runs and verify live model digests before QA
generation. Keep the holdout closed through development selection.

## Resume

In the Codex chat, send:

```text
$openspec-apply-change improve-compositional-qa-coverage
Implement Phase 2 only, continuing from evaluation/compositional-qa-cycle/checkpoint.json.
```

First validate the frozen benchmark. Then implement tasks 2.1–2.4: bounded
assignment/composition/helper reads, integration and budget/provenance tests,
offline development/seen-regression source-recall diagnostics, and the next
checkpoint. Do not begin checklist changes or generate holdout answers in Phase 2.
