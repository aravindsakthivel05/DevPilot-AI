# static-issue-analysis Specification

## Purpose

Static issue analysis identifies inspectable candidate problems in indexed source without executing the target repository or claiming that every candidate is a runtime defect.

## Requirements

### Requirement: Analysis reports source-linked candidates
The system SHALL report conservative static candidates with snapshot identity, issue type, file and line, severity, confidence, source evidence, candidate cause, suggested action, and test guidance.

#### Scenario: Candidate is detected
- **WHEN** a supported static rule matches indexed source
- **THEN** the candidate includes its source location and explanatory fields for manual review

### Requirement: Candidates are localized to stored structure
The system SHALL associate candidates with an enclosing indexed entity and bounded static neighbors when those relationships are available.

#### Scenario: Inspect a candidate
- **WHEN** a user inspects a detected issue
- **THEN** the response can show the enclosing source entity and established neighboring relationships without claiming runtime execution

### Requirement: Unresolved references alone are not errors
The system SHALL keep ambiguous or unresolved references distinct from confirmed static issue rules and SHALL label import cycles as informational candidates.

#### Scenario: Unknown call target
- **WHEN** an indexed call cannot be resolved to a target
- **THEN** that fact alone does not create an error candidate

#### Scenario: Import cycle
- **WHEN** established import relationships form a cycle
- **THEN** the cycle is reported as an informational candidate rather than a confirmed failure

### Requirement: Analysis does not imply execution verification
The system SHALL identify its findings as static candidates and SHALL retain the original static evidence when an optional model explanation is unavailable or fails validation.

#### Scenario: Explanation fails
- **WHEN** source-backed model explanation fails
- **THEN** the static candidate remains inspectable without a fabricated successful explanation
