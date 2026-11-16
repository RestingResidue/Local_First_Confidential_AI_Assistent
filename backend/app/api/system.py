import httpx
from fastapi import APIRouter
from pydantic import BaseModel
from typing import Dict, Any
from ..config import settings
from ..db.database import get_db

router = APIRouter(tags=["system"])

class HealthResponse(BaseModel):
    status: str
    database: str
    vector_store: str
    llm_runtime: str
    details: Dict[str, Any]

class ConfigResponse(BaseModel):
    embedding_model: str
    vector_backend: str
    llm_backend: str
    ollama_model: str
    chunk_size: int
    chunk_overlap: int
    default_top_k: int
    hybrid_retrieval_enabled: bool

@router.get("/health", response_model=HealthResponse)
async def check_health():
    """Backend, LLM runtime, and index health (NFR-2.x)."""
    db_status = "ok"
    try:
        with get_db() as conn:
            conn.execute("SELECT 1")
    except Exception as e:
        db_status = f"error: {str(e)}"

    vs_status = "ok" if settings.VECTOR_INDEX_DIR.exists() else "missing_dir"

    llm_status = "unknown"
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            res = await client.get(f"{settings.OLLAMA_BASE_URL}/api/version")
            llm_status = "connected" if res.status_code == 200 else f"http_{res.status_code}"
    except Exception:
        llm_status = "disconnected"

    overall = "healthy" if db_status == "ok" and vs_status == "ok" else "degraded"

    return HealthResponse(
        status=overall,
        database=db_status,
        vector_store=vs_status,
        llm_runtime=llm_status,
        details={
            "documents_path": str(settings.DOCUMENTS_DIR),
            "vector_path": str(settings.VECTOR_INDEX_DIR),
            "sqlite_path": str(settings.SQLITE_DB_PATH),
        }
    )

@router.get("/config", response_model=ConfigResponse)
async def get_system_config():
    """Active model and retrieval settings (read-only) (NFR-5.x)."""
    return ConfigResponse(
        embedding_model=settings.EMBEDDING_MODEL_NAME,
        vector_backend=settings.VECTOR_STORE_BACKEND,
        llm_backend=settings.LLM_BACKEND,
        ollama_model=settings.OLLAMA_MODEL,
        chunk_size=settings.CHUNK_SIZE,
        chunk_overlap=settings.CHUNK_OVERLAP,
        default_top_k=settings.DEFAULT_TOP_K,
        hybrid_retrieval_enabled=settings.ENABLE_HYBRID_BM25,
    )
