import uuid
import shutil
from pathlib import Path
from typing import List, Optional
from fastapi import APIRouter, UploadFile, File, BackgroundTasks, HTTPException, status
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ..config import settings
from ..db.database import get_db
from ..services.ingestion import IngestionService
from ..adapters.chroma_store import ChromaVectorStore

router = APIRouter(prefix="/documents", tags=["documents"])
ingestion_service = IngestionService()
vector_store = ChromaVectorStore()

class DocumentResponse(BaseModel):
    id: str
    name: str
    page_count: int
    uploaded_at: str
    status: str
    error_message: Optional[str] = None

class UploadResponse(BaseModel):
    doc_id: str
    job_id: str
    status: str

@router.post("", response_model=UploadResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...)
):
    # Validate PDF format (FR-1.2)
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": {"code": "INVALID_FORMAT", "message": "Only PDF files are supported."}}
        )

    doc_id = f"d_{uuid.uuid4().hex[:8]}"
    job_id = f"j_{uuid.uuid4().hex[:8]}"
    file_path = settings.DOCUMENTS_DIR / f"{doc_id}_{file.filename}"

    # Save PDF locally
    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    except Exception:
        if file_path.exists():
            try:
                file_path.unlink()
            except Exception:
                pass
        raise

    file_hash = IngestionService.calculate_file_hash(file_path)

    # Store initial record in SQLite (FR-1.3)
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO documents (id, name, file_path, file_hash, status)
            VALUES (?, ?, ?, ?, 'uploaded')
            """,
            (doc_id, file.filename, str(file_path), file_hash)
        )
        conn.execute(
            """
            INSERT INTO jobs (id, document_id, state, stage, progress)
            VALUES (?, ?, 'pending', 'queued', 0.0)
            """,
            (job_id, doc_id)
        )

    # Dispatch non-blocking indexing job (NFR-1.2, NFR-1.3)
    background_tasks.add_task(ingestion_service.process_document, doc_id, job_id)

    return UploadResponse(doc_id=doc_id, job_id=job_id, status="processing")

@router.get("", response_model=List[DocumentResponse])
async def list_documents():
    """List documents with name, upload date, status (FR-1.3)."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, name, page_count, uploaded_at, status, error_message FROM documents ORDER BY uploaded_at DESC")
        rows = cursor.fetchall()
        return [
            DocumentResponse(
                id=r["id"],
                name=r["name"],
                page_count=r["page_count"] or 0,
                uploaded_at=str(r["uploaded_at"]),
                status=r["status"],
                error_message=r["error_message"]
            )
            for r in rows
        ]

@router.get("/{doc_id}", response_model=DocumentResponse)
async def get_document(doc_id: str):
    """Document metadata and status (FR-1.3)."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, name, page_count, uploaded_at, status, error_message FROM documents WHERE id = ?", (doc_id,))
        row = cursor.fetchone()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error": {"code": "DOCUMENT_NOT_FOUND", "message": f"Document {doc_id} not found."}}
            )
        return DocumentResponse(
            id=row["id"],
            name=row["name"],
            page_count=row["page_count"] or 0,
            uploaded_at=str(row["uploaded_at"]),
            status=row["status"],
            error_message=row["error_message"]
        )

@router.get("/{doc_id}/file")
async def get_document_file(doc_id: str):
    """Open or download the original PDF (FR-3.5)."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT file_path, name FROM documents WHERE id = ?", (doc_id,))
        row = cursor.fetchone()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error": {"code": "DOCUMENT_NOT_FOUND", "message": "Document not found."}}
            )
        file_path = Path(row["file_path"])
        if not file_path.exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error": {"code": "FILE_MISSING", "message": "Physical file does not exist on disk."}}
            )
        return FileResponse(path=str(file_path), filename=row["name"], media_type="application/pdf")

@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(doc_id: str):
    """Remove document and all derived data: chunks, vectors, and conversations (FR-1.4)."""
    # Cancel any active or pending indexing jobs for this document
    IngestionService.cancel_jobs_for_document(doc_id)

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT file_path FROM documents WHERE id = ?", (doc_id,))
        row = cursor.fetchone()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error": {"code": "DOCUMENT_NOT_FOUND", "message": "Document not found."}}
            )
        file_path = Path(row["file_path"])

        # Delete database row (cascades to chunks, jobs, conversation_documents)
        conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
        conn.execute("DELETE FROM chunks_fts WHERE document_id = ?", (doc_id,))

    # Delete from vector store
    try:
        vector_store.delete_document(doc_id)
    except Exception:
        pass

    # Delete file on disk
    if file_path.exists():
        try:
            file_path.unlink()
        except Exception:
            pass

    return None
