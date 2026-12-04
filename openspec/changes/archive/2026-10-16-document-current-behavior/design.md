# Design

## Context

See `proposal.md` for motivation. This change crosses ingestion, RAG, static analysis, draft generation, and evaluation, but changes only OpenSpec artifacts. Existing code, tests, and documentation provide the evidence for the six capability deltas in `specs/`.

## Goals / Non-Goals

**Goals:**
- Give each durable, user-visible behavior a cohesive capability owner and testable scenarios.
- Tie requirements to observed behavior, including unavailable and failure states.
- Preserve the meaning of safety and quality labels: a stored snapshot is not live state; a static candidate is not a confirmed defect; a valid citation or model verdict is not independent correctness proof.

**Non-Goals:**
- Change code, APIs, storage, models, retrieval weights, or evaluation data.
- Make current benchmark scores, timings, or specific implementation limits into permanent product targets.
- Claim equal analysis or answer quality across supported languages.

## Decisions

### Separate six capability contracts

Use the six paths in `proposal.md` to match distinct observable flows and their existing ownership: ingestion/indexing, retrieval, answer generation, issue analysis, suggestions, and evaluation. A single project-wide spec would make later deltas hard to review. Splitting every implementation module into a spec would expose internal boundaries that users do not rely on.

### Specify observable results and epistemic limits

The scenarios describe accepted inputs, source identities, output fields or meanings, and error or unavailable outcomes. Internals such as SQLite, Tree-sitter, ranking weights, and model prompts remain implementation details. The important limits appear in requirements when omitting them would misrepresent what a result proves.

### Treat research measurements as evidence, not contract values

The checked-in October 2026 evaluation records incomplete answer quality and significant latency, but those numbers depend on a small question set, model, and hardware. The evaluation capability requires explicit labels, snapshot identity, honest unavailability, and separate source review; future quality improvements can set targets in their own changes.

## Risks / Trade-offs

- **Baseline spec overstates behavior** → Cross-check each scenario against the cited implementation, tests, and docs during apply before archiving.
- **Spec freezes an incidental implementation detail** → Keep algorithm, storage, thresholds, and module names out of requirements unless externally observable behavior depends on them.
- **Quality wording is mistaken for proof of correctness** → Retain explicit distinctions between source provenance, automated validation, execution checks, and independent review.

## Migration Plan

No runtime or data migration is needed. After review and validation, archive this change to create the six main capability specs. If a baseline statement proves inaccurate, correct its delta before archiving rather than changing application code to fit the document.
