import hashlib
import uuid
import datetime
import logging
import threading
from pathlib import Path
from typing import Optional, Set
from ..db.database import get_db
from ..interfaces.contracts import DocumentParser, Chunker, Embedder, VectorStore
from ..interfaces.exceptions import JobCancelledException
from ..adapters.pymupdf_parser import PyMuPDFParser
from ..adapters.recursive_chunker import RecursiveChunker
from ..adapters.sentence_transformer_embedder import SentenceTransformerEmbedder
from ..adapters.chroma_store import ChromaVectorStore

logger = logging.getLogger(__name__)

class IngestionService:
    """Orchestrates document parsing, chunking, embedding, and vector storage."""

    _active_jobs: Set[str] = set()
    _cancelled_jobs: Set[str] = set()
    _lock = threading.Lock()

    def __init__(
        self,
        parser: Optional[DocumentParser] = None,
        chunker: Optional[Chunker] = None,
        embedder: Optional[Embedder] = None,
        vector_store: Optional[VectorStore] = None
    ):
        self.parser = parser or PyMuPDFParser()
        self.chunker = chunker or RecursiveChunker()
        self.embedder = embedder or SentenceTransformerEmbedder()
        self.vector_store = vector_store or ChromaVectorStore()

    @classmethod
    def register_job(cls, job_id: str) -> None:
        with cls._lock:
            cls._active_jobs.add(job_id)
            cls._cancelled_jobs.discard(job_id)

    @classmethod
    def finish_job(cls, job_id: str) -> None:
        with cls._lock:
            cls._active_jobs.discard(job_id)
            cls._cancelled_jobs.discard(job_id)

    @classmethod
    def cancel_job(cls, job_id: str) -> bool:
        """Mark a job as cancelled and clean it up if pending."""
        with cls._lock:
            cls._cancelled_jobs.add(job_id)

        doc_id = None
        is_active = False
        try:
            now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
            with get_db() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT id, state, document_id FROM jobs WHERE id = ?", (job_id,))
                row = cursor.fetchone()
                if not row:
                    return False
                if row["state"] in ("completed", "failed", "cancelled"):
                    return False

                doc_id = row["document_id"]
                conn.execute(
                    """
                    UPDATE jobs
                    SET state = 'cancelled', stage = 'cancelled', error = 'Cancelled by user', finished_at = ?
                    WHERE id = ?
                    """,
                    (now_iso, job_id)
                )

            with cls._lock:
                is_active = job_id in cls._active_jobs

            # If the job was pending (not yet running in worker thread), perform cleanup immediately
            if not is_active and doc_id:
                cls._cleanup_cancelled_document(doc_id, job_id)

            return True
        except Exception as e:
            logger.warning(f"Error cancelling job {job_id}: {e}")
            return False

    @classmethod
    def cancel_jobs_for_document(cls, doc_id: str) -> None:
        """Cancel any pending or running jobs associated with a document ID."""
        try:
            with get_db() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT id FROM jobs WHERE document_id = ? AND state IN ('pending', 'running')",
                    (doc_id,)
                )
                rows = cursor.fetchall()
                for r in rows:
                    cls.cancel_job(r["id"])
        except Exception as e:
            logger.warning(f"Error cancelling jobs for document {doc_id}: {e}")

    @classmethod
    def cancel_all_jobs(cls) -> None:
        """Cancel all active and pending jobs (e.g. during server shutdown)."""
        with cls._lock:
            cls._cancelled_jobs.update(cls._active_jobs)
        try:
            now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
            with get_db() as conn:
                conn.execute(
                    """
                    UPDATE jobs
                    SET state = 'cancelled', stage = 'cancelled', error = 'Cancelled by server shutdown', finished_at = ?
                    WHERE state IN ('pending', 'running')
                    """,
                    (now_iso,)
                )
        except Exception as e:
            logger.warning(f"Error cancelling all jobs in DB: {e}")

    @classmethod
    def is_job_cancelled(cls, job_id: str) -> bool:
        """Check if job cancellation was requested."""
        with cls._lock:
            if job_id in cls._cancelled_jobs:
                return True
        try:
            with get_db() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT state FROM jobs WHERE id = ?", (job_id,))
                row = cursor.fetchone()
                if row and row["state"] == "cancelled":
                    with cls._lock:
                        cls._cancelled_jobs.add(job_id)
                    return True
        except Exception:
            pass
        return False

    @staticmethod
    def calculate_file_hash(file_path: Path) -> str:
        hasher = hashlib.sha256()
        with open(file_path, "rb") as f:
            while chunk := f.read(65536):
                hasher.update(chunk)
        return hasher.hexdigest()

    @classmethod
    def _cleanup_cancelled_document(cls, doc_id: str, job_id: str, vector_store: Optional[VectorStore] = None) -> None:
        """Safely removes all partial artifacts and document records for a cancelled job."""
        now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
        file_path_str = None
        try:
            with get_db() as conn:
                # Break cascade link so job record is preserved for status reporting
                conn.execute(
                    """
                    UPDATE jobs
                    SET state = 'cancelled', stage = 'cancelled', progress = 0.0,
                        error = 'Cancelled by user', finished_at = ?, document_id = NULL
                    WHERE id = ?
                    """,
                    (now_iso, job_id)
                )

                # Fetch file path before deleting document record
                cursor = conn.cursor()
                cursor.execute("SELECT file_path FROM documents WHERE id = ?", (doc_id,))
                row = cursor.fetchone()
                if row:
                    file_path_str = row["file_path"]

                # Delete document record (cascades to chunks in SQLite)
                conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
                conn.execute("DELETE FROM chunks_fts WHERE document_id = ?", (doc_id,))
        except Exception as e:
            logger.warning(f"Database cleanup error for cancelled doc {doc_id}: {e}")

        # Clean up vector store
        try:
            store = vector_store or ChromaVectorStore()
            store.delete_document(doc_id)
        except Exception as e:
            logger.warning(f"Vector store cleanup error for cancelled doc {doc_id}: {e}")

        # Clean up physical file on disk
        if file_path_str:
            try:
                p = Path(file_path_str)
                if p.exists():
                    p.unlink()
            except Exception as e:
                logger.warning(f"File deletion error for cancelled doc {doc_id}: {e}")

    def process_document(self, doc_id: str, job_id: str) -> None:
        """Background worker task to index a document."""
        self.register_job(job_id)
        try:
            with get_db() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT file_path, name FROM documents WHERE id = ?", (doc_id,))
                row = cursor.fetchone()
                if not row:
                    self._update_job(job_id, "failed", "indexing", 0.0, "Document record not found")
                    return
                file_path = Path(row["file_path"])
                doc_name = row["name"]

            if self.is_job_cancelled(job_id):
                raise JobCancelledException(f"Job {job_id} cancelled before processing began.")

            # Stage 1: Parsing (with cancellation checking between pages)
            self._update_job(job_id, "running", "parsing", 0.05)

            def on_parse_progress(current_page: int, total_pages: int, stage_desc: str):
                if self.is_job_cancelled(job_id):
                    raise JobCancelledException(f"Job {job_id} cancelled during parsing.")
                frac = 0.05 + 0.25 * (current_page / max(1, total_pages))
                self._update_job(job_id, "running", stage_desc, round(frac, 2))

            pages = self.parser.parse(
                str(file_path),
                on_progress=on_parse_progress,
                is_cancelled=lambda: self.is_job_cancelled(job_id)
            )

            if self.is_job_cancelled(job_id):
                raise JobCancelledException(f"Job {job_id} cancelled after parsing.")

            page_count = len(pages)
            with get_db() as conn:
                conn.execute(
                    "UPDATE documents SET page_count = ?, status = 'processing' WHERE id = ?",
                    (page_count, doc_id)
                )

            # Stage 2: Chunking
            self._update_job(job_id, "running", "chunking", 0.35)
            if self.is_job_cancelled(job_id):
                raise JobCancelledException(f"Job {job_id} cancelled before chunking.")

            chunks = self.chunker.chunk(pages, doc_id)
            for c in chunks:
                if c.metadata is None:
                    c.metadata = {}
                c.metadata["doc_name"] = doc_name

            if not chunks:
                raise ValueError("No text content could be extracted into chunks.")

            if self.is_job_cancelled(job_id):
                raise JobCancelledException(f"Job {job_id} cancelled after chunking.")

            # Stage 3: Embedding
            self._update_job(job_id, "running", "embedding", 0.6)
            if self.is_job_cancelled(job_id):
                raise JobCancelledException(f"Job {job_id} cancelled before embedding.")

            texts = [c.text for c in chunks]
            vectors = self.embedder.embed(texts)

            if self.is_job_cancelled(job_id):
                raise JobCancelledException(f"Job {job_id} cancelled after embedding.")

            # Stage 4: Indexing in Vector Store and SQLite
            self._update_job(job_id, "running", "indexing", 0.85)
            if self.is_job_cancelled(job_id):
                raise JobCancelledException(f"Job {job_id} cancelled before vector store add.")

            self.vector_store.add(chunks, vectors)

            if self.is_job_cancelled(job_id):
                raise JobCancelledException(f"Job {job_id} cancelled after vector store add.")

            with get_db() as conn:
                # Save chunks to SQLite
                for c in chunks:
                    conn.execute(
                        """
                        INSERT INTO chunks (id, document_id, chunk_index, page_start, page_end, text, token_count)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (c.id, c.document_id, c.chunk_index, c.page_start, c.page_end, c.text, c.token_count)
                    )
                    # Insert into FTS5 virtual table for keyword search
                    conn.execute(
                        "INSERT INTO chunks_fts (id, document_id, text) VALUES (?, ?, ?)",
                        (c.id, c.document_id, c.text)
                    )

                conn.execute(
                    "UPDATE documents SET status = 'indexed', error_message = NULL WHERE id = ?",
                    (doc_id,)
                )

            self._update_job(job_id, "completed", "done", 1.0)

        except JobCancelledException:
            logger.info(f"Ingestion job {job_id} for document {doc_id} was successfully cancelled.")
            self._cleanup_cancelled_document(doc_id, job_id, self.vector_store)
        except Exception as e:
            error_msg = str(e)
            with get_db() as conn:
                conn.execute(
                    "UPDATE documents SET status = 'failed', error_message = ? WHERE id = ?",
                    (error_msg, doc_id)
                )
            # Cleanup any partial vector additions
            try:
                self.vector_store.delete_document(doc_id)
            except Exception:
                pass
            self._update_job(job_id, "failed", "error", 1.0, error=error_msg)
        finally:
            self.finish_job(job_id)

    def _update_job(
        self,
        job_id: str,
        state: str,
        stage: str,
        progress: float,
        error: Optional[str] = None
    ) -> None:
        finished_at = datetime.datetime.now(datetime.timezone.utc).isoformat() if state in ("completed", "failed", "cancelled") else None
        with get_db() as conn:
            conn.execute(
                """
                UPDATE jobs
                SET state = ?, stage = ?, progress = ?, error = ?, finished_at = ?
                WHERE id = ?
                """,
                (state, stage, progress, error, finished_at, job_id)
            )
