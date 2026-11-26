import uuid
from pathlib import Path
import fitz
import pytest
from unittest.mock import MagicMock
from fastapi import HTTPException

from backend.app.db.database import get_db, init_db
from backend.app.interfaces.exceptions import JobCancelledException
from backend.app.adapters.pymupdf_parser import PyMuPDFParser
from backend.app.services.ingestion import IngestionService
from backend.app.api.jobs import cancel_job

@pytest.fixture(autouse=True)
def setup_test_db():
    init_db()

def test_parser_cancellation(tmp_path):
    # Create a 3-page synthetic PDF
    doc = fitz.open()
    for i in range(3):
        page = doc.new_page(width=300, height=150)
        page.insert_text((10, 50), f"This is test page {i + 1} with enough text content.")
    pdf_path = tmp_path / "cancel_test.pdf"
    doc.save(str(pdf_path))
    doc.close()

    parser = PyMuPDFParser(enable_ocr=False)

    call_count = 0
    def is_cancelled_check():
        nonlocal call_count
        call_count += 1
        return call_count >= 2

    with pytest.raises(JobCancelledException):
        parser.parse(str(pdf_path), is_cancelled=is_cancelled_check)

def test_ingestion_service_cancel_methods():
    job_id = f"j_test_{uuid.uuid4().hex[:6]}"
    doc_id = f"d_test_{uuid.uuid4().hex[:6]}"

    with get_db() as conn:
        conn.execute(
            "INSERT INTO documents (id, name, file_path, file_hash, status) VALUES (?, ?, ?, ?, 'uploaded')",
            (doc_id, "test.pdf", "dummy/path", "dummyhash")
        )
        conn.execute(
            "INSERT INTO jobs (id, document_id, state, stage, progress) VALUES (?, ?, 'pending', 'queued', 0.0)",
            (job_id, doc_id)
        )

    assert not IngestionService.is_job_cancelled(job_id)
    cancelled = IngestionService.cancel_job(job_id)
    assert cancelled is True
    assert IngestionService.is_job_cancelled(job_id)

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT state, error FROM jobs WHERE id = ?", (job_id,))
        row = cursor.fetchone()
        assert row["state"] == "cancelled"
        assert "cancelled by user" in row["error"].lower()

def test_cleanup_cancelled_document(tmp_path):
    doc_id = f"d_test_{uuid.uuid4().hex[:6]}"
    job_id = f"j_test_{uuid.uuid4().hex[:6]}"
    fake_file = tmp_path / "cancel_cleanup.pdf"
    fake_file.write_text("dummy pdf binary content")

    with get_db() as conn:
        conn.execute(
            "INSERT INTO documents (id, name, file_path, file_hash, status) VALUES (?, ?, ?, ?, 'uploaded')",
            (doc_id, "cancel_cleanup.pdf", str(fake_file), "fakehash")
        )
        conn.execute(
            "INSERT INTO jobs (id, document_id, state, stage, progress) VALUES (?, ?, 'running', 'parsing', 0.1)",
            (job_id, doc_id)
        )

    mock_vector_store = MagicMock()
    IngestionService._cleanup_cancelled_document(doc_id, job_id, vector_store=mock_vector_store)

    # Verify vector store delete was invoked
    mock_vector_store.delete_document.assert_called_once_with(doc_id)

    # Verify physical file was removed
    assert not fake_file.exists()

    # Verify document was deleted
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM documents WHERE id = ?", (doc_id,))
        assert cursor.fetchone() is None

        # Verify job is preserved with state 'cancelled' and document_id is NULL
        cursor.execute("SELECT state, document_id FROM jobs WHERE id = ?", (job_id,))
        job_row = cursor.fetchone()
        assert job_row is not None
        assert job_row["state"] == "cancelled"
        assert job_row["document_id"] is None

def test_api_cancel_job():
    # 1. Non-existent job
    with pytest.raises(HTTPException) as exc_info:
        cancel_job("j_nonexistent")
    assert exc_info.value.status_code == 404

    # 2. Existing pending job
    job_id = f"j_api_{uuid.uuid4().hex[:6]}"
    doc_id = f"d_api_{uuid.uuid4().hex[:6]}"
    with get_db() as conn:
        conn.execute(
            "INSERT INTO documents (id, name, file_path, file_hash, status) VALUES (?, ?, ?, ?, 'uploaded')",
            (doc_id, "api_test.pdf", "dummy/path", "apihash")
        )
        conn.execute(
            "INSERT INTO jobs (id, document_id, state, stage, progress) VALUES (?, ?, 'pending', 'queued', 0.0)",
            (job_id, doc_id)
        )

    res = cancel_job(job_id)
    assert res.job_id == job_id
    assert res.status == "cancelled"

    # 3. Already cancelled job
    res2 = cancel_job(job_id)
    assert res2.status == "cancelled"
    assert "already cancelled" in res2.message
