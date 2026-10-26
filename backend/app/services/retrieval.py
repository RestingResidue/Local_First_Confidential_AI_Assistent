from typing import List, Optional, Dict
from ..db.database import get_db
from ..interfaces.models import Hit
from ..interfaces.contracts import Embedder, VectorStore
from ..adapters.sentence_transformer_embedder import SentenceTransformerEmbedder
from ..adapters.chroma_store import ChromaVectorStore
from ..config import settings

class RetrievalService:
    """Hybrid retrieval combining dense vector search and SQLite FTS5 BM25 search."""

    def __init__(
        self,
        embedder: Optional[Embedder] = None,
        vector_store: Optional[VectorStore] = None
    ):
        self.embedder = embedder or SentenceTransformerEmbedder()
        self.vector_store = vector_store or ChromaVectorStore()

    def search_semantic(
        self,
        query: str,
        k: int = settings.DEFAULT_TOP_K,
        doc_ids: Optional[List[str]] = None
    ) -> List[Hit]:
        """Dense semantic search."""
        query_vectors = self.embedder.embed([query])
        if not query_vectors:
            return []
        return self.vector_store.search(query_vectors[0], k=k, doc_ids=doc_ids)

    def search_keyword(
        self,
        query: str,
        k: int = settings.DEFAULT_TOP_K,
        doc_ids: Optional[List[str]] = None
    ) -> List[Hit]:
        """BM25 search using SQLite FTS5."""
        clean_terms = [t.strip().replace('"', '') for t in query.split() if t.strip()]
        if not clean_terms:
            return []
        
        # Construct FTS5 query string with prefix match
        fts_query = " OR ".join(f'"{term}"*' for term in clean_terms)

        hits: List[Hit] = []
        with get_db() as conn:
            params = [fts_query]
            doc_filter_sql = ""
            if doc_ids:
                placeholders = ",".join("?" for _ in doc_ids)
                doc_filter_sql = f"AND c.document_id IN ({placeholders})"
                params.extend(doc_ids)

            sql = f"""
                SELECT 
                    c.id as chunk_id,
                    c.document_id as doc_id,
                    d.name as doc_name,
                    c.page_start,
                    c.page_end,
                    c.text,
                    bm25(chunks_fts) as bm25_score
                FROM chunks_fts
                JOIN chunks c ON chunks_fts.id = c.id
                JOIN documents d ON c.document_id = d.id
                WHERE chunks_fts MATCH ? {doc_filter_sql}
                ORDER BY bm25_score ASC
                LIMIT ?
            """
            params.append(k)

            cursor = conn.cursor()
            try:
                cursor.execute(sql, params)
                rows = cursor.fetchall()
                for row in rows:
                    # bm25 in fts5 returns negative values where lower is better
                    raw_score = row["bm25_score"]
                    normalized_score = 1.0 / (1.0 + abs(raw_score))
                    hits.append(
                        Hit(
                            chunk_id=row["chunk_id"],
                            doc_id=row["doc_id"],
                            doc_name=row["doc_name"],
                            page_start=row["page_start"],
                            page_end=row["page_end"],
                            score=normalized_score,
                            snippet=row["text"]
                        )
                    )
            except Exception:
                # FTS syntax error or empty index fallback
                return []

        return hits

    def search_hybrid(
        self,
        query: str,
        k: int = settings.DEFAULT_TOP_K,
        doc_ids: Optional[List[str]] = None,
        semantic_weight: float = 0.7
    ) -> List[Hit]:
        """Hybrid fusion of dense semantic search and BM25 keyword search."""
        if not settings.ENABLE_HYBRID_BM25:
            return self.search_semantic(query, k=k, doc_ids=doc_ids)

        semantic_hits = self.search_semantic(query, k=k * 2, doc_ids=doc_ids)
        keyword_hits = self.search_keyword(query, k=k * 2, doc_ids=doc_ids)

        # Reciprocal Rank Fusion (RRF)
        rrf_constant = 60
        scores: Dict[str, float] = {}
        hit_map: Dict[str, Hit] = {}

        for rank, hit in enumerate(semantic_hits):
            scores[hit.chunk_id] = scores.get(hit.chunk_id, 0.0) + semantic_weight * (1.0 / (rrf_constant + rank + 1))
            hit_map[hit.chunk_id] = hit

        for rank, hit in enumerate(keyword_hits):
            scores[hit.chunk_id] = scores.get(hit.chunk_id, 0.0) + (1.0 - semantic_weight) * (1.0 / (rrf_constant + rank + 1))
            if hit.chunk_id not in hit_map:
                hit_map[hit.chunk_id] = hit

        # Rank by fused score
        sorted_chunk_ids = sorted(scores.keys(), key=lambda cid: scores[cid], reverse=True)[:k]
        fused_hits: List[Hit] = []
        for cid in sorted_chunk_ids:
            hit = hit_map[cid]
            hit.score = scores[cid]
            fused_hits.append(hit)

        return fused_hits
