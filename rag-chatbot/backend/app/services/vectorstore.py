from google import genai
from langchain_chroma import Chroma
from langchain_core.embeddings import Embeddings

from app.core.config import settings

# Shared ChromaDB contract used by both IndexService (Person 1) and ChatService (Person 2)
COLLECTION_NAME = "customer_support_docs"
METADATA_FILENAME_KEY = "filename"
METADATA_PAGE_KEY = "page"
METADATA_FILE_HASH_KEY = "file_hash"


class GeminiEmbeddings(Embeddings):
    """LangChain-compatible wrapper around the official Google GenAI SDK embeddings."""

    def __init__(self, model: str, api_key: str | None = None) -> None:
        self.model = model
        self._client = genai.Client(api_key=api_key or None)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        response = self._client.models.embed_content(
            model=self.model,
            contents=texts,
        )
        return [list(item.values) for item in response.embeddings]

    def embed_query(self, text: str) -> list[float]:
        response = self._client.models.embed_content(
            model=self.model,
            contents=text,
        )
        return list(response.embeddings[0].values)


def get_embeddings() -> GeminiEmbeddings:
    """Create the shared Gemini embeddings instance."""
    return GeminiEmbeddings(
        model=settings.gemini_embedding_model,
        api_key=settings.gemini_api_key or None,
    )


def get_vectorstore() -> Chroma:
    """Return a Chroma vectorstore handle pointing to the shared collection."""
    return Chroma(
        collection_name=COLLECTION_NAME,
        embedding_function=get_embeddings(),
        persist_directory=settings.chroma_persist_dir,
    )
