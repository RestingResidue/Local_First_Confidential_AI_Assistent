import fitz  # PyMuPDF
from typing import List
from ..interfaces.models import Page
from ..interfaces.contracts import DocumentParser

class PyMuPDFParser(DocumentParser):
    """PDF parser implementation using PyMuPDF."""

    def parse(self, path: str) -> List[Page]:
        doc = fitz.open(path)
        pages: List[Page] = []
        has_text = False

        for page_idx in range(len(doc)):
            page = doc[page_idx]
            text = page.get_text("text").strip()
            if text:
                has_text = True
            pages.append(
                Page(
                    number=page_idx + 1,
                    text=text,
                    metadata={"page_number": page_idx + 1}
                )
            )
        doc.close()

        if not has_text and len(pages) > 0:
            raise ValueError(
                "No extractable text found in this PDF. The document may be scanned or image-only."
            )

        return pages
