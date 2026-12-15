import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")


def _get_secret(key: str, default: str = "") -> str:
    val = os.getenv(key)
    if val:
        return val
    try:
        import streamlit as st
        if key in st.secrets:
            return str(st.secrets[key])
    except Exception:
        pass
    return default


@dataclass(frozen=True)
class Settings:
    app_name: str = _get_secret("APP_NAME", "ExamCraft AI")
    database_url: str = _get_secret(
        "DATABASE_URL",
        "postgresql+psycopg2://postgres:postgres@localhost:5432/examcraft_ai",
    )
    gemini_api_key: str = _get_secret("GEMINI_API_KEY", "")
    gemini_model: str = _get_secret("GEMINI_MODEL", "gemini-3.8-flash")
    chroma_persist_dir: str = _get_secret("CHROMA_PERSIST_DIR", "./data/chroma_db")
    embedding_model: str = _get_secret("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
    max_upload_size_mb: int = int(_get_secret("MAX_UPLOAD_SIZE_MB", "20"))
    similarity_warning_threshold: float = float(
        _get_secret("SIMILARITY_WARNING_THRESHOLD", "0.78")
    )


settings = Settings()