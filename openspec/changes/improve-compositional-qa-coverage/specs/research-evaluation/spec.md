# Spec Delta

## ADDED Requirements

### Requirement: Later quality cycles distinguish seen regressions from fresh holdouts
The evaluator SHALL classify previously published or scored cases as seen regression material. New holdout repositories SHALL be disjoint from development and all previously scored repositories. Questions, atomic details, source witnesses, reviewer provenance, and decision rules SHALL be frozen before candidate answer trials, and holdout answer results SHALL remain unopened until candidate selection and lock.

#### Scenario: Previously evaluated attrs question
- **WHEN** an earlier holdout answer and its omissions have been published
- **THEN** later cycles can use the case for regression checks but cannot report it as an unseen holdout

#### Scenario: New holdout shares a repository with development
- **WHEN** the proposed split includes the same repository in development and holdout
- **THEN** the evaluator rejects the split before candidate trials

### Requirement: Detail scoring exposes atomic omissions and false rejections
The evaluator SHALL score source-reviewed atomic behavior facts and report covered details, case adequacy, incorrect or unsupported claims, supported claims rejected by review, and abstention outcomes separately. An omitted explanation SHALL not become covered from source presence alone, and an incomplete compound detail SHALL not hide loss of a correct partial claim.

#### Scenario: Correct error outcome is lost
- **WHEN** review removes a supported error-outcome claim while the answer already omitted the error-translation mechanism
- **THEN** the false rejection is reported even if the old compound detail count would be unchanged

#### Scenario: Comment omitted from a supplied excerpt
- **WHEN** every labelled executable witness is present but a comment or blank line is omitted
- **THEN** semantic witness coverage is distinguished from exact-range coverage without reporting the comment gap as a proven source-budget failure

### Requirement: Candidate promotion requires paired quality and cost evidence
The evaluator SHALL compare declared interventions on identical frozen cases, models, budgets, schedules, and review rules, preserving failures and per-case costs. It SHALL lock a development-eligible candidate before a fresh holdout assessment and promote only when both predeclared gates pass. No qualifying development candidate SHALL result in a recorded no-promotion decision with the holdout unopened.

#### Scenario: Coverage checklist reduces detail omissions but adds wrong claims
- **WHEN** a candidate increases detail coverage while violating a frozen claim-support or cost gate
- **THEN** it is not promoted and the failed checks remain in the decision record

#### Scenario: Development candidate fails to qualify
- **WHEN** all scheduled candidate comparisons fail or remain inconclusive
- **THEN** the evaluator records that result without selecting a candidate from holdout performance

### Requirement: Evaluation checkpoints preserve reproducible phase progress
Each evaluation phase SHALL save its input identities, completed work, verification outcomes, output references, unfinished work, and next resume step. Resumption SHALL reject changed frozen inputs or distinguish a new experiment rather than overwrite completed results.

#### Scenario: Work resumes after a phase checkpoint
- **WHEN** the next phase starts from a saved checkpoint
- **THEN** it verifies the referenced inputs and continues pending work without repeating completed answer trials or discarding failures
