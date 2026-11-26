from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BASE_DIR / "data"

class Settings(BaseSettings):
    # Host & Security (Strict Localhost - NFR-3.x / D14)
    HOST: str = "127.0.0.1"
    PORT: int = 8000
    DEBUG: bool = False

    # Storage Paths (Local File Layout - Section 5.6)
    BASE_DATA_DIR: Path = DATA_DIR
    DOCUMENTS_DIR: Path = DATA_DIR / "documents"
    VECTOR_INDEX_DIR: Path = DATA_DIR / "vector_index"
    SQLITE_DB_PATH: Path = DATA_DIR / "app.db"
    MODELS_DIR: Path = DATA_DIR / "models"

    # Ingestion & Chunking (D4, D5)
    CHUNK_SIZE: int = 700
    CHUNK_OVERLAP: int = 100

    # OCR Settings (Local fallback for scanned/vectorized PDFs)
    ENABLE_OCR: bool = True
    OCR_MIN_CHARS_PER_PAGE: int = 100
    OCR_DPI: int = 150

    # Embeddings (D6)
    EMBEDDING_MODEL_NAME: str = "all-MiniLM-L6-v2"  # or BAAI/bge-small-en-v1.5
    EMBEDDING_DEVICE: str = "cpu"

    # Vector Store & Search (D7, D10)
    VECTOR_STORE_BACKEND: str = "chroma"  # "chroma" or "faiss"
    DEFAULT_TOP_K: int = 5
    ENABLE_HYBRID_BM25: bool = True

    # Local LLM Runtime (D9)
    LLM_BACKEND: str = "ollama"  # "ollama" or "llama_cpp"
    OLLAMA_BASE_URL: str = "http://127.0.0.1:11434"
    OLLAMA_MODEL: str = "llama3.2:3b"
    LLAMA_CPP_MODEL_PATH: str = ""

    # Compliance Disclaimer (NFR-7.1)
    DISCLAIMER: str = (
        "AI-generated output. For informational purposes only; "
        "not professional legal, medical, or financial advice."
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

settings = Settings()

# Ensure required local directories exist
settings.DOCUMENTS_DIR.mkdir(parents=True, exist_ok=True)
settings.VECTOR_INDEX_DIR.mkdir(parents=True, exist_ok=True)
settings.MODELS_DIR.mkdir(parents=True, exist_ok=True)
