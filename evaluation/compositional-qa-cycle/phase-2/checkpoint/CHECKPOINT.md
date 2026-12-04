# Phase 2 checkpoint — bounded evidence gathering complete

**Change:** `improve-compositional-qa-coverage`  
**Completed:** Phases 1 and 2, tasks 1.1–1.6 and 2.1–2.4 (10 of 28 implementation tasks).  
**Next:** Phase 3 only — source-linked checklist.  
**QA answer trials run:** 0. Fresh holdout answer outputs remain unseen.

## Saved Phase 2 work

- Opt-in stored-source Python reader for assignments, compositions and uniquely
  identifiable imported helpers, with explicit ambiguity and exclusion reasons.
- Pipeline selection/packing integration and exact line provenance under the
  frozen source/hop/token/search/time limits. Existing reader remains the default.
- Offline paired diagnostics on 14 answerable development/seen-regression cases
  plus four guards; no QA answers or fresh holdout diagnostics.
- Final development witness recall: gathered **24/30 → 27/30**, supplied
  **24/30 → 25/30**. Details with every linked witness supplied remain **85/92**.
- Final attrs witness recall: gathered and supplied **3/7 → 7/7**; all 21 atomic
  details now have linked witnesses supplied. These are source measurements,
  not covered answer details or newly adequate answers.
- Replayable buffers and aggregates in `phase-2/diagnostic-final/`; pinned query
  embeddings and index-preparation identities in `phase-2/query-vectors.json`.
- Earlier source-only diagnostics retained with their different code identities.
- Report, read reasons, examples, costs, limitations and commands in
  [PHASE-2.md](PHASE-2.md). Original Phase 1 checkpoint/docs preserved in `phase-1/`.

`checkpoint.json` contains the benchmark freeze hash, output hashes and exact
resume instruction. Retain the ignored local database/checkouts under
`.devpilot/compositional-qa-data` and `.devpilot/compositional-qa-checkouts`.
These contain the indexed source snapshots needed for offline validation.
The benchmark freeze hash remains
`532275357ec9e4c0074fb07d8f33f2edcf4f6af9d8e4eb883a3187103d131a51`.

## Verification

- Full pytest suite: **333 passed, 1 skipped**.
- `ruff check backend scripts tests`: passed.
- Formatting checks for the Phase 2 Python changes: passed.
- OpenSpec strict validation: passed.
- Frozen benchmark validation and final source-diagnostic replay: passed.
- Historical regression registration: all 12 protected input/result hashes
  unchanged, all 14 original detail mappings complete.
- Final diagnostic has 36 scheduled records, zero failed/unavailable answerable
  records, identical initial pools per pair and zero elapsed-budget exhaustions.
- Guards in this diagnostic match the live-state predicate; checked without
  producing answers. The separate fresh holdout remains closed.
- New tests cover assignment forms, ordered arguments, cross-file imports,
  shadowing/rebinding, dynamic and conditional bindings, scope captures,
  nested-hop exhaustion, source/token/search/time bounds, context exclusions,
  baseline behavior, replay arithmetic and incompatible resumes.

## Limits and remaining work

The reader remains off by default; no candidate is promoted. Development linked
detail source supply has no net gain, and Pluggy monitoring loses one detail's
complete source supply during packing. The Click UNPROCESSED assignment is
gathered but excluded from context. Other missing development ranges remain.
Offline model selection is disabled equally; no generation/audit runs occur.
The later three-repeat online quality and latency gates remain unevaluated.

Source review uses a separate model and the primary author, not an independent
human. Line presence is not proof of semantic support or runtime execution.
Python-only questions from a few repositories cannot guarantee broader adequacy.
Fresh holdout answer outputs remain unseen in this project.

Checklist and omission-review switches in `settings.json` remain declared
requirements for later phases. Phase 5 must lock one final backend and runner
hash across all QA variants and verify live model digests before generation.
Keep the holdout closed through development selection.

## Resume

In the Codex chat, send:

```text
$openspec-apply-change improve-compositional-qa-coverage
Implement Phase 3 only, continuing from evaluation/compositional-qa-cycle/checkpoint.json.
```

First validate the benchmark freeze and the saved Phase 2 artifacts. Then
implement tasks 3.1–3.4: bounded question-derived checklist items, source links
within the common context budget, draft-claim reconciliation and compatibility
tests, documentation and the next checkpoint. Evaluator labels must never enter
inference prompts. Do not begin omission repair or generate holdout answers.
