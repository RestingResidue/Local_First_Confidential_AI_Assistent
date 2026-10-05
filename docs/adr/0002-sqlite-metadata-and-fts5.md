# ADR 0002: SQLite for Metadata and FTS5 Hybrid Keyword Search

## Status
Accepted

## Context
The application needs to track document metadata, processing job statuses, chunk-to-page mappings, conversations, and message history. In addition, requirement FR-3.6 calls for keyword search where applicable to supplement semantic vector search for exact codes, names, or legal terms.

## Decisions
1. Use SQLite as the single-file, zero-configuration local relational database.
2. Enable WAL (`Write-Ahead Logging`) mode and foreign keys (`PRAGMA foreign_keys = ON;`) to allow concurrent reads during background indexing tasks.
3. Leverage SQLite's built-in FTS5 (Full-Text Search) extension to index chunks and calculate BM25 ranking scores.
4. Merge dense vector search and FTS5 BM25 search using Reciprocal Rank Fusion (RRF) for hybrid retrieval.

## Consequences
- **Positive**: Zero external database server setup required, transactional safety, fast exact-match lookup alongside semantic vectors.
- **Negative**: FTS5 syntax requires sanitization on freeform user inputs.
