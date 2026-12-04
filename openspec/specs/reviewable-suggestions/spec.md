# reviewable-suggestions Specification

## Purpose

Reviewable suggestions provide proposed source edits and regression tests tied to indexed evidence while keeping the reviewer responsible for judging and applying them.

## Requirements

### Requirement: Suggestions use indexed evidence
The system SHALL require relevant indexed source evidence and a configured chat model before producing model-authored source edits or test code. An issue-based request without a model SHALL return static guidance without a patch or generated test source.

#### Scenario: No matching evidence
- **WHEN** a suggestion request has no matching source evidence
- **THEN** the system reports that a draft cannot be generated from the request

#### Scenario: Issue guidance without a model
- **WHEN** a user requests a suggestion for an existing static issue without a configured chat model
- **THEN** the system returns unverified guidance with no generated patch or test source

### Requirement: Draft edits are constrained to the snapshot
The system SHALL accept only safe paths and indexed-file edits whose old text matches the stored snapshot, and SHALL check that a generated patch can apply to that snapshot without applying it.

#### Scenario: Patch has an unsafe or mismatched edit
- **WHEN** a model draft targets an unsafe path or old text that does not uniquely match the indexed file
- **THEN** the draft is rejected rather than returned as an applicable patch

### Requirement: Test-only requests exclude implementation edits
The system SHALL reject implementation patches or source edits in a test-only suggestion request.

#### Scenario: Model returns a fix for a test-only request
- **WHEN** a test-only generation includes implementation edits
- **THEN** those edits are not accepted as the test-only draft

### Requirement: Returned drafts remain unverified
The system SHALL present generated fixes and tests as unverified drafts with evidence and missing information, and SHALL leave application and behavioral validation to manual review.

#### Scenario: Draft passes applicability checks
- **WHEN** a generated draft passes path, syntax, and patch applicability checks
- **THEN** it is returned as a draft with `verified=false`, without applying the patch or executing the suggested tests
