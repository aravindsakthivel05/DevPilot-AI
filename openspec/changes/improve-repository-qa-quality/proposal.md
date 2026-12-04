# Proposal

## Why

The frozen October 6 evaluation found only 1/11 fully adequate answers and 37/71 required details covered, despite a named source anchor reaching context in 10/11 cases. Answer omissions, incorrect conditions, and five unsupported claims call for separate diagnosis of evidence supply, source choice, generation, and review before changing the pipeline.

## What Changes

- Establish reviewed, snapshot-bound question and detail labels with repository-separated development and frozen holdout sets; report evidence recall, answer completeness, unsupported claims, abstention, and latency with stage-level failure attribution.
- Add bounded, traceable cross-file evidence gathering and source-use experiments targeted at missing helpers, callers, conditions, return values, and state effects. Promote only variants that improve paired development results within a declared cost budget.
- Improve answer detail coverage and claim review for conditional behavior while retaining supported claims, surfacing unresolved details, and avoiding unsupported certainty.
- Compare candidates on identical questions, snapshots, model settings, and review rubrics. Lock a candidate before a one-time holdout assessment; record failures and inconclusive outcomes.
- Treat larger context, model replacement, and fine-tuning as optional controlled experiments, not presumed improvements or prerequisites.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `source-retrieval`: Expose stage-specific evidence coverage and bounded cross-file source reads with provenance and limits.
- `grounded-answers`: Require detail-aware answers and claim checks for source-backed conditions, returns, side effects, and unresolved parts.
- `research-evaluation`: Add repository-separated, reproducible answer-quality evaluation and paired promotion criteria.

## Impact

Likely implementation areas are `backend/rag/pipeline.py`, `investigation.py`, `source_selection.py`, `obligations.py`, claim review and related tests, plus evaluation datasets and runners. Existing snapshot, static-analysis, and suggestion contracts remain the baseline. This proposal changes planning artifacts only; implementation and any model change are separate work.
