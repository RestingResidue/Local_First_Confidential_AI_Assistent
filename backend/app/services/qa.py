import json
from typing import Iterator, List, Optional, Dict, Any
from .retrieval import RetrievalService
from ..conversation.manager import ConversationManager
from ..interfaces.contracts import LLM
from ..adapters.ollama_llm import OllamaLLM
from ..config import settings

class QAService:
    """Orchestrates RAG question answering, prompt construction, citations, and streaming."""

    def __init__(
        self,
        retrieval_service: Optional[RetrievalService] = None,
        conversation_manager: Optional[ConversationManager] = None,
        llm: Optional[LLM] = None
    ):
        self.retrieval_service = retrieval_service or RetrievalService()
        self.conversation_manager = conversation_manager or ConversationManager()
        self.llm = llm or OllamaLLM()

    def build_prompt(self, question: str, hits: List[Any], history: List[Dict[str, str]]) -> str:
        system_instruction = (
            "You are a helpful, confidential local AI assistant. Answer the user's question STRICTLY "
            "based on the provided context below. If the context does not contain the answer, "
            "explicitly state: 'I cannot find the answer to this question in the provided documents.' "
            "Do NOT speculate, guess, or use external knowledge not present in the context.\n"
            "Cite your sources where relevant using the [doc: <document_name>, page: <page_number>] tags.\n\n"
        )

        context_blocks = []
        for hit in hits:
            block = f"[doc: {hit.doc_name}, page: {hit.page_start}]\n{hit.snippet}\n"
            context_blocks.append(block)

        context_str = "\n".join(context_blocks)

        prompt = f"{system_instruction}CONTEXT:\n{context_str}\n\n"

        if history:
            prompt += "PREVIOUS CONVERSATION:\n"
            for msg in history:
                prompt += f"{msg['role'].capitalize()}: {msg['content']}\n"
            prompt += "\n"

        prompt += f"QUESTION: {question}\nANSWER:"
        return prompt

    def answer_question_stream(
        self,
        conversation_id: str,
        question: str,
        doc_ids: Optional[List[str]] = None
    ) -> Iterator[str]:
        """Yields SSE events: token tokens, and a final citations + message payload."""
        # Save user message
        self.conversation_manager.add_message(conversation_id, "user", question)

        # Scoped docs: if none passed explicitly, check conversation scoped docs
        if not doc_ids:
            doc_ids = self.conversation_manager.get_conversation_documents(conversation_id)

        # Get recent history
        history = self.conversation_manager.get_recent_history(conversation_id, limit=4)
        # Previous history excludes the just-added question
        prior_history = history[:-1] if len(history) > 1 else []

        # Contextualize query if there is history
        standalone_query = self.conversation_manager.contextualize_query(question, prior_history)

        # Retrieve relevant chunks
        hits = self.retrieval_service.search_hybrid(
            query=standalone_query,
            k=settings.DEFAULT_TOP_K,
            doc_ids=doc_ids if doc_ids else None
        )

        # Build grounded prompt
        prompt = self.build_prompt(question, hits, prior_history)

        full_answer = []
        try:
            # Stream response tokens
            for token in self.llm.generate(prompt):
                full_answer.append(token)
                yield f"data: {json.dumps({'type': 'token', 'content': token})}\n\n"
        except ConnectionError:
            yield f"data: {json.dumps({'type': 'error', 'message': f'Could not connect to Ollama at {settings.OLLAMA_BASE_URL}. Please ensure the Ollama service is running locally (e.g. run \"ollama run {settings.OLLAMA_MODEL}\" in your terminal).'})}\n\n"
            return
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'message': f'LLM inference error: {str(e)}'})}\n\n"
            return

        if not full_answer:
            yield f"data: {json.dumps({'type': 'error', 'message': f'No response generated from the model. Please verify Ollama is running and has model \"{settings.OLLAMA_MODEL}\" downloaded.'})}\n\n"
            return

        complete_response = "".join(full_answer)

        # Save assistant message & link citations
        assistant_msg_id = self.conversation_manager.add_message(conversation_id, "assistant", complete_response)
        citations_data = [
            {
                "chunk_id": h.chunk_id,
                "doc_id": h.doc_id,
                "doc_name": h.doc_name,
                "page": h.page_start,
                "score": round(h.score, 4),
                "snippet": h.snippet
            }
            for h in hits
        ]
        self.conversation_manager.link_sources(assistant_msg_id, citations_data)

        # Emit final citations event
        citation_payload = {
            "type": "citations",
            "message_id": assistant_msg_id,
            "sources": citations_data,
            "disclaimer": settings.DISCLAIMER
        }
        yield f"data: {json.dumps(citation_payload)}\n\n"
