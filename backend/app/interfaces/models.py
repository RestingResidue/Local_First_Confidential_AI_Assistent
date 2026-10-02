from dataclasses import dataclass
from typing import Optional, Dict, Any

@dataclass
class Page:
    """Represents an extracted page from a document."""
    number: int
    text: str
    metadata: Optional[Dict[str, Any]] = None

@dataclass
class Chunk:
    """Represents a discrete text chunk mapped to source document & page range."""
    id: str
    document_id: str
    chunk_index: int
    page_start: int
    page_end: int
    text: str
    token_count: int = 0
    metadata: Optional[Dict[str, Any]] = None

@dataclass
class Hit:
    """Represents a retrieval match with relevance score and metadata."""
    chunk_id: str
    doc_id: str
    doc_name: str
    page_start: int
    page_end: int
    score: float
    snippet: str
    metadata: Optional[Dict[str, Any]] = None
