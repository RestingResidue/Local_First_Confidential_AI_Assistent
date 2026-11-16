from typing import List, Optional
from fastapi import APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ..db.database import get_db
from ..conversation.manager import ConversationManager
from ..services.qa import QAService

router = APIRouter(prefix="/conversations", tags=["conversations"])
conversation_manager = ConversationManager()
qa_service = QAService()

class CreateConversationRequest(BaseModel):
    title: Optional[str] = "New Conversation"
    doc_ids: Optional[List[str]] = None

class ConversationResponse(BaseModel):
    id: str
    title: str
    created_at: str
    doc_ids: List[str] = []

class MessageSourceResponse(BaseModel):
    chunk_id: str
    doc_id: str
    doc_name: str
    page: int
    score: float
    snippet: str

class MessageResponse(BaseModel):
    id: str
    role: str
    content: str
    created_at: str
    sources: List[MessageSourceResponse] = []

class AskQuestionRequest(BaseModel):
    question: str = Field(..., min_length=1)
    doc_ids: Optional[List[str]] = None

@router.post("", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
async def create_conversation(req: CreateConversationRequest):
    """Create a new conversation, optionally scoped to documents (FR-5.6)."""
    conv_id = conversation_manager.create_conversation(req.title or "New Conversation", req.doc_ids)
    return ConversationResponse(
        id=conv_id,
        title=req.title or "New Conversation",
        created_at="",
        doc_ids=req.doc_ids or []
    )

@router.get("", response_model=List[ConversationResponse])
async def list_conversations():
    """List all saved conversations."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, title, created_at FROM conversations ORDER BY created_at DESC")
        rows = cursor.fetchall()
        result = []
        for r in rows:
            cursor.execute(
                "SELECT document_id FROM conversation_documents WHERE conversation_id = ?",
                (r["id"],)
            )
            doc_ids = [d["document_id"] for d in cursor.fetchall()]
            result.append(
                ConversationResponse(
                    id=r["id"],
                    title=r["title"],
                    created_at=str(r["created_at"]),
                    doc_ids=doc_ids
                )
            )
        return result

@router.get("/{conversation_id}/messages", response_model=List[MessageResponse])
async def get_messages(conversation_id: str):
    """Retrieve message history with citations (FR-5.6)."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, role, content, created_at FROM messages WHERE conversation_id = ? ORDER BY created_at ASC",
            (conversation_id,)
        )
        msg_rows = cursor.fetchall()
        messages = []

        for m in msg_rows:
            cursor.execute(
                """
                SELECT ms.chunk_id, ms.score, c.document_id, d.name as doc_name, c.page_start, c.text
                FROM message_sources ms
                JOIN chunks c ON ms.chunk_id = c.id
                JOIN documents d ON c.document_id = d.id
                WHERE ms.message_id = ?
                """,
                (m["id"],)
            )
            src_rows = cursor.fetchall()
            sources = [
                MessageSourceResponse(
                    chunk_id=s["chunk_id"],
                    doc_id=s["document_id"],
                    doc_name=s["doc_name"],
                    page=s["page_start"],
                    score=round(s["score"] or 0.0, 4),
                    snippet=s["text"]
                )
                for s in src_rows
            ]

            messages.append(
                MessageResponse(
                    id=m["id"],
                    role=m["role"],
                    content=m["content"],
                    created_at=str(m["created_at"]),
                    sources=sources
                )
            )

        return messages

@router.post("/{conversation_id}/messages")
async def ask_question(conversation_id: str, req: AskQuestionRequest):
    """Ask a question; streamed response (SSE) plus citations (FR-5.1 to FR-5.7)."""
    # Verify conversation exists
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM conversations WHERE id = ?", (conversation_id,))
        if not cursor.fetchone():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error": {"code": "CONVERSATION_NOT_FOUND", "message": "Conversation not found."}}
            )

    stream_generator = qa_service.answer_question_stream(
        conversation_id=conversation_id,
        question=req.question,
        doc_ids=req.doc_ids
    )

    return StreamingResponse(stream_generator, media_type="text/event-stream")
