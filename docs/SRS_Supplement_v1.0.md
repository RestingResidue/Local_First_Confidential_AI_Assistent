# Local-First Confidential AI Assistant
## Software Requirements Supplement (SRS Supplement)
**Document Version:** 1.0  
**Project Type:** Software Engineering Project  
**System:** Local-First Confidential AI Assistant  

### Prepared By:
- Arunav Mahanta (CSM25004)
- Devarshi Mahanta (CSM25005)
- Angshuman Kalita (CSM25040)

---

## Technical Documentation
Companion to SRS v1.0. Covers requirements, architecture, design decisions, modularity, API and data design, and version control.

---

## 1. Requirements Documentation

### 1.1 Purpose and Scope
The system is a locally running assistant that lets a single user upload confidential PDFs, then summarize them and ask questions about them. All processing (extraction, embedding, retrieval, LLM inference) runs on the user's own machine, so document content is not sent to public AI services. The initial version covers PDF upload, text extraction, chunking, local embeddings, local vector retrieval, RAG-based summarization and question answering, follow-up questions, source/page references, local storage, a basic UI, and performance/accuracy evaluation.

### 1.2 Stakeholders and Users
| Stakeholder | Interest |
| :--- | :--- |
| End user (individual) | Private, easy document Q&A and summaries |
| Development team | Clear, testable, modular requirements |
| Evaluators / course staff | Measurable success criteria and evaluation |

### 1.3 Functional Requirements
| Group | ID | Requirement (short form) |
| :--- | :--- | :--- |
| **Upload and management** | FR-1.1 | Upload supported documents |
| | FR-1.2 | Validate document format |
| | FR-1.3 | Store metadata: name, upload date, status |
| **Processing and indexing** | FR-2.1 | Extract text |
| | FR-2.2 | Split text into chunks |
| | FR-2.3 | Generate embeddings for chunks |
| | FR-2.4 | Store embeddings in the configured vector DB |
| | FR-2.5 | Link each vector to source document and metadata |
| | FR-2.6 | Report an error when processing fails |
| **Semantic search** | FR-3.1 | Natural-language search queries |
| | FR-3.2 | Embed the query |
| | FR-3.3 | Retrieve semantically similar chunks |
| | FR-3.4 | Show source document for each result |
| | FR-3.5 | Open a document from search results |
| | FR-3.6 | Keyword search where applicable |
| **Summarization** | FR-4.1 | Request a summary of a document |
| | FR-4.2 | Retrieve relevant content before summarizing |
| | FR-4.3 | Generate summary with the local model |
| | FR-4.4 | Never send content to a public AI service |
| | FR-4.5 | Show the source document for the summary |
| | FR-4.6 | Selectable summary mode (brief/detailed) |
| **Question answering** | FR-5.1 | Ask questions about uploaded documents |
| | FR-5.2 | Retrieve relevant sections |
| | FR-5.3 | Pass retrieved content to the local model as context |
| | FR-5.4 | Answer based on retrieved content |
| | FR-5.5 | Identify source document/section where feasible |

#### Proposed additions:
| ID | Proposed requirement |
| :--- | :--- |
| FR-5.6 | The system shall maintain conversation history so follow-up questions are resolved in context. |
| FR-5.7 | The system shall return page numbers with each cited source chunk. |
| FR-1.4 | The system shall allow users to delete a document and all its derived data (chunks, vectors, conversations). |

### 1.4 Non-Functional Requirements
| Category | IDs | Summary |
| :--- | :--- | :--- |
| **Performance** | NFR-1.1 to 1.4 | Acceptable search latency; non-blocking indexing; progress reporting; AI latency depends on hardware/model |
| **Reliability** | NFR-2.1, 2.2 | Graceful failure recovery; one failed document must not lose others in a batch |
| **Confidentiality** | NFR-3.1, 3.2 | No uploads to public AI services; local inference only |
| **Usability** | NFR-4.1 to 4.4 | No AI expertise needed; natural-language queries; clear errors; responsive UI |
| **Maintainability** | NFR-5.1 to 5.4 | Modular; replaceable LLM; replaceable vector DB |
| **Scalability** | NFR-6.1, 6.2 | Grow document count without architectural change |
| **Compliance** | NFR-7.1 | Never present summaries as legal, medical, or financial advice |

### 1.5 Constraints and Assumptions
1. PDF is the primary input; scanned PDFs (OCR) may not be fully supported in v1.
2. Single-user, runs on the user's own computer; no authentication or access control in v1.
3. Performance depends on the user's CPU/GPU/RAM and chosen model; CPU-only latency may be high.
4. No continuous internet connection required for normal operation; no mandatory proprietary cloud AI APIs.
5. Protecting the host OS or a compromised machine is out of scope.
6. Answer quality depends on both retrieval quality and the local LLM.

### 1.6 Success Criteria (Acceptance)
| Criterion | Metric | Suggested target |
| :--- | :--- | :--- |
| Retrieval quality | Recall@5 on a hand-labelled question set | at least 0.8 |
| Answer quality | Faithfulness / correctness rated on a rubric | at least 80% acceptable |
| Search latency | Time from query to ranked results | under 2 s |
| Answer latency | Time to first token | under 10 s on target laptop |
| Privacy | Outbound network traffic during use | zero document-related requests |
| Indexing | 100-page PDF indexed | under 3 min, UI stays responsive |

### 1.7 Requirements Traceability
| Requirement | Module | Test type |
| :--- | :--- | :--- |
| FR-1.x | Web UI, Document Service, SQLite metadata | Unit and integration |
| FR-2.x | Document Processing, Embedding, Vector Retrieval | Unit and integration |
| FR-3.x | Embedding, Vector Retrieval (plus keyword index) | Integration, retrieval evaluation |
| FR-4.x | Retrieval, LLM, Summarization Service | Integration, human evaluation |
| FR-5.x | Retrieval, LLM, Conversation Manager | Integration, RAG evaluation |
| NFR-1.x | Background job queue, UI progress | Performance tests |
| NFR-2.x | Job runner error handling | Fault-injection tests |
| NFR-3.x | All modules (no external calls) | Network-traffic audit |
| NFR-5.x | Interfaces and adapters | Swap tests (replace LLM/vector DB) |

---

## 2. System Architecture

### 2.1 Architectural Style
A modular, layered Retrieval-Augmented Generation (RAG) application running entirely on one machine. A local backend exposes a REST API; a browser-based UI talks to it over localhost. All heavy components (embedding model, vector store, LLM) are local and sit behind interfaces.

### 2.2 Component Diagram
```
+---------------------------------------------------------------+
|                       User Interface (UI)                     |
|   Upload | Document list | Summary | Chat | Source references   |
+-------------------------------+-------------------------------+
                                | HTTP/JSON (localhost only)
+-------------------------------v-------------------------------+
|                        Backend API Layer                       |
+--------+-----------+-----------+-----------+-----------+------+
         |           |           |           |           |
+--------v---+ +-----v------+ +--v---------+ +v---------+ +v-----------+
| Document   | | Embedding  | | Vector     | | Local LLM| | Conversation|
| Processing | | Module     | | Retrieval  | | Module   | | Manager     |
+--------+---+ +-----+------+ +--+---------+ +-----+----+ +------+------+
         |           |           |                 |             |
+--------v-----------v-----------v-----------------v-------------v------+
|                          Local Storage                                 |
|  Original PDFs | SQLite metadata | Vector index | Conversations       |
+------------------------------------------------------------------------+
```

### 2.3 Module Responsibilities
- **User Interface**: PDF upload, summary requests, question input, conversation display, source references.
- **Document Processing**: PDF reading, text extraction, page identification, cleaning, chunking.
- **Embedding**: Convert chunks and queries to vectors.
- **Vector Retrieval**: Store vectors locally; return the top-k most relevant chunks.
- **Local LLM**: Generate responses from question plus retrieved context.
- **Conversation Manager**: Keep context for follow-ups, rewrite follow-ups into standalone queries.
- **Local Storage**: Persist documents, indexes, metadata, conversations.

### 2.4 Key Data Flows
- **Indexing Flow**: Upload -> Validate -> Save to storage -> Background job extracts per page -> Chunk -> Embed -> Store in Vector DB & SQLite.
- **Question Answering Flow**: User query -> Standalone query rewrite -> Embed -> Dense + BM25 Hybrid Retrieval -> Context assembly -> Local LLM streaming answer -> SSE token stream + Citations.
- **Summarization Flow**: Direct prompt or Map-Reduce summarization for long documents -> Return summary + disclaimer.

---

## 3. Design Decisions
| # | Decision | Choice | Rationale | Alternatives |
| :--- | :--- | :--- | :--- | :--- |
| D1 | Overall pattern | RAG with a local LLM | Meets FR-4/FR-5 and keeps content local | Fine-tuning |
| D2 | Backend language | Python | Strongest ecosystem for PDF, embeddings, LLM tooling | Node.js, Go |
| D3 | API framework | FastAPI | Typed, auto-generated OpenAPI docs, async, streaming | Flask |
| D4 | PDF extraction | PyMuPDF (fitz) | Fast, page-aware, good text extraction | pdfplumber, pypdf |
| D5 | Chunking | Recursive text splitting (500-800 tokens, 10-15% overlap) | Balances context and retrieval precision; page tracking | Semantic chunking |
| D6 | Embedding model | Small local sentence-embedding model (MiniLM / bge-small) | CPU-friendly, small footprint | Larger multilingual models |
| D7 | Vector store | Chroma or FAISS behind VectorStore interface | Embedded, disk-persisted, no external daemon required | Qdrant, LanceDB |
| D8 | Metadata DB | SQLite | Zero-configuration, ACID, single-file | PostgreSQL |
| D9 | LLM runtime | Ollama or llama.cpp serving quantized 3B-8B model | Runs on consumer hardware; HTTP API; easy swap | LM Studio, vLLM |
| D10 | Retrieval strategy | Dense vector search + BM25 keyword search | Hybrid improves exact-term and keyword matches | Dense only |
| D11 | Indexing execution | Background worker with job status polling | Non-blocking UI (NFR-1.2, NFR-1.3) | Synchronous |
| D12 | UI | Browser SPA (React) or Streamlit | Responsive, local execution | Desktop shell (Tauri/Electron) |
| D13 | Packaging | Docker Compose / Python venv fallback | Reproducible packaging (NFR-5.4) | Native installers |
| D14 | Privacy posture | No outbound calls; localhost-only binding; no telemetry | Zero data leakage (NFR-3.x) | None |

---

## 4. API and Data Specifications

### 4.1 REST Endpoints
- `POST /documents`: Upload PDF (multipart)
- `GET /documents`: List uploaded documents
- `GET /documents/{doc_id}`: Document details & status
- `GET /documents/{doc_id}/file`: Download/view original PDF
- `DELETE /documents/{doc_id}`: Delete document, chunks, vectors
- `GET /jobs/{job_id}`: Indexing progress & status
- `POST /search`: Semantic and keyword search
- `POST /documents/{doc_id}/summary`: Generate summary (brief/detailed)
- `POST /conversations`: Start conversation (scoped to docs)
- `GET /conversations/{id}`: Conversation message history
- `POST /conversations/{id}/messages`: Query with streamed response + citations
- `GET /health`: Healthcheck for backend, DB, vector store, LLM runtime
- `GET /config`: Active model and retrieval settings

### 4.2 SQLite Schema
- `documents`: `(id, name, file_path, file_hash, page_count, uploaded_at, status, error_message)`
- `chunks`: `(id, document_id, chunk_index, page_start, page_end, text, token_count)`
- `jobs`: `(id, document_id, state, stage, progress, error, created_at, finished_at)`
- `conversations`: `(id, title, created_at)`
- `conversation_documents`: `(conversation_id, document_id)`
- `messages`: `(id, conversation_id, role, content, created_at)`
- `message_sources`: `(message_id, chunk_id, score)`
- `settings`: `(key, value)`
- `chunks_fts`: FTS5 virtual table for BM25 keyword search
