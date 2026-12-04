# Phase 3 checkpoint — source-linked checklist complete

**Change:** `improve-compositional-qa-coverage`  
**Completed:** tasks 1.1–1.6, 2.1–2.4 and 3.1–3.4 (14 of 28 tasks).  
**Next:** Phase 4 only — review and bounded omission repair.  
**QA answer trials run in this cycle:** 0. Fresh holdout answers remain closed.

## Saved work

- Question-derived checklist with stable IDs for requested conditions, arguments,
  returns, no-op paths, aliases, keywords, caught/raised exceptions and ordering.
- At most 24 items and two supplied-source candidates per item; explicit item,
  candidate, source-input and excerpt truncation diagnostics.
- Snapshot/path/owner/line/hash links, with uncertainty for missing guard context,
  unresolved alternatives and unsupported structural/literal checks.
- Opt-in generator integration under `DEVPILOT_QA_SOURCE_CHECKLIST=1`. Off by
  default; the disabled payload and schema retain baseline behavior.
- The checklist/instruction cost shares the existing 4,096-token source budget
  and 8,192-token context. No extra provider call or output-token increase.
- Final claim reconciliation with explicit missing-evidence, omitted-explanation,
  supported-model-reported and uncertain statuses. References survive audit index
  changes; helper mentions and unsupported claims cannot establish coverage.
- Reproducible omitted-return, unresolved-alternative and reported-return fixtures
  in `phase-3/examples.json`; no generated answers were used for these examples.
- Implementation/response documentation in [PHASE-3.md](PHASE-3.md).

Existing accepted claims and retry policy are preserved. No new omission-repair
loop, exception-review intervention or candidate promotion is implemented here.

## Verification

- Full pytest suite: **347 passed, 1 skipped**.
- Lint and formatting: passed.
- OpenSpec strict validation: passed.
- Frozen benchmark and protected historical inputs: unchanged and verified.
- Saved Phase 2 output hashes: unchanged and verified.
- Three synthetic examples reproduce with zero model calls.
- Tests cover stable IDs, alternatives, caps, snapshot/line links, disabled payload
  compatibility, one-call generation, shared budgets, final claim indices,
  unsupported claims, missing operands/returns/guards, nested owners and literals.

The Phase 2 checkpoint/readable checkpoint is archived in `phase-2/checkpoint/`.
Its original diagnostic outputs remain intact; its runner correctly rejects
resumption with changed backend code. Do not overwrite earlier results.

## Limits

`source_checklist` is a fallible diagnostic. `supported_model_reported` does not
mean entailment, exhaustive behavior coverage or factual correctness. Structural
and lexical checks can miss valid paraphrases and fail to detect wrong claims.
Missing source does not prove a behavior is absent from the repository. Every
report retains `semantic_support_proven=false`.

No answer-accuracy improvement or promotion gate has been measured. The prior
Phase 2 packing losses remain recorded. The fresh holdout stays closed through
candidate selection. The original benchmark freeze hash remains
`532275357ec9e4c0074fb07d8f33f2edcf4f6af9d8e4eb883a3187103d131a51`.

## Validate and resume

```sh
.venv/bin/python -m scripts.validate_compositional_benchmark
.venv/bin/python -m scripts.check_source_checklist_examples
```

In the Codex chat, send:

```text
$openspec-apply-change improve-compositional-qa-coverage
Implement Phase 4 only, continuing from evaluation/compositional-qa-cycle/checkpoint.json.
```

Phase 4 implements tasks 4.1–4.5: exception-flow review, source-supported omission
feedback, one repair within the shared attempt/call/time limits, claim-preservation
checks, documentation and the next checkpoint. Keep evaluator labels out of
inference prompts and preserve the frozen cases, model digests and budgets.
