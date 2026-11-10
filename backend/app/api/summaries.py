from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from ..services.summarization import SummarizationService

router = APIRouter(prefix="/documents", tags=["summaries"])
summarization_service = SummarizationService()

class SummaryRequest(BaseModel):
    mode: str = Field(default="brief", description="'brief' or 'detailed'")

class SummaryResponse(BaseModel):
    doc_id: str
    doc_name: str
    mode: str
    summary: str
    disclaimer: str

@router.post("/{doc_id}/summary", response_model=SummaryResponse)
async def generate_summary(doc_id: str, req: SummaryRequest):
    """Generate summary with mode (brief/detailed) with legal/medical disclaimer (FR-4.1 to FR-4.6, NFR-7.1)."""
    try:
        res = summarization_service.summarize_document(doc_id, mode=req.mode)
        return SummaryResponse(**res)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "SUMMARIZATION_FAILED", "message": str(e)}}
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error": {"code": "LLM_INFERENCE_FAILED", "message": str(e)}}
        )
