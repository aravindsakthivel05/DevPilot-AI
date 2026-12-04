# Proposal

## Why

DevPilot's behavior is described across code, tests, research notes, and evaluation reports, but OpenSpec has no durable capabilities yet. Capture the current contracts and their limits so future changes can state precisely what they preserve or alter.

## What Changes

- Add baseline specifications for repository ingestion and immutable snapshots, source retrieval, grounded answers, static issue analysis, reviewable fix/test suggestions, and research evaluation.
- Express observable behavior and failure or unavailable states using scenarios grounded in the current implementation.
- Record established limits where they define the meaning of an output, such as static candidates versus confirmed defects and citation validity versus factual correctness.
- No application behavior, API, storage schema, dependency, or evaluation result changes are proposed.

## Capabilities

### New Capabilities

- `repository-snapshots`: Intake, bounded coverage, stored snapshots, and derived index rebuilding.
- `source-retrieval`: Lexical, optional semantic, graph and hybrid evidence retrieval with source identity and diagnostics.
- `grounded-answers`: Source-scoped answers, citations, partial results, abstention, and output confidence.
- `static-issue-analysis`: Conservative static issue candidates and their source localization.
- `reviewable-suggestions`: Evidence-scoped fix and test drafts with applicability checks and manual review status.
- `research-evaluation`: Snapshot-bound retrieval and static detection metrics, unavailable modes, and separation from answer quality review.

### Modified Capabilities

None; this is the initial OpenSpec baseline.

## Impact

Only OpenSpec planning artifacts and, after a later apply request, main OpenSpec specs are affected. The baseline is grounded in `backend/ingestion.py`, `backend/indexing.py`, `backend/rag/`, `backend/errors/`, `backend/proposals.py`, `backend/evaluation.py`, the API routes, tests, README, architecture documents, and checked-in evaluation reports. Future changes can use these capability paths as their delta-spec targets.
