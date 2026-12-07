import threading

from google.genai import types
from langchain_chroma import Chroma
from langchain_core.embeddings import Embeddings

from app.core.config import settings
from app.core.gemini import clear_gemini_client_cache, get_gemini_client

# Shared ChromaDB contract used by both IndexService (Person 1) and ChatService (Person 2)
COLLECTION_NAME = "customer_support_docs"
METADATA_FILENAME_KEY = "filename"
METADATA_PAGE_KEY = "page"
METADATA_FILE_HASH_KEY = "file_hash"
METADATA_COMPANY_ID_KEY = "company_id"
METADATA_DOCUMENT_ID_KEY = "document_id"

DOCUMENT_TASK_TYPE = "RETRIEVAL_DOCUMENT"
QUERY_TASK_TYPE = "RETRIEVAL_QUERY"

_cache_lock = threading.RLock()
_embeddings_cache: dict[tuple[str, str | None], "GeminiEmbeddings"] = {}
_vectorstore_cache: dict[tuple[str, str, str, str | None], Chroma] = {}


class GeminiEmbeddings(Embeddings):
    """LangChain-compatible wrapper around the official Google GenAI SDK embeddings."""

    def __init__(
        self,
        model: str,
        api_key: str | None = None,
        document_task_type: str = DOCUMENT_TASK_TYPE,
        query_task_type: str = QUERY_TASK_TYPE,
    ) -> None:
        self.model = model
        self.document_task_type = document_task_type
        self.query_task_type = query_task_type
        self._client = get_gemini_client(api_key)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        response = self._client.models.embed_content(
            model=self.model,
            contents=texts,
            config=types.EmbedContentConfig(task_type=self.document_task_type),
        )
        return [list(item.values) for item in response.embeddings]

    def embed_query(self, text: str) -> list[float]:
        response = self._client.models.embed_content(
            model=self.model,
            contents=text,
            config=types.EmbedContentConfig(task_type=self.query_task_type),
        )
        return list(response.embeddings[0].values)


def get_embeddings() -> GeminiEmbeddings:
    """Return a cached shared GeminiEmbeddings instance for the current settings."""
    model = settings.gemini_embedding_model
    api_key = settings.gemini_api_key or None
    cache_key = (model, api_key)
    with _cache_lock:
        embeddings = _embeddings_cache.get(cache_key)
        if embeddings is None:
            embeddings = GeminiEmbeddings(model=model, api_key=api_key)
            _embeddings_cache[cache_key] = embeddings
        return embeddings


def get_vectorstore() -> Chroma:
    """Return a cached Chroma vectorstore handle pointing to the shared collection."""
    model = settings.gemini_embedding_model
    api_key = settings.gemini_api_key or None
    persist_dir = settings.chroma_persist_dir
    cache_key = (COLLECTION_NAME, persist_dir, model, api_key)
    with _cache_lock:
        vectorstore = _vectorstore_cache.get(cache_key)
        if vectorstore is None:
            vectorstore = Chroma(
                collection_name=COLLECTION_NAME,
                embedding_function=get_embeddings(),
                persist_directory=persist_dir,
            )
            _vectorstore_cache[cache_key] = vectorstore
        return vectorstore


def clear_vectorstore_cache() -> None:
    """Clear cached embeddings, Chroma handles, and shared GenAI clients."""
    with _cache_lock:
        _vectorstore_cache.clear()
        _embeddings_cache.clear()
    clear_gemini_client_cache()
