# Phase 5 — Controlled development comparison

Status: running. Task 5.1 is complete; answer collection, independent source review, interaction assessment, eligibility and the final report remain pending. No candidate has qualified and the fresh holdout is closed.

## Locked protocol

`phase-5/trial-lock.json` binds the final Phase 4 backend, all three Phase 5 runner/review/summary scripts, frozen cases/settings/schedule, development/regression source/index hashes and installed model digests. All variants use the same code and question/model settings; only their frozen intervention switches differ. Ambient overrides are rejected. Backend, runner or index changes reject resumption.

The frozen counterbalanced schedule contains 216 runs: 180 new-development slots and 36 seen attrs regression slots. There are 168 answerable runs and 48 live-state guards, split across baseline, composition only, generator checklist only and review/repair only. Each question/variant has three repeats. Source recall, omissions and false rejections are separate measurements. Earlier attrs results and the new-development quality numerator remain separate.

Each scheduled ID has one durable intent before any QA work, then one sealed terminal outcome. Raw provider outcomes and generation contexts are saved incrementally. Errors/unavailability stay in the denominator. An interrupted intent is retained as an interrupted outcome on resumption; it is never silently regenerated. File locking prevents overlapping writers. Terminal seals and effective-setting checks detect changed answers or settings. Only missing scheduled IDs run. The fresh holdout schedule is not consumed.

Initial hybrid pools are captured for every variant and compared per question/repeat. Source selection and bounded reads remain real pipeline operations. The lexical cache is cleared per case. Installed model caches, availability, host architecture and CPU count are observed; the frozen order counterbalances warm-model effects. QA latency includes inference/instrumentation, not separate model preflight or later independent source judgment. Provider calls include embeddings, source selection, generation, review and failures; earlier calls can leave no repair allowance.

## Independent source judgment

After all scheduled QA outcomes exist, the pinned Gemma 3 12B model reviews final claims, individually rejected draft claims, atomic detail coverage and guard answers. It receives only saved outputs and pinned development/regression source. It is independent of the Qwen generator/auditor, but is **not human ground truth**.

Review batches contain at most eight tasks, use temperature zero, the same 8,192 context size, at most 2,048 output tokens and a total 180-second request allowance. Oversized tasks, failed calls, invalid coordinates and invalid outputs are explicit unavailable outcomes. Review attempts are persisted and not repeated to obtain preferred judgments. Every positive factual judgment requires source coordinates; detail coverage also names actual explaining final claims. Unsupported/uncertain claims cannot satisfy details. Review uncertainty and missing/unavailable reviews prevent eligibility.

Correct rejected claims are reported as false-rejection events, with separate recovery-in-final and TypeError-outcome fields. An accurate partial TypeError outcome can be supported without covering the full original compound exception detail. The original 14-detail score is reconstructed through the immutable atomic mapping; this does not rescore historical outputs.

## Gates and decision

The summary preserves scheduled denominators, per-case paired deltas, atomic/original coverage, adequacy, unsupported and uncertain claims, false rejections, abstention, executable/exact-range source recall, p50/p95 latency, provider usage and review/retry cost.

Eligibility requires the frozen development gains and at least two positive detail-and-adequacy repeats, no worse support/abstention/false-rejection counts, matching initial pools and a median latency ratio at most 1.2. Attrs additionally requires all 14 original details in both answers in at least two repeats, the original four preserved without paired losses, no unsupported claims and no false rejection of the valid TypeError outcome. Unknown claim truth blocks a positive decision. Eligible candidates are ranked by development adequacy, then atomic coverage, then lower median latency. Candidate lock includes the complete trial identity and decision/summary hashes. No qualifying candidate means no holdout answers are scheduled.

Interaction work is not scheduled yet. Any interaction must be justified by the separate intervention results and have its mechanism, exact settings and additional schedule recorded before generating additional answers. It cannot replace the single-intervention comparison or enlarge model/context budgets.

## Commands

```sh
# The lock is already prepared. Running again verifies it; it does not replace it.
.venv/bin/python -m scripts.compositional_trials prepare
.venv/bin/python -m scripts.compositional_trials run
# Only after all 216 outcomes have been saved:
.venv/bin/python -m scripts.review_compositional_trials
.venv/bin/python -m scripts.summarize_compositional_trials
```

Pre-run verification: **393 passed, 1 skipped**; lint and OpenSpec validation pass. Fifteen new tests cover schedule/role separation, immutable resumes, terminal seals, explicit interruption, ambient settings, inference isolation, scoring basis and gate arithmetic. No measured quality claim is available while collection/review is pending.
