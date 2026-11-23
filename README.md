# Local-First Confidential AI Assistant

[![System](https://img.shields.io/badge/System-Local--First%20RAG-brightgreen)](#)
[![Python](https://img.shields.io/badge/Python-3.10%2B-blue)](#)
[![FastAPI](https://img.shields.io/badge/Framework-FastAPI-teal)](#)
[![Confidentiality](https://img.shields.io/badge/Privacy-100%25%20On--Device-red)](#)

A locally running, privacy-first Retrieval-Augmented Generation (RAG) assistant for confidential PDF documents. All processing—including text extraction, chunking, vector embedding, similarity retrieval, and LLM generation—runs strictly on the user's local machine with **zero external API calls**.

---

## 👥 Authors
- **Arunav Mahanta** (CSM25004)
- **Devarshi Mahanta** (CSM25005)
- **Angshuman Kalita** (CSM25040)

**Project Type**: Software Engineering Project (Semester 3)  
**Specification**: [SRS Supplement v1.0](docs/SRS_Supplement_v1.0.md)

---

## 🏗️ Architecture & Component Overview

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

### Key Technical Decisions
| Component | Choice | Rationale |
| :--- | :--- | :--- |
| **Backend** | Python + FastAPI | Async streaming, typed OpenAPI specs, robust AI ecosystem |
| **PDF Extraction** | PyMuPDF (`fitz`) | High-speed, page-accurate extraction |
| **Chunking** | Recursive text splitting | ~700 tokens, 10-15% overlap, exact page mapping |
| **Embeddings** | `sentence-transformers` | Compact `all-MiniLM-L6-v2` runs efficiently on CPU |
| **Vector DB** | ChromaDB (embedded) | Single-process, disk-persisted vector store |
| **Metadata DB** | SQLite (WAL + FTS5) | Single-file transactional database with BM25 full-text search |
| **Hybrid Search** | Vector + BM25 (RRF) | Merges semantic similarity with exact keyword lookup |
| **Local LLM** | Ollama (`llama3.2:3b`) | Quantized on-device inference via HTTP streaming |

---

## 📁 Repository Layout

```
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI routers (documents, jobs, search, summaries, conversations)
│   │   ├── services/       # Ingestion, hybrid retrieval, summarization, QA orchestration
│   │   ├── interfaces/     # Abstract base contracts (DocumentParser, Chunker, Embedder, VectorStore, LLM)
│   │   ├── adapters/       # Concrete adapters (PyMuPDF, Chroma, SentenceTransformers, Ollama)
│   │   ├── conversation/   # Chat state & follow-up query rewriting
│   │   ├── db/             # SQLite connection, schema, FTS5 virtual table
│   │   ├── config.py       # Configuration settings
│   │   └── main.py         # Application entry point & static UI mounting
│   ├── tests/              # Unit & integration tests
│   └── requirements.txt    # Backend dependencies
├── frontend/               # Local browser UI (HTML5, Vanilla JS, CSS)
├── eval/                   # Evaluation benchmark scripts and test datasets
├── docs/                   # SRS Supplement v1.0 and Architecture Decision Records (ADRs)
│   └── adr/                # 0001, 0002, etc.
├── compose.yaml            # Docker Compose container configuration
├── Dockerfile              # Backend container definition
└── .gitignore              # Strict privacy rules preventing user data / vector indices from leaking
```

---

## 🚀 Quickstart Guide

### Option 1: Native Local Run (Recommended for Dev)

#### 1. Prerequisites
- **Python 3.10+**
- **Ollama** installed and running locally:
  ```bash
  # Start Ollama and pull the recommended 3B model
  ollama run llama3.2:3b
  ```

#### 2. Virtual Environment Setup
```bash
# Create and activate virtual environment
python -m venv .venv

# Windows:
.venv\Scripts\activate

# Linux/macOS:
source .venv/bin/activate

# Install dependencies
pip install -r backend/requirements.txt
```

#### 3. Start the Local Server
```bash
uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload
```

#### 4. Open the Web App
Open your browser and navigate to:
👉 **[http://127.0.0.1:8000/ui/](http://127.0.0.1:8000/ui/)**  
*(Interactive Swagger API docs available at `http://127.0.0.1:8000/docs`)*

---

### Option 2: Docker Compose
```bash
docker compose up --build
```

---

## 🧪 Running Tests & Evaluation

### 1. Run Unit Tests
```bash
pytest backend/tests/
```

### 2. Run Retrieval Evaluation Benchmark
```bash
python eval/evaluate_retrieval.py
```

---

## 🔒 Confidentiality & Privacy Guarantee
In compliance with **NFR-3.1** and **NFR-3.2**:
- The backend binds **only to localhost (`127.0.0.1`)**.
- Zero telemetry, analytics, or outbound internet calls during document processing.
- The `.gitignore` is configured to ensure no user PDFs (`data/documents/`), vector indexes (`data/vector_index/`), SQLite databases (`data/app.db`), or model weights (`models/`) are ever committed to version control.
