# Proposal

## Why

The completed QA cycle left ten required attrs details uncovered: source gathering missed composed hook declarations, while generation omitted argument, return, alias, and exception-flow details even when source was present. Its predicate guard also withheld a correct TypeError explanation, so the next cycle needs broader development examples and separate measurements of evidence supply, omissions, and false rejection.

## What Changes

- Execute six implementation phases, one per user continuation, with saved outputs, verification, and a resume checkpoint after each phase.
- Prepare source-reviewed development cases from other repositories; retain all published attrs cases as seen regressions and freeze a new repository-separated holdout before candidate answer runs.
- Add an opt-in bounded source-gathering variant for assignment declarations, composed hooks, and helper calls, preserving source identity and ambiguity.
- Replace generic source pointers in a separate experiment with a question-derived, source-linked checklist of conditions, arguments, returns, exception paths, and requested alternatives.
- Audit checklist coverage separately from claim truth and allow one source-supported omission repair within the existing two-attempt generation ceiling, preserving valid partial claims.
- Compare interventions separately using fixed models, source budgets, run schedules, and promotion rules; lock a qualifying candidate before the new holdout, and retain the baseline when gates fail.
- Report atomic detail coverage and supported claims incorrectly rejected, so a broad compound rubric cannot hide partial regressions. Do not claim completeness or factual guarantees from checklist status.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `source-retrieval`: Bound and trace declaration-to-composition-to-helper source gathering without asserting runtime execution.
- `grounded-answers`: Link requested behavior details to actual evidence and draft claims; repair supported omissions while preserving sound information and distinguishing uncertainty from contradiction.
- `research-evaluation`: Protect fresh holdout repositories, score atomic omissions and false rejections, and record reproducible phase checkpoints and paired intervention results.

## Impact

Affected areas include `backend/rag/investigation.py`, `obligation_reads.py`, `obligations.py`, `conditional_review.py`, `claim_repair.py`, `pipeline.py`, `backend/providers.py`, `backend/claim_audit.py`, existing QA case/trace/metric modules, evaluation scripts, tests, and documentation. Reuse the prior implementation and its published diagnostic reports; the previous completed OpenSpec change remains separate and must be reconciled when syncing specs. Initial scope is Python source behavior, not runtime execution, other-language accuracy claims, model replacement, or fine-tuning. This proposal creates planning artifacts only.
