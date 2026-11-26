from typing import Optional
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from ..db.database import get_db
from ..services.ingestion import IngestionService

router = APIRouter(prefix="/jobs", tags=["jobs"])

class JobStatusResponse(BaseModel):
    job_id: str
    document_id: Optional[str]
    state: str
    stage: Optional[str]
    progress: float
    error: Optional[str]
    created_at: str
    finished_at: Optional[str]

class CancelJobResponse(BaseModel):
    job_id: str
    status: str
    message: str

@router.get("/{job_id}", response_model=JobStatusResponse)
async def get_job_status(job_id: str):
    """Indexing progress and errors (FR-2.6, NFR-1.3)."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, document_id, state, stage, progress, error, created_at, finished_at
            FROM jobs
            WHERE id = ?
            """,
            (job_id,)
        )
        row = cursor.fetchone()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error": {"code": "JOB_NOT_FOUND", "message": f"Job {job_id} not found."}}
            )

        return JobStatusResponse(
            job_id=row["id"],
            document_id=row["document_id"],
            state=row["state"],
            stage=row["stage"],
            progress=row["progress"] or 0.0,
            error=row["error"],
            created_at=str(row["created_at"]),
            finished_at=str(row["finished_at"]) if row["finished_at"] else None
        )

@router.post("/{job_id}/cancel", response_model=CancelJobResponse)
def cancel_job(job_id: str):
    """Cancel an active or pending indexing job (NFR-1.3)."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, document_id, state
            FROM jobs
            WHERE id = ?
            """,
            (job_id,)
        )
        row = cursor.fetchone()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error": {"code": "JOB_NOT_FOUND", "message": f"Job {job_id} not found."}}
            )

        job_state = row["state"]

    if job_state in ("completed", "failed", "cancelled"):
        return CancelJobResponse(
            job_id=job_id,
            status=job_state,
            message=f"Job is already {job_state}."
        )

    # Signal cancellation
    IngestionService.cancel_job(job_id)

    return CancelJobResponse(
        job_id=job_id,
        status="cancelled",
        message="Job cancellation requested."
    )
