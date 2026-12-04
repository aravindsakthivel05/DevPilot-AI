# Phase 4 — Review and one supported-omission repair

Implemented tasks 4.1–4.5. The experiment remains disabled by default. No development or holdout QA answer trials ran in this phase; no quality or promotion result is claimed.

## Behavior

`DEVPILOT_QA_OMISSION_REVIEW=1` extends the existing claim audit. It builds the bounded checklist internally from the question and supplied snapshot source even when the generator checklist switch is off. The generator request remains identical in that review-only comparison. Retrieval and generator checklist switches remain independent. Older `DEVPILOT_QA_CROSSFILE_READS`, `DEVPILOT_QA_DETAIL_PLAN`, and `DEVPILOT_QA_PREDICATE_REVIEW` must be off for this variant; incompatible combinations fail explicitly.

Python AST reading supplies up to 16 lexical exception paths from at most eight supplied sources, preserving original witness lines, try bodies, caught and raised expressions, guards and cause suppression. Nested handlers bind to their owning try, and nested function boundaries are respected. Missing or unparsable source is not reconstructed. The reviewer receives original source alongside these fallible aids. It must assess arity outcomes and other accurate partial claims without requiring a literal caught-exception identifier. Broader or wrong predicates require conflicting source coordinates; incomplete support remains uncertain. There is no deterministic keyword rule that certifies a prose claim from an exception name.

The same audit returns a bounded `source_checklist_coverage` array. Each row has `item_id`, `status` (`covered`, `missing`, `uncertain`), `claim_indices` and `basis` (`source_id`, `start_line`, `end_line`). Missing-source, truncated, ambiguous, malformed or unreviewed items cannot authorize omission repair. A missing item requires complete, owned, snapshot-bound candidates and reviewer coordinates covering the supplied witnesses. Covered items also pass the existing actual-claim reconciliation; a helper mention alone is insufficient. Model reviews and structural/lexical matching remain fallible, including possible false rejections of paraphrases.

Only eligible omissions enter the existing repair feedback, with deduplicated reasons and retained supported claims. The existing rejected-claim repair remains available. The review variant repairs over supplied evidence; it does not broaden retrieval based on generic missing-detail prose. A repair cannot replace the accepted answer if it drops a retained claim without an explicitly reviewed, source-backed correction. Selection prefers existing aspect/requirement quality, then checklist progress and approved corrections. Unresolved items remain inspectable even when the answer has valid partial claims.

## Shared resource limits

The common answer entry points now share a context-local transport ledger across retrieval embeddings, source selection, generation and audit. This policy applies equally to baseline and candidates:

- At most two generations in the existing loop; at most one accepted-answer repair. No second checklist/retry loop or additional audit stage.
- At most five actual provider requests, including failed requests, embeddings, source selection and review. Generation plus its enabled reviewer are reserved before starting an attempt. Earlier provider calls can leave insufficient room for a repair.
- A 600-second question allowance, accounting for elapsed retrieval time when an orchestrated caller supplies `start`. Each request receives at most the configured timeout, 180 seconds, and the remaining question time. The normal configured timeout can be lower (default 90 seconds); frozen comparisons set it to 180.
- Lock waiting consumes remaining time. A whole-request async timeout cancels HTTP work, including a response that keeps streaming before each per-read timeout. A synchronous caller already inside an event loop uses a worker-owned event loop. Local parsing remains cooperative; these limits do not interrupt target code because target code is never executed.
- Existing source/context/output caps remain in force. Audit prompt overflow is explicit unavailability, not permission to enlarge the context or certify the answer.

## Diagnostics and stopping

The selected answer exposes `omission_review`; each generation attempt retains its own review in `generation_diagnostics.attempts`. Items retain stable IDs, requested dimensions, snapshot witnesses, final and draft claim indices, review statuses, reasons, basis and `repair_eligible`. `semantic_support_proven` remains false. Item reasons include `reviewed_supplied_omission`, `reviewed_claim_explanation`, `no_supplied_witness`, and `unverified_or_incomplete_support`.

`generation_diagnostics.question_budget` contains actual request count, endpoints, effective timeouts, remaining time and any exhausted-budget reason. `generation_diagnostics.provider_calls` uses the transport count, including failures and selection. Generation/review usage and timing remain separately available in attempts.

Stopping reasons include `no_supported_omissions`, `missing_or_uncertain_evidence`, `no_progress`, `omission_retry_used`, `generation_limit_exhausted`, `provider_call_budget_exhausted`, and `deadline_exhausted`. Invalid outputs and provider failures keep their existing explicit attempt outcomes. `repair_warning` explains why a candidate that drops facts cannot replace the first accepted answer. A failed repair leaves the retained answer available.

## Verification and limitations

Full suite: **378 passed, 1 skipped**. The 31 added cases exercise controlled reviewer responses and fixture HTTP responses, including both transport paths, cancellation/cleanup, budget exhaustion, nested handlers, partial exception outcomes, invalid metadata, omission addition, dropped facts, no progress, provider failure, and independent/combined switches. These establish integration and bounds; fixture reviewer verdicts do not demonstrate a real model's ability to judge paraphrases or predicates.

`phase-4/examples.json` contains three reproducible synthetic source-only examples: omitted return before/after a fixture review, missing source without repair eligibility, and caught-to-raised exception structure. They contain no generated QA answers. Existing Phase 2 recall results and Phase 3 examples are preserved. Frozen inputs and the unseen holdout remain unchanged.

```sh
.venv/bin/python -m pytest -q
.venv/bin/ruff check backend scripts tests
.venv/bin/python -m scripts.validate_compositional_benchmark
.venv/bin/python -m scripts.check_source_checklist_examples
.venv/bin/python -m scripts.check_omission_review_examples
openspec validate improve-compositional-qa-coverage --strict
```

Rollback the experimental behavior with `DEVPILOT_QA_OMISSION_REVIEW=0`; separately keep `DEVPILOT_QA_SOURCE_CHECKLIST=0` and `DEVPILOT_QA_COMPOSITION_READS=0` for baseline. The common transport bounds remain shared across variants. No experiment was enabled as a default. Phase 5 must measure actual detail coverage, adequacy, unsupported claims, abstention, false rejection and latency under the frozen paired schedule before selecting a candidate. Phase 6 remains gated on that selection.
