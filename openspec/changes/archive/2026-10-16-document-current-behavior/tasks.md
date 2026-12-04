# Tasks

## 1. Snapshot and retrieval baseline

- [x] 1.1 Review `repository-snapshots/spec.md` against `backend/ingestion.py`, `backend/indexing.py`, coverage/snapshot API routes, and snapshot tests; correct any inaccurate scenario and verify the file matches observed behavior.
- [x] 1.2 Review `source-retrieval/spec.md` against `backend/rag/`, retrieval API routes, `docs/custom-rag.md`, and retrieval tests; correct any inaccurate mode, fallback, or trace scenario and verify the file matches observed behavior.

## 2. Answer and analysis baseline

- [x] 2.1 Review `grounded-answers/spec.md` against the answer pipeline, citation and abstention tests, and `docs/requirement-answers.md`; correct any unsupported claim and verify the file distinguishes implemented checks from factual proof.
- [x] 2.2 Review `static-issue-analysis/spec.md` against `backend/errors/`, issue API routes, and static-analysis tests; correct any unsupported candidate or localization claim and verify that findings remain labelled as candidates.

## 3. Draft and evaluation baseline

- [x] 3.1 Review `reviewable-suggestions/spec.md` against `backend/proposals.py`, suggestion routes, tests, and `docs/error-analysis.md`; correct any inaccurate validation claim and verify that drafts remain unverified and unapplied.
- [x] 3.2 Review `research-evaluation/spec.md` against `backend/evaluation.py`, evaluation routes, tests, and `docs/research-evaluation.md`; correct any inaccurate metric or availability claim and verify answer quality remains separate from retrieval scores.

## 4. Integration check

- [x] 4.1 Verify that the six spec paths match the proposal, no application files changed, and `openspec validate document-current-behavior --strict` passes; record any remaining documented limitations in the change review.

## Workflow follow-up

- After the tasks are completed and reviewed, archive the change to create the six main capability specs.
- Verify `openspec list --specs` includes all six capabilities after archive.
