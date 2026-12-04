# Design

## Context

See `proposal.md` for motivation and the three delta specs for the behavior contract. The completed `improve-repository-qa-quality` implementation is the code baseline even though its change has not been archived or synced. Reconcile its additive specs before syncing this change; do not archive or rewrite the earlier evaluation as part of implementation.

The existing `obligation_reads.py` follows stored relationships and a small number of lexical candidates. It does not reliably recover the declaration that configures a composed hook. `obligations.py` builds generic question requirements and ranks up to two source pointers per item; these pointers and model-reported coverage are not established facts. `pipeline.py` already allows two generation attempts, uses reviewer feedback to gather more source, and selects repairs subject to supported-claim preservation through `claim_repair.py`. Extend these mechanisms rather than add another independent retry loop. `conditional_review.py` currently compares guard identifiers with claim words; the published attrs assessment shows a false rejection for a valid exception-translation outcome.

The prior holdout report is seen regression evidence: 4/14 details, 0/2 fully adequate answers, three required hook ranges missing from retrieval, and a correct TypeError claim withheld by predicate review. Its strict range metric also counts an omitted comment as incomplete converter context. Preserve the original rubric/results; any new witness metric must have its own version.

## Goals / Non-Goals

**Goals:** Recover all ten previously missing attrs details as a seen regression target, preserve the existing four and correct partial error explanations, and measure transfer on broader development repositories and a new holdout. Attribute failure to source gathering, supplied context, explanation, or review. Make every phase resumable and independently reviewable.

**Non-Goals:** Guarantee model correctness or real-world adequacy; execute target code; infer dynamic dispatch; tune on new holdout answers; change model family, weights, or context-window size; claim non-Python accuracy from Python cases. A model's checklist or audit verdict is a fallible diagnostic.

## Decisions

### 1. Execute one phase per user continuation

Phase 0 creates these planning artifacts only. The next apply request starts Phase 1. A request to continue starts the next unfinished phase; it does not authorize automatically running all later phases. At each boundary, save `evaluation/compositional-qa-cycle/checkpoint.json` and a short readable checkpoint with completed task IDs, file/hash references, test outcomes, limitations, pending work, and the exact resume command. Do not mark later phase tasks complete or consume holdout answers early. This follows the user's requested execution cadence.

| Phase | Work | Exit evidence |
| --- | --- | --- |
| 1 — Benchmark | New development examples, seen regressions, fresh holdout labels, frozen settings | Reviewed source witnesses, disjoint repositories, immutable manifest, no candidate answers |
| 2 — Retrieval | Assignment, composed-hook and helper evidence gathering | Provenance/budget tests and offline development evidence-recall report |
| 3 — Checklist | Requested details linked to supplied source and actual claims | Checklist schema and coverage tests, no benchmark labels in prompts |
| 4 — Review and repair | Exception-flow review and one supported-omission repair | True/false-rejection and claim-preservation tests within existing attempt limits |
| 5 — Development comparison | Separate interventions, repeats, source review, selection and lock | Paired costs/outcomes and a reproducible eligibility decision |
| 6 — Holdout and release decision | Only a qualifying locked candidate versus baseline | Frozen holdout report and promote/retain decision; no tuning from results |

Alternative considered: implement all interventions and test once. That would obscure whether retrieval, checklist generation, or repair caused a gain or regression and would ignore the requested phase checkpoints.

### 2. Freeze a broader, atomic benchmark before answer trials

Use a new evaluation directory; the earlier evaluation remains immutable. Phase 1 must prepare at least 12 answerable development questions across at least three repositories other than attrs, plus at least one explicit live-state guard per development repository. Questions must cover assignment configuration, composed hooks, helper argument/value flow, pass-through/no-op returns, alias/name mapping, exception translation, and constructor keyword expansion. Cover each pattern in at least two development repositories, using overlapping patterns within questions where appropriate. At least half the development answerable questions must require multiple source definitions, including at least four that span files.

Select fresh holdout repositories only after checking the project evaluation history. Prepare at least six answerable holdout questions across at least two repositories and one guard per holdout repository. Holdout repositories must be disjoint from development and every previously scored repository. Repository selection and exact commits are Phase 1 source-inspection decisions, not assumptions that a particular public project implements the required patterns. If a chosen project lacks a needed pattern, select another before freeze and record the reason.

Each case records pinned commit/snapshot, question, answerability, pattern tags, atomic facts, minimal source witnesses, and review provenance. Separate an error outcome, the caught trigger, translation/chaining, and constructor arguments into independently reviewable facts. Record complete minimal executable witness lines, with structural coordinates for ownership/guards; retain exact-range presence as a separate diagnostic. Missing comments/blank lines must not be presented as missing executable behavior. Keep the old schema/scorer compatible with its frozen historical inputs and assign the new representation a distinct version.

Import/reference the three published attrs questions as seen regressions. Map every one of the original ten missing detail IDs and four covered IDs to the new regression ledger, and retain a separate original-rubric score. Include the correct TypeError partial claim as a false-rejection regression. Do not retroactively replace the old 4/14 result with a new scoring scheme.

A second reviewer checks consequential labels from pinned source without candidate answers; a separate model is acceptable when independent human review is unavailable, but its method and limitations must be explicit. Adjudicate disagreements against source and leave unresolved labels out of the frozen scoring truth until resolved. Freeze question/rubric/review hashes, repository roles, model digests, candidate schedule, and gates before candidate answer trials. Only source-label validation and index readiness checks run in Phase 1; no baseline/candidate QA answers are generated.

Alternative considered: add the ten missing attrs facts directly to the generator. That would leak the answer key, leave transfer untested, and could hide the same failures on other repositories.

### 3. Read declarations and composition witnesses within existing context limits

Add a separately switchable composition-gathering variant, leaving all previously rejected experiments off unless explicitly included in a declared trial. Reuse stored files, namespace/import data, and indexed definitions. For Python, inspect bounded assignment/annotated-assignment and call expressions to locate declarations, ordered composition arguments, uniquely resolvable imported helpers, and relevant caller return/exception paths. Prefer narrow source ranges over an entire module. Keep references unresolved when rebinding, multiple candidates, unsupported syntax, or dynamic dispatch prevents establishing identity. A composition declaration does not prove a hook executed.

Freeze these starting limits in Phase 1: 12 gathered sources, two relationship hops, 6,000 estimated gathered-source tokens, two additional composition searches, and a cooperative 1,000 ms gathering deadline. Preserve the common 4,096-token generation source budget and 8,192-token model context; final source/repair caps remain common across paired variants. Record original candidates, added witness ranges, selection, serialized executable lines, exclusions, ambiguity, and time. No target code or remote repository content is fetched during an answer. Existing fixtures and new source-reviewed development witnesses establish recall changes without generating holdout answers.

Alternative considered: expand the prompt or graph globally. That adds unmeasured noise/cost and cannot distinguish declarations from runtime dispatch.

### 4. Build a checklist from the question and supplied source only

Evolve `requirements`, `detail_source_plan`, and reconciliation into a separate opt-in checklist. Derive requested alternatives and fact dimensions from the user's question, then link bounded structural witnesses from supplied source. Never read evaluator details, reference answers, or review labels at inference time. Use stable item IDs and explicit statuses such as `evidence_missing`, `explanation_missing`, `supported_model_reported`, and `support_uncertain`; record source IDs, snapshot/path/line witnesses, claim indices, and reasons.

Keep ordering, call arguments, return values, no-op paths, aliases/keyword names, and caught-versus-raised exceptions separate when requested. Require the actual draft claim to explain an item; citing a function or declaring `covered` does not suffice. Bound the plan to 24 items and two source candidates per item; expose truncation instead of implying complete coverage. Generate the checklist without an additional model call and keep its token cost within the shared context budget.

Alternative considered: rely on the existing generic condition/result prompts. The previous detail-plan trial failed to improve aggregate coverage, so the new trial must expose actual source/claim links and unresolved distinctions.

### 5. Audit omissions separately and reuse the existing bounded repair

Extend the existing review request to assess checklist coverage alongside claim support; do not add a second audit stage. Preserve individually sound claims while reporting other missing details. Replace literal guard-name requirements for Python exception translation with inspection of the enclosing try/except path and its source witnesses. A lexical mismatch alone must not establish contradiction. Equivalent wording and incomplete evidence require separate tests; a structurally unsupported claim remains uncertain rather than automatically accepted.

Feed only source-supported missing items into the existing `claim_repair.feedback` path. Use at most one retry, two total generations, at most five provider calls including source selection and review, and no extra independent checklist call. Freeze the shared question deadline at 600 seconds; cap each provider request by the remaining deadline and the existing 180-second request limit. Do not start a repair when no budget remains. Deduplicate repeated gaps and record `no_progress`, missing evidence, or exhausted-budget stopping reasons. Preserve valid accepted claims; allow corrections only through the existing explicitly source-backed revision mechanism. Unsupported or unresolved gaps remain visible after repair.

Alternative considered: retry until all model-reported items are covered. That can amplify false claims, erase sound partial answers, and violate the cost requirement.

### 6. Compare components separately before combining and opening holdout

Keep Qwen2.5-Coder 14B as generator/reviewer and Nomic embeddings, pinning the actual installed digests and all effective environment/model settings. Freeze temperature 0, source/context budgets, attempt limits, and three development repeats per case in Phase 1. This sample is engineering evidence, not proof of statistical generalization. Publish the scheduled work and costs before long model runs.

After Phase 4, use one final backend hash for baseline and all candidate runs. Baseline has prior rejected flags and new interventions off. Compare (a) composition reads only, (b) checklist only, and (c) omission/exception review plus bounded repair only. The third variant is a declared review/repair unit; its internal reviewer and retry effects must be reported separately. Checklist structural items can be built for internal review without enabling the checklist generator prompt in that trial. Counterbalance baseline/candidate run order across the three repeats to reduce systematic warm-cache advantage. Preserve failures and unavailable attempts; never rerun only poor answers and select the best. Initial hybrid retrieval must match across non-retrieval variants; compare the composition variant's common initial pool separately from additional reads. A combined candidate is allowed only after single-intervention results give a documented mechanism to test; it receives its own fixed schedule and comparison.

Development eligibility requires positive paired gains in atomic detail coverage and fully adequate answers, no increase in unsupported claims, false abstentions, or source-reviewed false rejections, no loss of correct abstentions, and answerable median latency at most 1.2 times paired baseline. Positive detail and adequacy gains must occur in at least two of the three repeat comparisons; inconsistent small gains are inconclusive. The seen attrs regression target additionally requires both source-answerable cases to satisfy all 14 original details with no unsupported claims in at least two of three scheduled repeats, preservation of the four originally covered details, and no false rejection of the correct TypeError outcome. These seen cases do not enter the new-development quality numerator. Freeze all rules before trials; do not lower them after seeing results.

Only an eligible candidate is locked with full code/config/model/runner/case/rubric hashes before Phase 6. Run baseline and locked candidate once each on all fresh holdout cases under identical settings, then source-review final claims and rejected supported claims. The holdout gate requires positive adequacy/detail gains, no worse unsupported/false-abstention/false-rejection counts, no lost correct abstentions, and median latency ratio at most 1.2. Promotion requires both gates. If none qualifies on development, record no candidate and keep the fresh holdout closed; Phase 6 records that gate outcome without inventing a candidate. An optional later diagnostic assessment requires a separate explicit instruction and cannot override promotion failures.

Alternative considered: select the fastest or highest-scoring candidate from holdout outcomes. That consumes the holdout as development data and cannot support a transfer claim.

## Risks / Trade-offs

- Small or debatable samples → Multiple development repositories, atomic source-reviewed facts, retained disagreements, repeated comparisons, and explicit limits on generalization.
- Longer local evaluation → Save/resume every case and phase; publish the fixed three-repeat schedule before model runs and retain unavailability as an outcome.
- Composition reads add irrelevant source → Bounded narrow witnesses, unchanged context budget, ambiguity labels, and independent retrieval-stage measurement.
- Checklist reports false completeness → Compare actual claim text with witnesses, keep model status fallible, and score with frozen independent case labels.
- Exception review rejects a valid paraphrase → Test supported translations as well as wrong predicates and report false rejections separately.
- Schema changes obscure earlier results → Separate new metric versions and files; preserve earlier frozen inputs and original-rubric regression scoring.
- Prior and new OpenSpec deltas overlap → Reconcile the completed earlier change's specs before syncing/archiving this change, preserving both contracts.

## Migration Plan

All candidate behavior stays opt-in through Phases 2–6. Keep existing response fields compatible and add bounded diagnostics. Enable a candidate only after both gates pass, documenting exact rollback flags and default-path checks. Failed or inconclusive outcomes retain the baseline. Archive only after review of completed work; each phase checkpoint is an intermediate stop, not completion of the entire change.
