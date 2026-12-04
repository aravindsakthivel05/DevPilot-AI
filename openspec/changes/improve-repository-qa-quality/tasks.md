# Tasks

## 1. Freeze reviewed cases and comparison rules

- [x] 1.1 Define the snapshot-bound case and review schema for required details, essential source ranges, answerability, and review provenance; verify validation rejects changed fingerprints, missing evidence, and invalid detail links.
- [x] 1.2 Convert the October 6 cases into fixed historical regression cases, explicitly marking the published holdout as previously seen; verify the import preserves question hashes and reviewed detail totals.
- [x] 1.3 Prepare repository-separated development cases and a new unseen holdout with independent source review of consequential labels; verify disjoint repository IDs, pinned commits/fingerprints, and frozen question/rubric hashes before candidate runs.
- [x] 1.4 Record the paired-run settings and promotion gate from `design.md` in an evaluation manifest; verify the manifest check rejects a changed model digest, snapshot, question set, rubric, or latency rule.

## 2. Measure and attribute baseline failures

- [x] 2.1 Add a bounded evidence identity trace across indexing, candidate retrieval, selection, source reads, serialized context, citations, and review; verify tests locate a required source at each stage and record known exclusion reasons.
- [x] 2.2 Implement per-case attribution for indexing, retrieval, selection/context, generation, and claim review, allowing multiple causes and unknowns; verify fixtures for an absent indexed file, missing candidate, dropped context source, omitted detail, and accepted wrong condition.
- [x] 2.3 Extend the evaluator to calculate required-evidence recall, detail coverage, fully adequate answers, unsupported claims, abstention errors, and p50/p95 stage and end-to-end latency with denominators; verify arithmetic and failed/unavailable-run handling on reviewed fixtures.
- [x] 2.4 Run and publish the paired development baseline and diagnostic ledger with its settings, source reviews, and documented limits; verify the report reproduces each aggregate from case-level results.

## 3. Improve bounded evidence gathering

- [x] 3.1 Add an experiment-only, obligation-guided cross-file read variant for caller/helper conditions and outcomes within explicit source, hop, token, call, and time budgets; verify cross-file, ambiguous-dispatch, and exhausted-budget tests preserve provenance.
- [x] 3.2 Compare baseline retrieval/context against the read variant and a source-only oracle on identical development questions and model settings; verify the report separates indexed, retrieved, selected, and context recall and includes paired latency/token changes.
- [x] 3.3 Document the read limits, trace meanings, and evidence-versus-dispatch distinction next to retrieval diagnostics; verify documented trace examples match fixture output.

## 4. Test source selection and answer detail coverage

- [x] 4.1 Add a controlled source-selection on/off experiment using the same retrieved pool, context budget, and generator settings; verify case-level reports show which required sources selection retained or dropped.
- [x] 4.2 Implement an experiment-only detail-to-source coverage plan for distinct conditions, returns, exceptions, caller updates, and alternatives; verify regression tests expose unresolved requested details without erasing supported claims.
- [x] 4.3 Strengthen claim review for predicate, subject, outcome, and scope over cited source; verify tests reject broad or wrong conditional claims and retain supported partial answers when review is inconclusive.
- [x] 4.4 Document the detail-status and claim-review diagnostics, including their fallibility; verify the API/example output identifies a missing detail and an unsupported condition.

## 5. Select and validate a candidate

- [x] 5.1 Run one-change-at-a-time paired development comparisons for eligible evidence, source-use, answer, and review variants; verify identical case/settings hashes, complete run schedules, per-case deltas, and cost reporting.
- [x] 5.2 Apply the predeclared development gate and lock the selected candidate's code/config/model hashes before holdout access; verify a machine-readable decision record names accepted, rejected, and inconclusive variants with reasons. No candidate qualified for promotion. The user subsequently approved a diagnostic holdout assessment of the unchanged predicate-review candidate; its separate assessment lock preserves the failed development gate.
- [x] 5.3 Run the locked baseline and candidate once on the new holdout, source-review apparent gains and wrong conditions, and publish adequacy, detail, unsupported-claim, abstention, and latency outcomes; verify no holdout-driven edits to the candidate or rubric. The user-approved diagnostic assessment is published in `evaluation/qa-quality-2026-10-16/holdout/REPORT.md`; neither gate is relaxed and the candidate is not promoted.
- [x] 5.4 Enable the chosen bounded variant only if both gates pass, otherwise retain the baseline; verify the default-path integration tests and the documented rollback setting reproduce the selected behavior. No candidate passed development, so the existing default remains selected.

## Workflow follow-up

- Review the completed change and archive it only after implementation and evaluation are complete.
