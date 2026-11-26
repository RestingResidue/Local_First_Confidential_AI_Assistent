from abc import ABC, abstractmethod
from typing import Iterator, List, Optional
from .models import Page, Chunk, Hit

class DocumentParser(ABC):
    """Abstract interface for extracting pages and text from documents."""
    
    @abstractmethod
    def parse(self, path: str, **kwargs) -> List[Page]:
        """Extract text from the specified document path into Page objects."""
        pass

class Chunker(ABC):
    """Abstract interface for splitting pages into discrete chunks."""
    
    @abstractmethod
    def chunk(self, pages: List[Page], document_id: str) -> List[Chunk]:
        """Splits document pages into sized chunks preserving page numbers."""
        pass

class Embedder(ABC):
    """Abstract interface for generating dense vector embeddings."""
    
    @abstractmethod
    def embed(self, texts: List[str]) -> List[List[float]]:
        """Converts text passages or queries to float vectors."""
        pass

class VectorStore(ABC):
    """Abstract interface for local vector storage and nearest neighbor retrieval."""
    
    @abstractmethod
    def add(self, chunks: List[Chunk], vectors: List[List[float]]) -> None:
        """Stores vectors and links them to chunk metadata."""
        pass

    @abstractmethod
    def search(
        self,
        vector: List[float],
        k: int = 5,
        doc_ids: Optional[List[str]] = None
    ) -> List[Hit]:
        """Retrieves top-k closest chunks, optionally filtered by document IDs."""
        pass

    @abstractmethod
    def delete_document(self, doc_id: str) -> None:
        """Removes all vectors and records associated with the document."""
        pass

class LLM(ABC):
    """Abstract interface for local LLM inference with token streaming."""
    
    @abstractmethod
    def generate(self, prompt: str, **opts) -> Iterator[str]:
        """Streams generated tokens from the prompt and options."""
        pass
