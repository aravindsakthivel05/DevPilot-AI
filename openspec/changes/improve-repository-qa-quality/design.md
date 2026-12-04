# Design

## Context

See [proposal.md](proposal.md) for the motivation and the three delta specs for required behavior. The six main specs remain the contract for snapshots, retrieval, answers, issues, suggestions, and evaluation. The October 6 report provides a historical baseline: 8/11 factually correct, 1/11 fully adequate, 37/71 required details, five unsupported claims, and 160.617-second median end-to-end latency. A named anchor reached context in 10/11 cases; this does not establish complete evidence recall. Its development and holdout answers and reviews are published, so those cases are regression/audit material, not a fresh unseen holdout. Existing labels are Codex source reviews rather than independent human judgments, and the evaluated repos are Python-only.

The current path is snapshot indexing, lexical/semantic/graph retrieval, optional model source selection, bounded follow-up reading, context construction, up to two generation attempts, claim checks and review, then answer assembly. `backend/rag/pipeline.py`, `investigation.py`, `source_selection.py`, `obligations.py`, and the evaluation runner already expose parts of this path. Preserve snapshot isolation and existing abstention behavior.

## Goals / Non-Goals

**Goals:** Make each answer failure attributable to a stage; improve detailed, conditionally correct answers using a bounded source and compute budget; measure paired quality and cost on reproducible cases; keep an unseen repository holdout until candidate lock.

**Non-Goals:** Claim semantic proof from citations or model review; infer runtime behavior that source does not establish; automatically train, switch models, expand context, or promote a candidate based on a few anecdotal successes; claim results generalize beyond evaluated languages and repositories. Issue detection and patch suggestions are outside this change.

## Decisions

### 1. Build a source-reviewed case ledger before tuning

Each case records repository URL/commit, indexed snapshot fingerprint, question, answerability, required details with condition and outcome, and minimal source ranges needed to establish each detail. Detail types include predicates, arguments forwarded, return/yield values, exceptions and chaining, caller state changes, and alternate paths. Include negative or external-state questions for abstention. Record reviewer identity/method and disagreements; a second independent source review resolves consequential labels before they become scoring truth. Store a hash of questions, labels, source revisions, and rubric. Existing October cases remain fixed regressions. Add development cases from development repositories and a new holdout from disjoint repositories. Freeze the new holdout before candidate trials and reveal its scored results only after selecting a candidate.

Alternative considered: reuse the October holdout as unseen validation. Its answers and errors are already known, so this would overstate generalization. Alternative: score only a named anchor. That misses helper and caller evidence and misdiagnoses answer omissions.

### 2. Diagnose five stages using one evidence identity ledger

Map each labelled source range to the source repository, stored file/symbol, initial retrieval candidates, sources retained by selection/follow-up reading, serialized generation context, cited claims, and review result. Record omissions and budget exclusions without treating a guessed cross-file call as fact. Classify the earliest observed failure as (a) indexing/source coverage, (b) evidence retrieval, (c) source selection/context packing, (d) generation/detail omission or wrong condition, or (e) claim review accepting or discarding a claim incorrectly. Allow multiple contributing failures per case and expose unknown attribution. An oracle-source experiment supplies reviewed required sources to the same generator under the same context budget; its improvement estimates the upstream evidence ceiling, not a deployable score.

Alternative considered: infer retrieval quality from final answer alone. The existing 10/11 anchor observation shows why source presence, use, and answer correctness must be measured separately.

### 3. Trial bounded source and answer interventions one at a time

Begin with the largest reviewed omission clusters in the October report: exact conditions, caller updates, return/filtering behavior, warning metadata, exception chaining, and callback replay. Candidate evidence changes may add targeted caller/helper reads or re-rank source roles for each question obligation. Cap additional reads, graph hops, context tokens, model calls, and wall time; retain source identity and read reason. Ambiguous dispatch remains labelled as a possible target. Compare source selection enabled/disabled and selected versus oracle source under identical downstream settings to determine whether selection helps.

If complete evidence is present but answers omit or distort details, trial an explicit detail-to-source coverage plan and narrower condition/scope review. Keep the existing supported-claim preservation and bounded retry behavior. Review should identify what its evidence cannot establish, not treat model agreement as proof. Larger context, a different model, and fine-tuning enter only as separately controlled experiments after a failure attribution suggests they could help. Fine-tuning remains gated by the existing 100 reviewed development examples across five development repositories and disjoint validation/holdout requirement.

Alternative considered: combine retrieval, prompt, reviewer, and model changes in one run. That would obscure causality and repeat the inconclusive model-comparison problem.

### 4. Score paired outcomes and predeclare a candidate gate

Use the same frozen question IDs, snapshots, embedding index, generator and reviewer digests, decoding settings, attempt limits, rubric, and environment for baseline and each single-change candidate. Preserve all scheduled repeats, failures, and unavailable runs. Compute required-evidence recall at indexed, retrieved, selected, and context stages (per item and all-required per case); covered details divided by reviewed required details; fully adequate answers only when every required detail is supported and no answer claim is unsupported or wrong; unsupported claims per reviewed claim and answers with any unsupported claim; correct abstentions and false abstentions with their respective denominators; end-to-end and per-stage p50/p95 latency and model usage. Publish case-level paired deltas and uncertainty or counts, especially for small samples. Compare answer correctness separately from adequacy.

Before the first candidate run, record a decision rule: a candidate needs a positive development paired gain in fully adequate cases and detail coverage, no increase in unsupported-claim or false-abstention counts, no loss of correct abstentions, and end-to-end median latency no more than 20% above baseline under the same run schedule. If cases are too few or noisy to resolve that rule, expand development cases or report the outcome as inconclusive; do not relax the gate after seeing results. Select the best eligible candidate, freeze its code/config/hash, then run baseline and candidate once on the new holdout with the same settings. Promote only if the holdout shows improved adequacy and detail coverage without worse unsupported-claim or abstention counts and within the latency limit; otherwise retain the baseline and report failures. A source review of any apparent gain must check exact predicates and outcomes. These are engineering decision gates, not claims of statistical certainty.

Alternative considered: rank candidates by aggregate factual correctness or retrieval recall alone. Either hides the observed omissions and wrong conditions.

### 5. User-approved diagnostic holdout after development rejection

After the scheduled development trials, no candidate passed every gate. The user explicitly approved continuing to the holdout assessment. Select `predicate-review` for this diagnostic assessment because it had the strongest development adequacy/detail result (28/43 details and 1/7 fully adequate answers), while preserving its failed development latency decision. Lock its unchanged backend, flags, model digests, case/rubric files, snapshots, and runner before generating holdout answers. Run the baseline and this candidate once each, and retain all failures. This approval changes permission to assess the candidate; it does not relax either promotion gate. The existing baseline remains selected because development failed, even if the holdout comparison improves. After scored holdout outputs are opened, these cases cannot guide tuning in this change; any later tuning cycle needs a new repository holdout.

## Risks / Trade-offs

- **Small or disputed labels** → Record provenance, double-review consequential cases, show per-repository results, and call uncertain comparisons inconclusive.
- **Evidence expansion adds noise or high latency** → Limit reads/context/calls, compare stage latency and token use, and reject a variant that violates the declared budget.
- **An oracle context leaks answer text** → Supply only pinned source ranges, never reference answers or rubric details to the generator.
- **Reviewer misses semantic errors** → Keep human source review of scored answers and do not treat `model_supported` or citation validity as correctness.
- **Repeated holdout inspection biases choices** → Freeze it before trials, evaluate only the locked candidate and baseline, and create a new repository holdout for any later tuning cycle.
- **New source trace changes response size** → Keep detailed traces in diagnostics/evaluation outputs with bounded entries; retain the existing answer and retrieval fields.

## Migration Plan

Implement diagnostics and evaluation first without changing the default answer path. Add candidate interventions behind explicit experiment settings. After paired development and fresh holdout gates pass, enable the chosen bounded behavior; retain a configuration path back to the existing pipeline and its recorded baseline. If the gate fails, leave the default behavior in place and publish the negative result.
