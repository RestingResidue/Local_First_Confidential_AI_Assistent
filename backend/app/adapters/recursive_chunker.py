import uuid
from typing import List
from ..interfaces.models import Page, Chunk
from ..interfaces.contracts import Chunker
from ..config import settings

class RecursiveChunker(Chunker):
    """Recursive text chunker maintaining page-number citations."""

    def __init__(self, chunk_size: int = settings.CHUNK_SIZE, chunk_overlap: int = settings.CHUNK_OVERLAP):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def _split_text(self, text: str) -> List[str]:
        if len(text) <= self.chunk_size:
            return [text] if text.strip() else []

        separators = ["\n\n", "\n", ". ", "? ", "! ", " ", ""]
        return self._recursive_split(text, separators)

    def _recursive_split(self, text: str, separators: List[str]) -> List[str]:
        final_chunks: List[str] = []
        if not separators:
            return [text[i:i + self.chunk_size] for i in range(0, len(text), self.chunk_size - self.chunk_overlap)]

        sep = separators[0]
        splits = text.split(sep) if sep else list(text)
        current_chunk: List[str] = []
        current_len = 0

        for piece in splits:
            piece_len = len(piece) + (len(sep) if current_chunk else 0)
            if piece_len > self.chunk_size and len(separators) > 1:
                # Need finer splitting
                if current_chunk:
                    joined = sep.join(current_chunk)
                    if joined.strip():
                        final_chunks.append(joined)
                    current_chunk = []
                    current_len = 0
                sub_chunks = self._recursive_split(piece, separators[1:])
                final_chunks.extend(sub_chunks)
            elif current_len + piece_len <= self.chunk_size:
                current_chunk.append(piece)
                current_len += piece_len
            else:
                if current_chunk:
                    joined = sep.join(current_chunk)
                    if joined.strip():
                        final_chunks.append(joined)
                current_chunk = [piece]
                current_len = len(piece)

        if current_chunk:
            joined = sep.join(current_chunk)
            if joined.strip():
                final_chunks.append(joined)

        return final_chunks

    def chunk(self, pages: List[Page], document_id: str) -> List[Chunk]:
        chunks: List[Chunk] = []
        chunk_idx = 0

        for page in pages:
            if not page.text.strip():
                continue

            page_splits = self._split_text(page.text)
            for split in page_splits:
                if not split.strip():
                    continue

                chunk_id = f"chk_{document_id}_{chunk_idx}_{uuid.uuid4().hex[:6]}"
                approx_tokens = len(split.split())
                chunks.append(
                    Chunk(
                        id=chunk_id,
                        document_id=document_id,
                        chunk_index=chunk_idx,
                        page_start=page.number,
                        page_end=page.number,
                        text=split.strip(),
                        token_count=approx_tokens,
                        metadata={
                            "doc_id": document_id,
                            "page_start": page.number,
                            "page_end": page.number,
                            "chunk_index": chunk_idx,
                        }
                    )
                )
                chunk_idx += 1

        return chunks
