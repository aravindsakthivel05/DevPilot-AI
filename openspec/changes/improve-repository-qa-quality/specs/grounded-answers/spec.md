# Spec Delta

## ADDED Requirements

### Requirement: Answers account for requested behavior details
For source-answerable questions, the system SHALL account for each requested behavior detail using a cited claim or an explicit unresolved-detail status. It SHALL preserve distinct conditions, return values, exceptions, and state effects when the question asks for them.

#### Scenario: Multiple conditional paths
- **WHEN** a question asks what happens under two distinct source conditions
- **THEN** the answer addresses each path separately or identifies the path it cannot establish

#### Scenario: Missing requested outcome
- **WHEN** cited claims explain a branch but omit a requested return value or state update
- **THEN** the omitted detail is reported as unresolved and the answer is not presented as complete

### Requirement: Claim review checks source-supported conditions and scope
The system SHALL check cited behavior claims against the available source for their stated predicate, subject, outcome, and scope, and SHALL withhold or qualify claims that its checks cannot support. The check result SHALL remain inspectable and SHALL not be described as proof of correctness.

#### Scenario: Wrong predicate
- **WHEN** a draft asserts an outcome for a broader condition than its cited source supports
- **THEN** the claim is rejected or qualified and the answer records the unsupported condition

#### Scenario: Review cannot establish a claim
- **WHEN** the available source or reviewer cannot establish a claim's condition or outcome
- **THEN** the claim is not promoted to an established repository fact and the answer reports the gap
