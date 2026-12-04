# Phase 3 — source-linked checklist

Implemented tasks 3.1–3.4 of `improve-compositional-qa-coverage`.
The checklist is **off by default**. This phase adds deterministic source
inspection, prompt guidance and coverage diagnostics. It does not establish an
answer-accuracy gain, add omission repair, or generate fresh holdout answers.

## Implementation and limits

`backend/rag/source_checklist.py` derives inspection items from the user's
question and supplied source only. It does not open files, query repositories,
load evaluation rubrics, or call a provider. IDs depend on normalized question,
aspect, dimension and alternative; source ranking does not change them.

Requested dimensions include conditions, arguments, returns, no-op paths,
aliases, keywords, caught exceptions, raised exceptions, chaining and order.
Explicit alternatives such as `RuntimeError versus ValueError` have separate
items. Alternatives without a structural match remain unresolved.

- At most **24 items** and **two source candidates per item**.
- The compact prompt plan is capped at **1,024 estimated tokens**. Item and
  candidate omissions are explicit; a truncated plan does not imply completeness.
- Each full source link records source/citation identity, snapshot, path,
  qualified owner, original witness lines, guards and a numbered-line hash.
- Only supplied lines are parsed. Missing guard context, missing ownership,
  unsupported literal checks and absent snapshot provenance prevent a positive
  coverage result. Nested-function returns retain their own owner.
- Source-input and excerpt truncation are reported separately. An
  omitted comment with `executable_complete=true` does not by itself imply a
  missing executable witness.

Source candidates describe syntax to inspect. An assignment is not automatically
an alias, a simple return is not automatically an input-preserving no-op, and a
declared call is not proof of runtime execution.

## Generator integration

Set `DEVPILOT_QA_SOURCE_CHECKLIST=1` before starting the backend to experiment.
Unset it or set it to `0` to restore the baseline request. The switch is separate
from composition retrieval and omission review. Combining it with the old
`DEVPILOT_QA_DETAIL_PLAN` is rejected as an undeclared experiment.

The existing generator request includes a compact `source_checklist`, an
instruction to explain each requested dimension, and the output schema field:

```json
{
  "source_checklist_coverage": [
    {"item_id": "sc.<stable-id>", "status": "covered", "claim_indices": [0]}
  ]
}
```

The model may report `covered`, `missing` or `uncertain`. Indices refer to its
original draft. No extra generator or reviewer call is added, and the existing
output-token allowance is unchanged. Generation packing charges the checklist
and instruction alongside source and behavior tables within the common
**4,096-token source budget**. It also checks actual serialized prompt estimates
against the existing **8,192-token context**. Plans are rebuilt after trimming,
so removed source cannot remain as a checklist witness. If even the primary
source cannot fit, packing returns no source instead of exceeding the budget.

The disabled setting reproduces the prior payload/schema. Existing claims,
citations, review and repair rules remain in force. New checklist diagnostics
do not remove accepted claims or start omission retries; those changes belong
to Phase 4.

## Answer diagnostics

Eligible answer responses and selected-attempt generation metrics expose
`source_checklist`. The final result uses the selected attempt's report, not a
discarded draft. Existing live-state guard exits retain their early abstention.

Each item includes:

```text
id, aspect_id, dimension, requested_detail, alternative
source_candidates: [{source_id, source_identity, snapshot, path, qualified,
                    witness_lines, statement_lines, witness_sha256,
                    expression, guards, structural/uncertainty flags}]
omitted_source_candidates
status, reason, claim_indices, draft_claim_indices
semantic_support_proven: false
```

| Status | Meaning |
| --- | --- |
| `evidence_missing` | No matching structural witness is available in the supplied source. |
| `explanation_missing` | A requested dimension or linked source path is not explained by the referenced supported claims. |
| `supported_model_reported` | The model reports coverage and supported claim text, original citations, operands/literals and every retained candidate pass conservative checks. |
| `support_uncertain` | Coverage is absent, malformed, rejected, ambiguous, incomplete or cannot be confirmed by those checks. |

`claim_indices` reference final supported claims corresponding to the model's
draft references; `draft_claim_indices` preserve its original indices. Audit
coalescing cannot redirect an index to another claim. Invalid or duplicate
coverage references are reported in `coverage_errors` and cannot fabricate a
positive result. Unsupported claims cannot satisfy items.

Mentioning a helper or citing its declaration does not explain its arguments or
return. With multiple retained return paths, explaining one cannot satisfy the
whole item. Unknown alternatives remain uncertain even if the model says covered.

**These are fallible diagnostics.** Parsing, question interpretation and lexical
matching can miss valid paraphrases or fail to detect a wrong explanation.
`supported_model_reported` is not semantic entailment, exhaustive path analysis,
an independent review, or a correctness guarantee. `evidence_missing` does not
prove the behavior is absent from the repository. Every report retains
`semantic_support_proven=false`.

## Reproducible synthetic examples

`phase-3/examples.json` contains fixture claims, not generated model answers.
The fixture source is:

```python
def helper(value):  # original line 10
    return value   # original line 11
```

1. **Omitted return:** asked what helper returns, the draft only says
   “helper is defined.” Even with a covered label and valid declaration citation,
   the return item is `explanation_missing`.
2. **Unresolved alternatives:** asked about absent versus present, the draft says
   “helper returns value.” The snippet does not define those alternatives;
   the return items remain `support_uncertain`.
3. **Reported return:** “helper returns value.” with the line-11 citation and
   matching model reference yields `supported_model_reported`, while semantic
   support remains explicitly unproven.

Reproduce the exact saved examples without models:

```sh
.venv/bin/python -m scripts.check_source_checklist_examples
```

## Verification and checkpoint

```sh
.venv/bin/python -m scripts.validate_compositional_benchmark
.venv/bin/python -m scripts.check_source_checklist_examples
.venv/bin/python -m pytest -q
.venv/bin/ruff check backend scripts tests
openspec validate improve-compositional-qa-coverage --strict
```

Tests cover stable IDs and alternatives; item/candidate/prompt caps; original
snapshot/line links; payload compatibility; one-call generation; shared packing
budgets; absent operands and return values; literal mismatches; missing guards;
nested owners; unsupported claims; malformed references and final-index mapping.

Phase 2 outputs remain unchanged and its checkpoint is archived under
`phase-2/checkpoint/`. Its diagnostic runner intentionally rejects resumption
with the changed Phase 3 backend; do not overwrite it or rerun earlier trials.
The original benchmark freeze and historical rubric/results remain unchanged.
No answer-quality trials ran in Phase 3, and fresh holdout answers remain closed.
See `CHECKPOINT.md` for verification counts and the Phase 4 resume instruction.
