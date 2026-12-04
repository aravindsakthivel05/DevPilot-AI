# Baseline review

The six spec paths match the six capabilities in `proposal.md`. Each was checked against its implementation, API route where applicable, nearby tests, and the relevant project documentation. `openspec validate document-current-behavior --strict` passes. `git diff --name-only` is empty; no tracked application file changed. The existing `.agents/` and `openspec/` directories remain untracked.

Corrections made during review:

- Snapshot embedding status uses the actual `not_configured` value instead of `unavailable`.
- The external-state answer guard is heuristic, so the spec describes recognized explicit wording rather than all possible live-state questions.
- Issue-based suggestion requests can return static guidance without a configured model; generated source edits and test code still require one.

Remaining documented limits:

- Snapshot coverage is bounded and cannot recover files excluded at ingestion by rebuilding indexes.
- Graph relationships and static issues are conservative source analysis, not runtime confirmation.
- Citation checks and model review do not prove answer correctness; the explicit external-state guard does not cover every paraphrase.
- Draft applicability and syntax checks do not verify behavior or test effectiveness, and the core does not apply drafts or run target tests.
- Retrieval metrics and static detection scores do not establish generated-answer or patch quality. Existing research reports use limited reviewed cases and do not establish general accuracy.
