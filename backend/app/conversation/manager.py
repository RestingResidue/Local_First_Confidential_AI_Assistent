import uuid
from typing import List, Dict, Optional
from ..db.database import get_db
from ..interfaces.contracts import LLM
from ..adapters.ollama_llm import OllamaLLM

class ConversationManager:
    """Manages chat sessions, history retrieval, and follow-up query contextualization."""

    def __init__(self, llm: Optional[LLM] = None):
        self.llm = llm or OllamaLLM()

    def create_conversation(self, title: str, doc_ids: Optional[List[str]] = None) -> str:
        conv_id = f"c_{uuid.uuid4().hex[:8]}"
        with get_db() as conn:
            conn.execute("INSERT INTO conversations (id, title) VALUES (?, ?)", (conv_id, title))
            if doc_ids:
                for doc_id in doc_ids:
                    conn.execute(
                        "INSERT INTO conversation_documents (conversation_id, document_id) VALUES (?, ?)",
                        (conv_id, doc_id)
                    )
        return conv_id

    def get_conversation_documents(self, conversation_id: str) -> List[str]:
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT document_id FROM conversation_documents WHERE conversation_id = ?",
                (conversation_id,)
            )
            return [row["document_id"] for row in cursor.fetchall()]

    def get_recent_history(self, conversation_id: str, limit: int = 6) -> List[Dict[str, str]]:
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT role, content
                FROM messages
                WHERE conversation_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (conversation_id, limit)
            )
            rows = cursor.fetchall()
            # Reverse to chronological order
            return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]

    def add_message(self, conversation_id: str, role: str, content: str) -> str:
        msg_id = f"m_{uuid.uuid4().hex[:8]}"
        with get_db() as conn:
            conn.execute(
                "INSERT INTO messages (id, conversation_id, role, content) VALUES (?, ?, ?, ?)",
                (msg_id, conversation_id, role, content)
            )
        return msg_id

    def link_sources(self, message_id: str, sources: List[Dict[str, any]]) -> None:
        with get_db() as conn:
            for src in sources:
                conn.execute(
                    "INSERT INTO message_sources (message_id, chunk_id, score) VALUES (?, ?, ?)",
                    (message_id, src["chunk_id"], src.get("score", 0.0))
                )

    def contextualize_query(self, question: str, history: List[Dict[str, str]]) -> str:
        """Rewrites a follow-up question into a standalone query using conversation context."""
        if not history:
            return question

        prompt = (
            "Given the following chat history and a follow-up question, rewrite the question into "
            "a self-contained standalone search query that can be understood without the chat history.\n"
            "Do NOT answer the question. Only return the rewritten query text.\n\n"
            "Chat History:\n"
        )
        for msg in history:
            prompt += f"{msg['role'].capitalize()}: {msg['content']}\n"

        prompt += f"\nFollow-up Question: {question}\nStandalone Question:"

        try:
            rewritten_tokens = list(self.llm.generate(prompt, temperature=0.0))
            rewritten = "".join(rewritten_tokens).strip()
            return rewritten if rewritten else question
        except Exception:
            # Fallback to original question if LLM rewrite is unavailable
            return question
