# Research evaluation

Keep source retrieval, factual answer support, error detection and fix quality separate. Passing API/syntax tests is not evidence of general repository understanding.

`POST /api/repositories/{id}/research-evaluate` accepts questions with reviewed expected **indexed symbol IDs**. It checks that IDs exist in the snapshot and compares lexical, semantic, graph, hybrid, no graph/semantic/lexical/structure/reranking, 1/3 hops, and alternative graph weights. The lexical baseline disables structural reranking, with `lexical_structured` reported separately. Actual ranks yield Recall, Precision, MRR, NDCG and all-required-evidence at 5/10. Semantic-only and no-lexical runs report unavailability when a complete embedding corpus cannot seed retrieval. Graph mode uses lexical seeds; hybrid can use lexical and semantic seeds; its results must be described accordingly.

`detection_metrics` measures exact type/file/line precision/recall/F1 with explicit false positives and negatives. True negatives remain unavailable without a labelled negative population; unflagged source lines are not automatically correct cases. It requires complete reviewed expected candidates; confidence is not a truth label. Static errors remain candidates even when a fixture is correctly localized. `scripts/validate_research_prototype.py` records the two intentionally labelled fixture candidates, real provider outputs, abstention, drafts and source snapshots in an isolated data directory.

Answer correctness and citation support need separate source review of each accepted claim, including owners, conditions, arguments, return expressions and call order. Do not count citation syntax as entailment. Draft quality likewise needs review of patch relevance, framework imports, expected behavior, source compatibility and useful regression assertions. Existing `learning_cases` stores pending/reviewed labels, repository development/holdout splits and reviewed targets; raw model answers are not training truth.

## Reproducible datasets

The small checked-in nine-language repository and `evaluation/implementation-2026-10-04/research-cases.json` are authored **development** fixtures. They cover parsing, a Python guard, TypeScript delegation, C++/Go lookup, static localisation and unsupported deployment state. They do not prove generalization or balanced language coverage. Prior public-repository datasets/reports remain under `evaluation/`; the Pydantic index smoke check is not a new held-out answer benchmark.

For defensible research, freeze commits and source-backed questions across languages and frameworks. Include definitions, call/dependency traces, inheritance, exceptions, configuration, tests, architectural questions and unanswerable requests. Keep entire repositories in development or holdout; tune only development examples. Use independent reviewers for held-out answers and candidate fixes. Record confidence, omissions and wrong answers, not only successful generations. No new local model fine-tuning was performed during this implementation.

## Timing

Ingestion records read/snapshot, analysis+graph, chunk/storage, embedding and total time. Retrieval records lexical, semantic, fusion/seed reranking, graph, reranking, context-record and total timings. Answer diagnostics record provider request/generation/audit durations and usage where returned, plus total response time. Token planning estimates are distinct from provider-reported usage. Small fixture gains and warm model timings should not be extrapolated to huge repositories.

## Answer evidence diagnostics

The answer's `evidence_ledger` follows each stored source ID and pinned snapshot through `indexed`, `retrieved`, `selected`, `read`, `context`, and cited claim status. `context_line_numbers` matters: a source can be present while the required line is truncated. `excluded_reason` names an observed loss such as `not_cited_in_accepted_claim`; an absent reason does not prove semantic support. The evaluation case trace maps reviewed source *ranges* onto those stages and reports the last known exclusion. Stage recall is a count of labelled ranges, not an accuracy score.

`DEVPILOT_QA_CROSSFILE_READS=1` enables the experimental `obligation_crossfile_v1` read path. Its limits are 12 total sources, two relationship hops, 6,000 estimated source tokens, two extra search calls and a cooperative 1,000 ms planning limit. It records `source_reads` with reasons, `ambiguous_identifiers` with possible source IDs, and `omissions` with budget reasons. A stored `calls` edge supports *why a file was read*; it does not establish which implementation runs at runtime. Ambiguous lexical matches stay candidate IDs rather than being promoted as proven dispatch. This flag is for controlled evaluation and is off in the default answer path.

For example, the pinned NetworkX `connected_components` candidate in `evaluation/qa-quality-2026-10-16/crossfile-networkx/results.json` records `_plain_bfs` under `ambiguous_identifiers` with two candidate IDs and a separate `source_token_budget` omission. Its ledger shows the connected-components source in context with original line numbers, while an unrelated weakly-connected source has `excluded_reason: not_cited_in_accepted_claim`. These fields are observational diagnostics; neither the model's `supported` status nor the static call relation certifies the answer.

The opt-in answer detail and conditional claim diagnostics are described in [Experimental answer quality diagnostics](qa-quality-diagnostics.md), with a source-derived response example and its verification test.

## Generated patches

The [context and patch benchmark](../evaluation/codegen-context/README.md) compares retrieval modes and source budgets on paired coding tasks. Each attempt records reviewed source-range recall before and after selection, provider token counts, and offline regression outcomes for the model-generated patch.
