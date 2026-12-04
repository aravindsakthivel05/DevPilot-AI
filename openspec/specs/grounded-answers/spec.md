# grounded-answers Specification

## Purpose

Grounded answers use evidence from a stored repository snapshot to respond to questions while showing citations, uncertainty, and missing information.

## Requirements

### Requirement: Answers identify their evidence and snapshot
The system SHALL return the source evidence, original source locations, snapshot identity, and citation information used for an answer.

#### Scenario: Source-backed answer
- **WHEN** an answer is generated from retrieved repository evidence
- **THEN** the response includes the accepted answer, evidence locations, citation data, and the repository snapshot fingerprint

### Requirement: Unsupported content is not presented as established fact
The system SHALL validate generated citation identities and source ranges, report unsupported or missing details, and present an insufficient or partial result when the implemented checks cannot support a full answer.

#### Scenario: Claim fails source validation
- **WHEN** a generated claim cites an unknown source or invalid source coordinates
- **THEN** the claim is not presented as a supported repository fact and the response records the gap or failure

#### Scenario: Some requested details are missing
- **WHEN** the answer includes supported claims but leaves requested aspects unresolved
- **THEN** the response can retain those supported claims while identifying missing information and partial confidence

### Requirement: Explicit external-state questions abstain
The system SHALL decline to infer live, private, or future state from an immutable source snapshot when its explicit external-state wording is recognized by the current guard.

#### Scenario: Live deployment question
- **WHEN** a question asks for a recognized explicit external value such as the current secret in the user's running deployment
- **THEN** the system abstains without model generation and explains that indexed source cannot establish that value

### Requirement: Confidence labels retain their limited meaning
The system SHALL distinguish model-supported, partial, and insufficient outputs without representing citation formatting or model review as independent proof of factual correctness.

#### Scenario: Model-supported answer
- **WHEN** generated claims pass the implemented checks
- **THEN** the response may label them `model_supported` while retaining evidence and diagnostics for review
