from fastapi import APIRouter
from .documents import router as documents_router
from .jobs import router as jobs_router
from .search import router as search_router
from .summaries import router as summaries_router
from .conversations import router as conversations_router
from .system import router as system_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(documents_router)
api_router.include_router(jobs_router)
api_router.include_router(search_router)
api_router.include_router(summaries_router)
api_router.include_router(conversations_router)
api_router.include_router(system_router)

__all__ = ["api_router"]
