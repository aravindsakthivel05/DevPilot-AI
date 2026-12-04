# Phase 2 — bounded composition evidence gathering

Implemented tasks 2.1–2.4 for `improve-compositional-qa-coverage`. The reader is
experimental and **off by default**. No QA answers or fresh holdout diagnostics
were generated. The original benchmark and historical attrs results are unchanged.

## Implementation

`backend/rag/composition_reads.py` reads Python ASTs from the indexed `files`
table. It never imports or executes repository code and never fetches source
from a checkout, remote repository or evaluator at answer time.

- Reads ordinary and annotated assignments, including question-named assignments
  missed by ranked symbol retrieval, from already-loaded snapshot files.
- Records composed-call argument positions, keyword expressions and source lines.
  Follows uniquely identifiable local definitions, absolute/relative imports,
  aliases and explicit class members. Nested assignments consume relationship hops.
- Leaves parameter dispatch, rebinding, conditional bindings, wildcard imports,
  ambiguous module paths, attribute mutation, unresolved imports, dynamic
  expressions and unsupported lambda scopes uncertain. Pattern captures and
  exception-group branches also preserve binding uncertainty.
- Gives every read its snapshot, path, original range, reason and traversal.
  A missing symbol-index entry gets a deterministic `composition:` source ID
  tied to the repository and exact stored-file range.
- Distinguishes declaration references from runtime execution. Ordered arguments
  describe the call expression; caller/control-flow evidence is still needed
  to explain execution order, conditions and results.

`pipeline.read_selected_evidence` shares this stage with source-only diagnostics.
In an answer it runs after the existing source selector. AST reads retain their
stored ranges during packing, with requested assignment declarations and added
dependencies considered before unrelated sources. `evidence_ledger.py` records
composition relationships and exact gathered/supplied line mappings.

### Experiment and limits

Set `DEVPILOT_QA_COMPOSITION_READS=1` before starting the backend to experiment.
Unset it or set it to `0` to use the existing reader. The disabled path retains
the original reader and its arguments. Enabling both this switch and the older
`DEVPILOT_QA_CROSSFILE_READS` is rejected as an undeclared combination. Checklist,
predicate and omission-review switches remain off.

| Bound | Value |
| --- | ---: |
| Gathered sources, including initial reads | 12 |
| Relationship hops | 2 |
| Estimated gathered-source tokens | 6,000 |
| Additional ranked lexical searches | 2 |
| Cooperative gathering deadline | 1,000 ms |
| Generation sources | Existing cap of 8 |
| Generation source budget | Existing 4,096 tokens |
| Model context | Existing 8,192 tokens |

Additional work guards limit parsed files to 16, each parsed file to 500,000
bytes, and binding-resolution work to 256 attempts before stopping. Diagnostic
rows are bounded and omitted-row counts remain visible. The deadline is checked
around work; a single DB query, parse or search is not forcibly preempted.
Excluded reads identify source-count, token, hop, elapsed-work or parser limits.
Gathering a range never implies it fits in the final generation request.

## Offline comparison

Authoritative files:

- `phase-2/diagnostic-final/source-recall.json`: exact stage buffers, read reasons,
  ambiguity/exclusion records, timings, initial retrieval traces and input/code hashes.
- `phase-2/diagnostic-final/summary.json`: aggregates replayed from those buffers.
- `phase-2/query-vectors.json`: pinned Nomic query embeddings and index preparation.

The final comparison includes 12 answerable development questions, two answerable
attrs regressions and four guard questions, each checked under baseline and
composition settings: 36 source-only records. Every answerable record completed;
there were no failed/unavailable records. Guards check the existing live-state
predicate without producing answers. No holdout questions enter the diagnostic.

Both variants use byte-identical initial hybrid source pools, limit 8/hops 2,
cached embeddings from the frozen Nomic digest and the same source/context caps.
The existing dense indexes used an empty revision identifier; preparation rebuilt
the four development/regression indexes under the frozen explicit digest before
comparison. Source commits/fingerprints, cases, rubrics and the two holdout
indexes were not changed. Preparation made embedding requests only.

**Offline limitation:** model source selection is disabled equally for both
variants, and the full initial pool is retained. Generation and claim review are
not invoked. HTTP and provider requests are blocked during the diagnostic;
query vectors are cached. This isolates source gathering and packing but does
not reproduce online model selection or establish an answer-quality gate.

### Required source witnesses

An executable witness counts only when its exact stored source text appears at
the original line number. Truncated last lines and forged mappings do not count.
Presence can be combined across ranges from the same snapshot. Comments and
blank lines affect exact-range scores separately.

| Metric | Development baseline | Development composition | Attrs baseline | Attrs composition |
| --- | ---: | ---: | ---: | ---: |
| Initial required witnesses retrieved | 23/30 | 23/30 | 4/7 | 4/7 |
| Required witnesses gathered | 24/30 | 27/30 | 3/7 | 7/7 |
| Required witnesses supplied | 24/30 | 25/30 | 3/7 | 7/7 |
| Exact required ranges supplied | 8/30 | 9/30 | 3/7 | 4/7 |
| Details with all linked witnesses supplied | 85/92 | 85/92 | 10/21 | 21/21 |

The last row measures **source supply, not covered answer details**. Every
`answer_detail_covered` field remains null. The original attrs 4/14 detail score
and 0/2 adequate-answer result remain the published historical scores; they have
not been replaced by these source measurements.

Development composition gathers two required declarations and 25 required
definition ranges; only one declaration and 24 definition ranges survive
packing. Attrs composition gathers and supplies its one required declaration
and six definition ranges. A definition range is source evidence, not a claim
that the corresponding helper was dispatched at runtime.

### Improvements and remaining losses

- **Attrs default hooks:** baseline supplies none of its four required ranges;
  composition supplies all four. Both variants supply all three evolve ranges.
- **Werkzeug converter arguments:** the literal-constant assignment is recovered
  and supplied, increasing the case's linked-detail source supply from 6/7 to 7/7.
- **Click UNPROCESSED:** its assignment is gathered but excluded during packing;
  the case remains at 5/6 linked details with full source supply.
- **Pluggy monitoring:** all three ranges are gathered, but `Result.get_result`
  is incomplete in context. Linked-detail source supply falls from 6/7 to 5/7.
- **Still missing:** Click command callback storage and Werkzeug converter-map
  defaults/initialization are not fully gathered. No broader accuracy claim is made.

The net development linked-detail source count is unchanged. The reader is not
promoted; the online quality, false-claim, abstention and latency gates have not
been assessed. Future phases must retain these case-level losses in their reports.

### Added-source cost

Counts below are summed across answerable cases, not per-request budget changes.
Tokens are the existing byte-based planning estimate, not measured model tokens.

| Cost | Development baseline | Development composition | Attrs baseline | Attrs composition |
| --- | ---: | ---: | ---: | ---: |
| Gathered source tokens | 22,588 | 37,266 | 9,187 | 11,863 |
| Added ranges beyond initial retrieval | 28 | 35 | 8 | 8 |
| Tokens in those added ranges | 4,831 | 8,087 | 3,126 | 492 |
| Added declarations / definitions | 0 / 27 | 13 / 22 | 0 / 8 | 4 / 4 |

One development baseline addition has another source kind. Declared definitions
include classes and callable definitions, so these counts are not a count of
proven helper executions. Full stored definitions can be larger than the initial
retrieval snippets, explaining why total gathered cost differs from added-range cost.
Every composition request stayed within 12 sources and 6,000 gathered tokens;
none exhausted the elapsed-work bound. Gathered costs include reads that packing
did not use. Excluded candidates are recorded separately and are not counted as
gathered tokens.

Single-pass read timings are saved for diagnosis. They exclude generation and
use baseline-then-composition ordering, so cache effects prevent interpreting
them as an end-to-end latency improvement. Phase 5 still requires the frozen
three-repeat counterbalanced QA schedule.

## Trace example

For `attrs-default-setattr-hooks`, the composition trace reads:

1. `src/attr/_make.py:57` — exact question-named `_DEFAULT_ON_SETATTR` assignment.
2. `src/attr/setters.py:11–29` — the `pipe` definition referenced by that declaration.
3. `src/attr/setters.py:41–56` — the referenced `validate` definition.
4. `src/attr/setters.py:59–76` — the `convert` definition already among initial sources.

All four labelled executable witness sets appear in the serialized generation
context. Their `runtime_execution_proven` values remain false. The trace also
records five token-budget exclusions; it does not pretend every discovered
candidate was supplied. Source-line mappings retain gaps where docstrings or
comments were omitted.

## Development history and reproducibility

Earlier source-only diagnostics are retained as `phase-2/diagnostic/`,
`diagnostic-v2/` and `diagnostic-before-scope-review/`. They expose the initial
missed-assignment lookup, the exact-lookup refinement, cost-accounting correction
and final scope review. Their code identities differ; they are not resumable as
the final experiment and must not be pooled with it. Questions, labels, model
digests and budgets stayed frozen; no holdout output was generated or used.

From the project root, retaining the local database and cached vectors:

```sh
.venv/bin/python -m scripts.validate_compositional_benchmark
.venv/bin/python -m scripts.diagnose_composition_recall --verify
.venv/bin/python -m pytest -q
.venv/bin/ruff check backend scripts tests
openspec validate improve-compositional-qa-coverage --strict
```

The verify command re-scores exact saved buffers against stored source, checks
the per-case cost arithmetic and recomputes every summary aggregate without
retrieval or a provider. It rejects changed code, models, cases, settings,
query-vector hashes or dense-index identities before resuming the final run.
Run `--prepare-vectors` only when deliberately preparing a new diagnostic; it
changes the preparation artifact and therefore invalidates an existing run lock.

Verification: **333 tests passed, one skipped**; lint and OpenSpec strict validation
passed; the benchmark freeze and all protected historical hashes still verify.
The Phase 1 checkpoint is preserved under `phase-1/`. See `CHECKPOINT.md` for the
Phase 2 stop and the Phase 3 resume instruction. No checklist or omission-repair
implementation begins in this phase.
