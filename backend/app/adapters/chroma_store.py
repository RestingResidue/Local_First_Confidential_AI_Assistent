from typing import List, Optional, Dict, Any
from ..interfaces.models import Chunk, Hit
from ..interfaces.contracts import VectorStore
from ..config import settings

class ChromaVectorStore(VectorStore):
    """Vector store implementation backed by local ChromaDB."""

    _clients: Dict[str, Any] = {}

    def __init__(self, persist_dir: Optional[str] = None, collection_name: str = "document_chunks"):
        self.persist_dir = persist_dir or str(settings.VECTOR_INDEX_DIR)
        self.collection_name = collection_name
        self._client = None
        self._collection = None

    def _get_collection(self):
        if self._collection is None:
            import chromadb
            if self.persist_dir not in ChromaVectorStore._clients:
                ChromaVectorStore._clients[self.persist_dir] = chromadb.PersistentClient(path=self.persist_dir)
            self._client = ChromaVectorStore._clients[self.persist_dir]
            self._collection = self._client.get_or_create_collection(
                name=self.collection_name,
                metadata={"hnsw:space": "cosine"}
            )
        return self._collection

    def add(self, chunks: List[Chunk], vectors: List[List[float]]) -> None:
        if not chunks:
            return

        collection = self._get_collection()
        ids = [c.id for c in chunks]
        documents = [c.text for c in chunks]
        metadatas: List[Dict[str, Any]] = [
            {
                "doc_id": c.document_id,
                "doc_name": (c.metadata or {}).get("doc_name", ""),
                "page_start": c.page_start,
                "page_end": c.page_end,
                "chunk_index": c.chunk_index,
            }
            for c in chunks
        ]

        collection.add(
            ids=ids,
            embeddings=vectors,
            documents=documents,
            metadatas=metadatas
        )

    def search(
        self,
        vector: List[float],
        k: int = 5,
        doc_ids: Optional[List[str]] = None
    ) -> List[Hit]:
        collection = self._get_collection()
        where_filter = None

        if doc_ids:
            if len(doc_ids) == 1:
                where_filter = {"doc_id": doc_ids[0]}
            else:
                where_filter = {"doc_id": {"$in": doc_ids}}

        results = collection.query(
            query_embeddings=[vector],
            n_results=k,
            where=where_filter,
            include=["documents", "metadatas", "distances"]
        )

        hits: List[Hit] = []
        if not results or not results["ids"] or not results["ids"][0]:
            return hits

        ids = results["ids"][0]
        distances = results.get("distances", [[0.0] * len(ids)])[0]
        documents = results.get("documents", [[""] * len(ids)])[0]
        metadatas = results.get("metadatas", [[{}] * len(ids)])[0]

        for i, chunk_id in enumerate(ids):
            meta = metadatas[i] or {}
            # Cosine distance to similarity score
            distance = distances[i] if distances else 0.0
            score = max(0.0, 1.0 - distance)

            hits.append(
                Hit(
                    chunk_id=chunk_id,
                    doc_id=str(meta.get("doc_id", "")),
                    doc_name=str(meta.get("doc_name", "")),
                    page_start=int(meta.get("page_start", 1)),
                    page_end=int(meta.get("page_end", 1)),
                    score=float(score),
                    snippet=documents[i] or "",
                    metadata=meta
                )
            )

        return hits

    def delete_document(self, doc_id: str) -> None:
        collection = self._get_collection()
        collection.delete(where={"doc_id": doc_id})
