import os
from pathlib import Path

from dotenv import load_dotenv

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(_BACKEND_ROOT / ".env.local")


def _resolve_chroma_dir() -> str:
    raw = os.getenv("CHROMA_PERSIST_DIR", "./chroma_data")
    path = Path(raw)
    if not path.is_absolute():
        path = (_BACKEND_ROOT / path).resolve()
    return str(path)


def _resolve_analytics_db() -> str:
    """Question log for the admin analytics; defaults to a file next to the Chroma data."""
    raw = os.getenv("ANALYTICS_DB_PATH")
    if not raw:
        return str(Path(_resolve_chroma_dir()) / "question_log.sqlite3")
    path = Path(raw)
    if not path.is_absolute():
        path = (_BACKEND_ROOT / path).resolve()
    return str(path)


class Settings:
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_embedding_model: str = os.getenv(
        "GEMINI_EMBEDDING_MODEL", "gemini-embedding-001"
    )
    file_allowed_extensions: list[str] = [
        ext.strip().lower()
        for ext in os.getenv("FILE_ALLOWED_EXTENSIONS", ".pdf,.txt,.md").split(",")
        if ext.strip()
    ]
    max_file_size_bytes: int = int(os.getenv("MAX_FILE_SIZE_BYTES", str(10 * 1024 * 1024)))
    gemini_chat_model: str = os.getenv("GEMINI_CHAT_MODEL", "gemini-4-hydrogen")
    chat_top_k: int = int(os.getenv("CHAT_TOP_K", "5"))
    chat_min_relevance_score: float = float(os.getenv("CHAT_MIN_RELEVANCE_SCORE", "0.35"))
    chat_max_history_turns: int = int(os.getenv("CHAT_MAX_HISTORY_TURNS", "6"))
    chat_max_sessions: int = int(os.getenv("CHAT_MAX_SESSIONS", "1000"))
    reranker_enabled: bool = os.getenv("RERANKER_ENABLED", "true").strip().lower() not in {"0", "false", "no", "off"}
    reranker_api_key: str = os.getenv("RERANKER_API_KEY", "")
    reranker_api_url: str = os.getenv("RERANKER_API_URL", "https://api.cohere.com/v2/rerank")
    reranker_model: str = os.getenv("RERANKER_MODEL", "rerank-v5.0-fast")
    reranker_candidates_k: int = int(os.getenv("RERANKER_CANDIDATES_K", "20"))
    reranker_top_n: int = int(os.getenv("RERANKER_TOP_N", "3"))
    reranker_min_score: float = float(os.getenv("RERANKER_MIN_SCORE", "0.1"))
    reranker_timeout_seconds: float = float(os.getenv("RERANKER_TIMEOUT_SECONDS", "10.0"))
    gemini_ocr_model: str = os.getenv("GEMINI_OCR_MODEL", "") or gemini_chat_model
    ocr_enabled: bool = os.getenv("OCR_ENABLED", "true").strip().lower() not in {"0", "false", "no", "off"}
    ocr_min_page_chars: int = int(os.getenv("OCR_MIN_PAGE_CHARS", "20"))
    chroma_persist_dir: str = _resolve_chroma_dir()
    analytics_db_path: str = _resolve_analytics_db()
    database_url: str = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg://rag_user:rag_password@localhost:5432/rag_chatbot",
    )
    db_echo: bool = os.getenv("DB_ECHO", "false").strip().lower() in {"1", "true", "yes", "on"}
    # JWT authentication settings
    jwt_secret_key: str = os.getenv(
        "JWT_SECRET_KEY",
        "dev-only-change-me-in-production-at-least-32-bytes!",
    )
    jwt_algorithm: str = os.getenv("JWT_ALGORITHM", "HS256")
    access_token_expire_minutes: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
    refresh_token_expire_days: int = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "14"))
    # Initial Super Admin bootstrap credentials (used by scripts/seed_super_admin.py)
    super_admin_email: str = os.getenv("SUPER_ADMIN_EMAIL", "superadmin@ragchatbot.com")
    super_admin_password: str = os.getenv("SUPER_ADMIN_PASSWORD", "ChangeMe123!")
    super_admin_name: str = os.getenv("SUPER_ADMIN_NAME", "Platform Super Admin")
    # Question embeddings for topic clustering (Gemini MRL truncation; 768 keeps the log small).
    question_embedding_dim: int = int(os.getenv("QUESTION_EMBEDDING_DIM", "768"))
    cors_origins: list[str] = [
        origin.strip()
        for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:3001").split(",")
        if origin.strip()
    ]


settings = Settings()
