from typing import List, Optional
from fastapi import APIRouter
from pydantic import BaseModel, Field
from ..services.retrieval import RetrievalService
from ..config import settings

router = APIRouter(prefix="/search", tags=["search"])
retrieval_service = RetrievalService()

class SearchRequest(BaseModel):
    query: str
    doc_ids: Optional[List[str]] = None
    top_k: int = Field(default=settings.DEFAULT_TOP_K, ge=1, le=50)
    mode: str = Field(default="hybrid", description="'semantic', 'keyword', or 'hybrid'")

class SearchHitResponse(BaseModel):
    chunk_id: str
    doc_id: str
    doc_name: str
    page: int
    score: float
    snippet: str

class SearchResponse(BaseModel):
    results: List[SearchHitResponse]

@router.post("", response_model=SearchResponse)
async def search(req: SearchRequest):
    """Semantic, keyword, and hybrid search across indexed documents (FR-3.1 to FR-3.6)."""
    if req.mode == "semantic":
        hits = retrieval_service.search_semantic(req.query, k=req.top_k, doc_ids=req.doc_ids)
    elif req.mode == "keyword":
        hits = retrieval_service.search_keyword(req.query, k=req.top_k, doc_ids=req.doc_ids)
    else:
        hits = retrieval_service.search_hybrid(req.query, k=req.top_k, doc_ids=req.doc_ids)

    results = [
        SearchHitResponse(
            chunk_id=h.chunk_id,
            doc_id=h.doc_id,
            doc_name=h.doc_name,
            page=h.page_start,
            score=round(h.score, 4),
            snippet=h.snippet
        )
        for h in hits
    ]
    return SearchResponse(results=results)
