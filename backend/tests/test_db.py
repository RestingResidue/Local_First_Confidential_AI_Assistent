import sqlite3
import pytest
from backend.app.db.database import SCHEMA_SQL

def test_sqlite_schema_initialization():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_SQL)

    # Verify tables created
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = {row["name"] for row in cursor.fetchall()}

    expected_tables = {
        "documents",
        "chunks",
        "jobs",
        "conversations",
        "conversation_documents",
        "messages",
        "message_sources",
        "settings",
        "chunks_fts"
    }
    assert expected_tables.issubset(tables)

    # Test foreign keys and cascade deletion (FR-1.4)
    conn.execute(
        "INSERT INTO documents (id, name, file_path, file_hash, status) VALUES ('d1', 'doc.pdf', '/path', 'hash', 'indexed')"
    )
    conn.execute(
        "INSERT INTO chunks (id, document_id, chunk_index, page_start, page_end, text) VALUES ('c1', 'd1', 0, 1, 1, 'sample text')"
    )
    conn.execute(
        "INSERT INTO chunks_fts (id, document_id, text) VALUES ('c1', 'd1', 'sample text')"
    )

    # Check FTS match
    cursor.execute("SELECT id FROM chunks_fts WHERE chunks_fts MATCH 'sample'")
    fts_rows = cursor.fetchall()
    assert len(fts_rows) == 1

    # Delete document and verify cascade
    conn.execute("DELETE FROM documents WHERE id = 'd1'")
    cursor.execute("SELECT * FROM chunks WHERE document_id = 'd1'")
    assert len(cursor.fetchall()) == 0

    conn.close()
