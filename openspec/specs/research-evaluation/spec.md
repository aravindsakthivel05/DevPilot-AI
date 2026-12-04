# research-evaluation Specification

## Purpose

Research evaluation compares retrieval and static detection against explicit, snapshot-bound labels while keeping those scores separate from reviewed answer and draft quality.

## Requirements

### Requirement: Retrieval evaluation uses indexed labels
The system SHALL require expected symbol IDs to exist in the evaluated snapshot and SHALL report rank-based retrieval metrics from actual returned evidence.

#### Scenario: Valid labelled case
- **WHEN** a case provides indexed expected symbol IDs for a ready repository
- **THEN** evaluation reports recall, precision, reciprocal rank, discounted gain, and all-required-evidence at the supported cutoffs

#### Scenario: Stale or unknown label
- **WHEN** a case names a symbol absent from the evaluated snapshot
- **THEN** evaluation rejects the case rather than scoring it against different source

### Requirement: Unavailable variants are reported explicitly
The system SHALL distinguish retrieval variants that cannot run because required embeddings are unavailable from variants that produced ranked results.

#### Scenario: Semantic evaluation without a complete corpus
- **WHEN** a semantic-only variant lacks a complete compatible embedding corpus
- **THEN** that variant records an unavailable reason rather than a retrieval score

### Requirement: Detection scores require explicit truth labels
The system SHALL compare detected candidates with reviewed type, file, and line labels and SHALL leave true negatives undefined without a labelled negative population.

#### Scenario: Detection comparison
- **WHEN** reviewed candidate labels are supplied
- **THEN** the comparison reports exact-match true positives, false positives, false negatives, precision, recall, and F1 without treating unflagged lines as true negatives

### Requirement: Automated metrics do not certify generated content
The system SHALL keep retrieval and static detection metrics distinct from source-reviewed answer correctness, claim support, and suggested patch quality.

#### Scenario: Good retrieval score
- **WHEN** a run retrieves every expected symbol
- **THEN** its retrieval result does not by itself claim that generated answers or fixes are correct
