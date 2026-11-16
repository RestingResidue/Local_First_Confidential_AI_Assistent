from backend.app.interfaces.models import Page
from backend.app.adapters.recursive_chunker import RecursiveChunker

def test_recursive_chunker_basic():
    chunker = RecursiveChunker(chunk_size=100, chunk_overlap=20)
    pages = [
        Page(number=1, text="This is page 1 with some initial confidential text. " * 3),
        Page(number=2, text="This is page 2 with subsequent financial clauses and terms. " * 3)
    ]
    chunks = chunker.chunk(pages, document_id="doc_test_1")

    assert len(chunks) > 0
    assert all(c.document_id == "doc_test_1" for c in chunks)
    # Check page mapping
    page_1_chunks = [c for c in chunks if c.page_start == 1]
    page_2_chunks = [c for c in chunks if c.page_start == 2]

    assert len(page_1_chunks) > 0
    assert len(page_2_chunks) > 0
    assert all(len(c.text) > 0 for c in chunks)
