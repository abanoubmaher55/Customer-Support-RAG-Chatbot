import io
import logging
import math
import time
import uuid
from typing import List, Tuple

import openai
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from PyPDF2 import PdfReader

from app.core.config import settings

logger = logging.getLogger(__name__)


class InvalidUploadError(ValueError):
    """Raised when the uploaded file is empty or not a valid PDF (HTTP 400)."""


class EmptyDocumentError(ValueError):
    """Raised when a PDF contains no extractable text (HTTP 400)."""


class EmbeddingFailedError(Exception):
    """Raised when the external Gemini embedding call fails (HTTP 502)."""


class StorageError(Exception):
    """Raised when persisting to the vector store fails (HTTP 500)."""


class IndexService:
    """Document indexing pipeline: upload -> chunk -> embed -> store."""

    def index_pdf(self, file_bytes: bytes, filename: str) -> int:
        """Run the full indexing pipeline and return the number of stored chunks."""
        logger.info("Step 1/4: Uploading...")
        self._validate_upload(file_bytes, filename)

        logger.info("Step 2/4: Chunking...")
        documents = self._chunk(file_bytes, filename)

        logger.info("Step 3/4: Embedding...")
        embeddings = self._build_embeddings()

        logger.info("Step 4/4: Storing...")
        return self._store(documents, embeddings)

    @staticmethod
    def _validate_upload(file_bytes: bytes, filename: str) -> None:
        if not file_bytes:
            raise InvalidUploadError("Uploaded file is empty.")
        has_pdf_magic = file_bytes[:4] == b"%PDF"
        has_pdf_ext = filename.lower().endswith(".pdf")
        if not (has_pdf_magic and has_pdf_ext):
            raise InvalidUploadError("Uploaded file is not a valid PDF.")

    def _chunk(self, file_bytes: bytes, filename: str) -> List[Document]:
        try:
            reader = PdfReader(io.BytesIO(file_bytes))
        except Exception as exc:  # noqa: BLE001 - any parse failure means invalid PDF
            raise InvalidUploadError(f"Could not read PDF: {exc}") from exc

        splitter = RecursiveCharacterTextSplitter(
            chunk_size=settings.index_chunk_size,
            chunk_overlap=settings.index_chunk_overlap,
        )

        documents: List[Document] = []
        for page_number, page in enumerate(reader.pages, start=1):
            try:
                text = (page.extract_text() or "").strip()
            except Exception:  # noqa: BLE001 - skip unreadable pages gracefully
                text = ""
            if not text:
                continue
            for chunk in splitter.split_text(text):
                documents.append(
                    Document(
                        page_content=chunk,
                        metadata={"source": filename, "page": page_number},
                    )
                )

        if not documents:
            raise EmptyDocumentError("No extractable text found in the PDF.")
        logger.info("Extracted %d chunks from %d page(s).", len(documents), len(reader.pages))
        return documents

    @staticmethod
    def _build_embeddings() -> GoogleGenerativeAIEmbeddings:
        if not settings.gemini_api_key:
            raise EmbeddingFailedError("GEMINI_API_KEY is not configured.")
        try:
            return GoogleGenerativeAIEmbeddings(
                model=settings.gemini_embedding_model,
                google_api_key=settings.gemini_api_key,
            )
        except Exception as exc:  # noqa: BLE001
            raise EmbeddingFailedError(f"Failed to initialize embeddings: {exc}") from exc

    @staticmethod
    def _deterministic_id(doc: Document, index: int) -> str:
        raw = f"{doc.metadata.get('source')}:{doc.metadata.get('page')}:{index}:{doc.page_content}"
        return str(uuid.uuid5(uuid.NAMESPACE_URL, raw))

    def _store(self, documents: List[Document], embeddings: GoogleGenerativeAIEmbeddings) -> int:
        try:
            vectorstore = Chroma(
                collection_name=settings.chroma_collection,
                embedding_function=embeddings,
                persist_directory=settings.chroma_persist_dir,
            )
        except Exception as exc:  # noqa: BLE001
            raise StorageError(f"Failed to initialize Chroma: {exc}") from exc

        MAX_REQUESTS = 80
        MAX_TOKENS = 24000

        all_ids = [self._deterministic_id(doc, i) for i, doc in enumerate(documents)]

        # Dynamic batching: group chunks into batches capped at MAX_REQUESTS and MAX_TOKENS
        batches: List[List[Tuple[Document, str]]] = []
        current_batch: List[Tuple[Document, str]] = []
        current_tokens = 0

        for doc, doc_id in zip(documents, all_ids):
            doc_tokens = math.ceil(len(doc.page_content) / 1.5)
            if current_batch and (len(current_batch) >= MAX_REQUESTS or current_tokens + doc_tokens > MAX_TOKENS):
                batches.append(current_batch)
                current_batch = [(doc, doc_id)]
                current_tokens = doc_tokens
            else:
                current_batch.append((doc, doc_id))
                current_tokens += doc_tokens

        if current_batch:
            batches.append(current_batch)

        total_batches = len(batches)
        total_stored = 0

        for batch_idx, batch_items in enumerate(batches):
            window_start = time.time()

            batch_docs = [item[0] for item in batch_items]
            batch_ids = [item[1] for item in batch_items]
            batch_texts = [doc.page_content for doc in batch_docs]
            batch_metadatas = [doc.metadata for doc in batch_docs]

            while True:
                try:
                    vectorstore.add_texts(
                        texts=batch_texts,
                        metadatas=batch_metadatas,
                        ids=batch_ids,
                    )
                    break
                except Exception as exc:  # noqa: BLE001
                    err_str = str(exc).lower()
                    if "429" in err_str or "quota" in err_str or "rate limit" in err_str or "resource exhausted" in err_str:
                        logger.warning("Rate limit (429) or quota exceeded. Waiting 62 seconds before retrying batch... Error: %s", exc)
                        time.sleep(62)
                        continue
                    if "google" in err_str or "api" in err_str or "auth" in err_str or "key" in err_str:
                        raise EmbeddingFailedError(f"Gemini embedding request failed: {exc}") from exc
                    raise StorageError(f"Failed to store chunks in Chroma: {exc}") from exc

            total_stored += len(batch_docs)
            logger.info("Processed batch %d/%d (%d chunks).", batch_idx + 1, total_batches, len(batch_docs))

            if batch_idx < total_batches - 1:
                elapsed = time.time() - window_start
                if elapsed < 60:
                    sleep_time = (60 - elapsed) + 1
                    logger.info("Rate limit throttling: sleeping for %.1f seconds before next batch...", sleep_time)
                    time.sleep(sleep_time)

        logger.info("Stored %d chunks in collection '%s'.", total_stored, settings.chroma_collection)
        return total_stored
