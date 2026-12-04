# Spec Delta

## ADDED Requirements

### Requirement: Answer-quality cases bind reviewed details and evidence to a snapshot
The system SHALL evaluate answerable cases against reviewed required details and required source ranges or indexed identities from a pinned snapshot. Cases SHALL distinguish essential evidence from a single named anchor and record review provenance.

#### Scenario: Valid multi-file case
- **WHEN** a question needs a caller and a helper to establish its answer
- **THEN** the case labels both required evidence items and the details each supports

#### Scenario: Changed snapshot
- **WHEN** a case's source fingerprint or required evidence no longer matches the evaluated snapshot
- **THEN** evaluation rejects the case rather than silently scoring a different source version

### Requirement: Answer evaluation reports detail and claim outcomes separately
The system SHALL report required-evidence recall at retrieval and supplied-context stages, covered-detail count and rate, fully adequate answer count and rate, unsupported claim count and rate, correct and false abstentions, and end-to-end and stage latency distributions. It SHALL report denominators, missing reviews, and per-case outcomes.

#### Scenario: Anchor reached context but helper was omitted
- **WHEN** a case's named anchor is supplied but another required source is missing
- **THEN** required-evidence recall is incomplete even though anchor presence is true

#### Scenario: Partially correct answer
- **WHEN** an answer covers some required details but omits one or contains an unsupported claim
- **THEN** its covered details are counted, but it is not fully adequate

#### Scenario: Unanswerable and answerable cases
- **WHEN** evaluation includes both source-unanswerable and source-answerable questions
- **THEN** it reports correct abstentions on the former and false abstentions on the latter with separate denominators

### Requirement: Quality comparisons protect a repository-separated holdout
The system SHALL keep development and holdout repositories disjoint, freeze holdout questions and rubrics before candidate selection, and compare candidate and baseline on identical cases, snapshot versions, model settings, and review rules. A candidate SHALL be selected using development results before holdout is inspected for that candidate.

#### Scenario: Paired development comparison
- **WHEN** a retrieval, source-use, generation, or review variant is evaluated
- **THEN** the report identifies the sole intended change, paired per-case differences, settings, failures, and latency cost

#### Scenario: Holdout result is available
- **WHEN** a selected candidate is evaluated on the frozen holdout
- **THEN** its result is reported without changing that candidate or the holdout rubric in response to the result

#### Scenario: Failed or unavailable run
- **WHEN** a scheduled comparison run fails or a required model is unavailable
- **THEN** the run remains visible as failed or unavailable and is not counted as a successful answer
