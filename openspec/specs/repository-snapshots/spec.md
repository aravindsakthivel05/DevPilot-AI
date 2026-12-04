# repository-snapshots Specification

## Purpose

Repository snapshots give investigations a bounded, stored set of source files with a stable identity and an inspectable record of what indexing included or skipped.

## Requirements

### Requirement: Repository intake accepts supported sources
The system SHALL accept a local directory or a public GitHub repository URL for asynchronous indexing and SHALL report an indexing failure when the source cannot be read within its supported limits.

#### Scenario: Valid source is queued
- **WHEN** a user submits an existing local directory or supported public GitHub URL
- **THEN** the system creates a repository record and reports indexing progress until it is ready or failed

#### Scenario: Unsupported source fails
- **WHEN** the source is missing, invalid, or exceeds an indexing limit
- **THEN** the repository reports a failure rather than presenting a ready snapshot

### Requirement: Indexing records bounded coverage
The system SHALL store supported UTF-8 source and text files and expose a coverage summary and recorded path-level reasons for skipped files or directories.

#### Scenario: Excluded content is visible
- **WHEN** indexing skips a secret file, symlink, unsupported file, unreadable file, or size-limited item
- **THEN** coverage identifies the applicable skip reason, subject to the recorded-entry cap

### Requirement: Investigations use a stored snapshot
The system SHALL give each indexed repository a content fingerprint and answer file and source requests from stored content rather than rereading the original location.

#### Scenario: Original source changes
- **WHEN** the original directory changes after a repository becomes ready
- **THEN** requests for that repository continue to return the stored source and its existing fingerprint

### Requirement: Derived indexes can be rebuilt from stored files
The system SHALL support rebuilding derived analysis and search data from stored files while preserving the snapshot fingerprint and SHALL report whether embeddings are ready, stale, not configured, or failed according to the configured provider state.

#### Scenario: Rebuild old index
- **WHEN** a ready repository requests an index rebuild
- **THEN** derived symbols, relationships, chunks, and search data are regenerated from stored files without recovering previously excluded files
