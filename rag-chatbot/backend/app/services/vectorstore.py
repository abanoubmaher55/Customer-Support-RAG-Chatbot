from langchain_chroma import Chroma
from langchain_openai import OpenAIEmbeddings

from app.core.config import settings

# Shared ChromaDB contract used by both IndexService (Person 1) and ChatService (Person 2)
COLLECTION_NAME = "customer_support_docs"
METADATA_FILENAME_KEY = "filename"
METADATA_PAGE_KEY = "page"
METADATA_FILE_HASH_KEY = "file_hash"


def get_embeddings() -> OpenAIEmbeddings:
    """Create the shared OpenAI embeddings instance."""
    return OpenAIEmbeddings(
        model=settings.openai_embedding_model,
        api_key=settings.openai_api_key or None,
    )


def get_vectorstore() -> Chroma:
    """Return a Chroma vectorstore handle pointing to the shared collection."""
    return Chroma(
        collection_name=COLLECTION_NAME,
        embedding_function=get_embeddings(),
        persist_directory=settings.chroma_persist_dir,
    )
