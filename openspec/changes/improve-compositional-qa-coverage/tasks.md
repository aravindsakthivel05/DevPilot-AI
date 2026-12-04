# Tasks

Execution rule: implement one numbered phase per user continuation, save its checkpoint, and stop at that phase boundary. Phase 0 is the completed plan. The first apply request executes Phase 1 only. See `design.md` for minimum case counts, resource limits, fixed run schedule, and gates.

## 1. Phase 1 — Freeze the benchmark

- [x] 1.1 Add a versioned atomic-detail and executable-witness case representation while preserving the earlier frozen schema/scorer; verify fixtures reject stale snapshots, absent executable witnesses, duplicate facts, and invalid links, and distinguish comment-only gaps from missing executable source.
- [x] 1.2 Register the three published attrs cases as seen regressions and map all ten missing and four covered original detail IDs to the new ledger, including the correct TypeError partial-claim regression; verify complete mappings and unchanged hashes for the old cases, rubric, and results.
- [x] 1.3 Select and pin at least three development repositories other than attrs, author at least 12 answerable cases and one live-state guard per repository, and publish the seven-pattern coverage matrix; verify every pattern appears in two repositories, at least half the answerable cases need multiple definitions, and at least four span files.
- [x] 1.4 Select and pin at least two fresh holdout repositories, author at least six answerable cases and one live-state guard per repository, and index isolated snapshots; verify separation from development and all previously scored repositories using a recorded project-history inventory, with no generated holdout answers.
- [x] 1.5 Obtain a separate source-only review of consequential development/holdout labels, adjudicate disagreements, and freeze cases, witnesses, review provenance, model digests, effective settings, three-repeat schedule, and gates; verify changed hashes/settings/roles are rejected and no baseline or candidate QA answer trials have run.
- [x] 1.6 Document dataset counts, pattern coverage, review limitations, validation commands, planned evaluation cost, and Phase 1 outputs; verify the commands run and save a checkpoint identifying Phase 2 as the next unfinished phase.

## 2. Phase 2 — Improve bounded evidence gathering

- [x] 2.1 Add an opt-in composition reader for Python assignment declarations, ordered composition arguments, and uniquely resolvable imported helpers using stored snapshot source; verify ordinary/annotated assignments, shadowed imports, rebinding, dynamic dispatch, and nested compositions preserve exact provenance or explicit ambiguity without target-code execution.
- [x] 2.2 Integrate the reader with evidence selection, packing, and identity traces under the frozen source/hop/token/search/time limits; verify exhaustion fixtures, gathered-versus-supplied distinctions, unchanged shared context budget, and baseline behavior with the switch off.
- [x] 2.3 Run an offline paired source-recall diagnostic on frozen development cases and seen regressions, separating declarations, helpers, executable witnesses, exact ranges, context exclusions, and added-source cost; verify every aggregate reproduces from stored traces without holdout answer generation.
- [x] 2.4 Document the experiment setting, read reasons, declaration-versus-execution limits, and observed recall outcomes; verify trace examples match the implementation and save the Phase 2 checkpoint before checklist work begins.

## 3. Phase 3 — Build the source-linked checklist

- [x] 3.1 Extend question requirements into bounded checklist items for requested conditions, arguments, returns, no-op paths, aliases/keywords, and caught/raised exceptions; verify stable IDs, separate alternatives, at most 24 items/two source candidates per item, and explicit missing-source/truncation states.
- [x] 3.2 Link checklist items to actual supplied snapshot witnesses and integrate them behind a separate generator setting within the common context budget; verify no evaluation files or answer keys are read at inference time, no extra model call is added, and the disabled setting reproduces the baseline request.
- [x] 3.3 Reconcile checklist coverage against actual draft claims and source references, preserving distinct missing-evidence, omitted-explanation, supported-model-reported, and uncertain states; verify a helper citation alone cannot cover its arguments/return and an unsupported claim cannot satisfy an item.
- [x] 3.4 Document the checklist response shape and fallibility with examples of an omitted return and an unresolved alternative; verify examples and compatibility tests, then save the Phase 3 checkpoint before review changes begin.

## 4. Phase 4 — Review and repair supported omissions

- [x] 4.1 Add source-structural handling of Python exception translation in the opt-in review variant, separating accurate paraphrases from broad or wrong predicates; verify caught/raised exception paths, valid partial error outcomes, missing surrounding evidence, nested handlers, and false-rejection regressions without keyword-only support decisions.
- [x] 4.2 Extend the existing audit/repair feedback to target source-supported checklist omissions and retain sound accepted claims; verify a repair adds requested details, unresolved source does not trigger guessing, and dropped facts require an approved source-backed correction before replacing the retained answer.
- [x] 4.3 Enforce one omission retry within two total generations, five total provider calls, the shared 600-second deadline and remaining per-request timeout, with deduplicated gap/no-progress stopping; verify injected-clock/provider fixtures hit each bound without adding a second retry loop.
- [x] 4.4 Exercise the combined pipeline under independent retrieval, checklist, and review/repair switches with the older rejected experiments disabled; verify supported partial claims survive, counters include selection/review calls, invalid outputs and provider failures remain explicit, and default-path integration checks pass.
- [x] 4.5 Document review reasons, false-rejection limits, retry selection, stopping reasons, and rollback settings; verify response examples and save the Phase 4 checkpoint before long model comparisons begin.

## 5. Phase 5 — Compare development variants and lock a candidate

- [x] 5.1 Implement the frozen three-repeat paired schedule with counterbalanced order, complete effective-setting capture, per-case saves, and safe resumption; verify baseline/all single-intervention runs use the same final backend/model/case/rubric hashes, and reject incompatible resumes before any holdout answer run.
- [ ] 5.2 Run baseline and the three declared single-intervention candidates on frozen new development cases and seen attrs regressions; source-review final and rejected claims and publish atomic/original-rubric coverage, adequacy, false rejections, abstention, evidence stages, p50/p95 latency, and usage; verify complete scheduled denominators and case-level paired deltas, retaining failed/unavailable runs.
- [ ] 5.3 Determine whether the separate intervention results justify an interaction trial; if so, record its mechanism and fixed schedule before running/reviewing it, otherwise record it as not scheduled; verify the interaction cannot substitute for the single-intervention comparisons or introduce a new model/context budget.
- [ ] 5.4 Apply the frozen development, repeat-consistency, cost, and seen-regression gates; lock a qualifying candidate's code/config/model/runner/input hashes or record no eligible candidate; verify machine-readable decisions reproduce all checks, preserve the ten-detail recovery/four-detail retention target, and do not inspect fresh holdout answers.
- [ ] 5.5 Publish the development decision, remaining uncertainty, accepted/rejected/inconclusive variants, and exact lock or unopened-holdout state; verify report arithmetic and save the Phase 5 checkpoint identifying the permitted Phase 6 branch.

## 6. Phase 6 — Assess the fresh holdout and decide promotion

- [ ] 6.1 Validate the Phase 5 eligibility decision, candidate lock, fresh holdout identity, and settings before scheduling answers; verify changed inputs abort and a no-candidate decision records the holdout as unopened/not scheduled rather than bypassing the gate.
- [ ] 6.2 If an eligible candidate exists, run the locked baseline and candidate once each on every frozen fresh holdout case, source-review outputs and rejected supported claims, and publish paired quality/evidence/cost results without candidate or rubric edits; otherwise publish the gated-not-run outcome and verify no holdout answer results were created.
- [ ] 6.3 Apply both predeclared promotion gates and enable only a passing bounded candidate, otherwise retain the baseline; verify the machine-readable final decision, default-path integration, exact rollback settings, and absence of holdout-driven tuning.
- [ ] 6.4 Publish the final report with original/atomic regression scores, generalization limits, model-review provenance, failed/unavailable outcomes, and the holdout's seen/unopened status; verify reproducible aggregates, relevant tests/lint/OpenSpec validation, and save the final checkpoint.

## Workflow follow-up

- Review the completed earlier `improve-repository-qa-quality` change and reconcile its additive specs before syncing this change's overlapping capabilities.
- Review all completed implementation and evaluation artifacts before archiving this change.
