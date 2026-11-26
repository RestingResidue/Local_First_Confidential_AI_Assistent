from typing import List, Optional
from ..db.database import get_db
from ..interfaces.contracts import LLM
from ..adapters.ollama_llm import OllamaLLM
from ..config import settings

class SummarizationService:
    """Document summarization service supporting brief and detailed modes."""

    def __init__(self, llm: Optional[LLM] = None):
        self.llm = llm or OllamaLLM()

    def summarize_document(self, doc_id: str, mode: str = "brief") -> dict:
        """Generates summary for a document using map-reduce or direct prompt."""
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT name, page_count FROM documents WHERE id = ?", (doc_id,))
            doc_row = cursor.fetchone()
            if not doc_row:
                raise ValueError("Document not found")

            doc_name = doc_row["name"]

            # Fetch all chunks for this document ordered by chunk_index
            cursor.execute(
                "SELECT text, page_start FROM chunks WHERE document_id = ? ORDER BY chunk_index ASC",
                (doc_id,)
            )
            chunks = cursor.fetchall()

        if not chunks:
            raise ValueError("No indexed content found for this document.")

        texts = [c["text"] for c in chunks]

        # Guard against empty / near-empty content to prevent LLM hallucinations
        total_text_length = sum(len(t.strip()) for t in texts)
        if total_text_length < 100:
            raise ValueError("Document has insufficient text content to summarize.")

        # Target length & prompt framing based on mode (FR-4.6)
        if mode == "detailed":
            mode_instruction = (
                "Provide a comprehensive, structured summary covering all major sections, "
                "key decisions, obligations, findings, and important details. Use clear markdown headers and bullet points."
            )
        else:
            mode_instruction = (
                "Provide a concise, high-level executive summary in 3-5 concise bullet points, "
                "highlighting only the primary topic and essential takeaways."
            )

        # If document is small (< 8 chunks), summarize directly
        if len(texts) <= 8:
            combined_text = "\n\n".join(texts)
            prompt = (
                f"You are a local confidential AI assistant. Summarize the following document titled '{doc_name}'.\n"
                f"Instruction: {mode_instruction}\n\n"
                f"DOCUMENT CONTENT:\n{combined_text}\n\nSUMMARY:"
            )
            summary_tokens = list(self.llm.generate(prompt))
            summary_text = "".join(summary_tokens).strip()
        else:
            # Map-Reduce for longer documents
            # Step 1 (Map): Summarize chunks in groups
            batch_size = 6
            intermediate_summaries = []
            for i in range(0, len(texts), batch_size):
                batch_text = "\n\n".join(texts[i:i + batch_size])
                map_prompt = (
                    f"Summarize the key points of the following section from '{doc_name}':\n\n"
                    f"{batch_text}\n\nSECTION SUMMARY:"
                )
                tokens = list(self.llm.generate(map_prompt, temperature=0.1))
                intermediate_summaries.append("".join(tokens).strip())

            # Step 2 (Reduce): Combine intermediate summaries into final summary
            joined_intermediates = "\n\n".join(intermediate_summaries)
            reduce_prompt = (
                f"You are a local confidential AI assistant. Synthesize the following section summaries "
                f"of '{doc_name}' into a final unified summary.\n"
                f"Instruction: {mode_instruction}\n\n"
                f"SECTION SUMMARIES:\n{joined_intermediates}\n\nFINAL SUMMARY:"
            )
            summary_tokens = list(self.llm.generate(reduce_prompt))
            summary_text = "".join(summary_tokens).strip()

        return {
            "doc_id": doc_id,
            "doc_name": doc_name,
            "mode": mode,
            "summary": summary_text,
            "disclaimer": settings.DISCLAIMER
        }
