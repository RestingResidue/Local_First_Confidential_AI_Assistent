# ADR 0001: RAG Architecture and Core Tech Stack

## Status
Accepted

## Context
The project requires building a completely local, single-user confidential AI assistant to summarize and answer questions about confidential PDF documents. No content can be sent to external cloud APIs or public AI providers (NFR-3.x). Consumer laptop hardware (CPU or moderate GPU) must be accommodated with reasonable response times.

## Decisions
1. **Architecture (D1)**: Use a Retrieval-Augmented Generation (RAG) pattern instead of fine-tuning, keeping memory footprint low and documents easily updatable/deletable.
2. **Backend Language (D2)**: Python 3.10+ due to its mature ecosystem for document parsing, embeddings, vector stores, and LLM tooling.
3. **API Framework (D3)**: FastAPI for typed request/response validation, auto-generated OpenAPI documentation, asynchronous background tasks, and streaming Server-Sent Events (SSE).
4. **PDF Parsing (D4)**: PyMuPDF (`fitz`) for fast, page-aware text extraction and bounding.
5. **Chunking (D5)**: Recursive text splitting (~700 tokens, 100 overlap) maintaining page numbers (`page_start`, `page_end`) per chunk for citations.
6. **Embeddings (D6)**: Sentence-Transformers using compact models (`all-MiniLM-L6-v2` or `bge-small-en-v1.5`) running locally on CPU.
7. **Vector Store (D7)**: ChromaDB embedded behind a modular `VectorStore` interface.
8. **Local LLM Runtime (D9)**: Ollama running quantized 3B models (`llama3.2:3b` or `qwen2.5:3b`) over localhost.

## Consequences
- **Positive**: Strict data confidentiality, zero cloud subscription costs, clear separation of concerns via abstract interfaces.
- **Negative**: Generation latency depends directly on local machine hardware (CPU vs GPU).
