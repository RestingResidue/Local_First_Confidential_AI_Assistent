import hashlib
import uuid
import datetime
from pathlib import Path
from typing import Optional
from ..db.database import get_db
from ..interfaces.contracts import DocumentParser, Chunker, Embedder, VectorStore
from ..adapters.pymupdf_parser import PyMuPDFParser
from ..adapters.recursive_chunker import RecursiveChunker
from ..adapters.sentence_transformer_embedder import SentenceTransformerEmbedder
from ..adapters.chroma_store import ChromaVectorStore

class IngestionService:
    """Orchestrates document parsing, chunking, embedding, and vector storage."""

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

    @staticmethod
    def calculate_file_hash(file_path: Path) -> str:
        hasher = hashlib.sha256()
        with open(file_path, "rb") as f:
            while chunk := f.read(65536):
                hasher.update(chunk)
        return hasher.hexdigest()

    def process_document(self, doc_id: str, job_id: str) -> None:
        """Background worker task to index a document."""
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT file_path, name FROM documents WHERE id = ?", (doc_id,))
            row = cursor.fetchone()
            if not row:
                self._update_job(job_id, "failed", "indexing", 0.0, "Document record not found")
                return
            file_path = Path(row["file_path"])
            doc_name = row["name"]

        try:
            # Stage 1: Parsing
            self._update_job(job_id, "running", "parsing", 0.1)
            pages = self.parser.parse(str(file_path))
            page_count = len(pages)

            with get_db() as conn:
                conn.execute(
                    "UPDATE documents SET page_count = ?, status = 'processing' WHERE id = ?",
                    (page_count, doc_id)
                )

            # Stage 2: Chunking
            self._update_job(job_id, "running", "chunking", 0.3)
            chunks = self.chunker.chunk(pages, doc_id)
            for c in chunks:
                if c.metadata is None:
                    c.metadata = {}
                c.metadata["doc_name"] = doc_name

            if not chunks:
                raise ValueError("No text content could be extracted into chunks.")

            # Stage 3: Embedding
            self._update_job(job_id, "running", "embedding", 0.6)
            texts = [c.text for c in chunks]
            vectors = self.embedder.embed(texts)

            # Stage 4: Indexing in Vector Store and SQLite
            self._update_job(job_id, "running", "indexing", 0.85)
            self.vector_store.add(chunks, vectors)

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

    def _update_job(
        self,
        job_id: str,
        state: str,
        stage: str,
        progress: float,
        error: Optional[str] = None
    ) -> None:
        finished_at = datetime.datetime.utcnow().isoformat() if state in ("completed", "failed") else None
        with get_db() as conn:
            conn.execute(
                """
                UPDATE jobs
                SET state = ?, stage = ?, progress = ?, error = ?, finished_at = ?
                WHERE id = ?
                """,
                (state, stage, progress, error, finished_at, job_id)
            )
