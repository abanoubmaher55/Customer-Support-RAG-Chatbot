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
    chroma_persist_dir: str = _resolve_chroma_dir()
    cors_origins: list[str] = [
        origin.strip()
        for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:3001").split(",")
        if origin.strip()
    ]


settings = Settings()
