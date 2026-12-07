import hashlib
import io
import math
import os
import time
import uuid
from pathlib import Path

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

from app.core.config import settings
from app.core.exceptions import (
    AppError,
    DocumentNotFoundError,
    EmbeddingFailedError,
    EmptyDocumentError,
    InvalidUploadError,
    StorageError,
)
from app.core.gemini import (
    MAX_RETRY_DELAY_SECONDS,
    compute_retry_delay,
    is_daily_quota_error,
    is_rate_limit_error,
    parse_retry_delay,
)
from app.logger import index as index_log
from app.cv.ocr import extract_text_from_pdf_page
from app.services.vectorstore import (
    METADATA_FILE_HASH_KEY,
    METADATA_COMPANY_ID_KEY,
    METADATA_FILENAME_KEY,
    METADATA_PAGE_KEY,
    get_vectorstore,
)

BATCH_MAX_CHUNKS = 80
BATCH_MAX_EST_TOKENS = 24_000
MAX_EMBED_RETRIES = 3
RETRY_BASE_DELAY_SECONDS = 2.0

_EMBEDDING_ERROR_MARKERS = ("google", "gemini", "api", "auth", "key", "permission", "deadline")


class IndexService:
    """Document indexing service."""

    def __init__(
        self,
        chunk_size: int | None = None,
        chunk_overlap: int | None = None,
        max_embed_retries: int = MAX_EMBED_RETRIES,
        retry_base_delay: float = RETRY_BASE_DELAY_SECONDS,
    ) -> None:
        resolved_chunk_size = (
            chunk_size
            if chunk_size is not None
            else int(
                getattr(
                    settings,
                    "index_chunk_size",
                    os.getenv("INDEX_CHUNK_SIZE", "500"),
                )
            )
        )
        resolved_chunk_overlap = (
            chunk_overlap
            if chunk_overlap is not None
            else int(
                getattr(
                    settings,
                    "index_chunk_overlap",
                    os.getenv("INDEX_CHUNK_OVERLAP", "50"),
                )
            )
        )

        self.max_embed_retries = max(0, max_embed_retries)
        self.retry_base_delay = max(0.0, retry_base_delay)
        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=resolved_chunk_size,
            chunk_overlap=resolved_chunk_overlap,
            separators=["\n\n", "\n", ". ", " ", ""],
        )

    @staticmethod
    def _compute_hash(content: bytes) -> str:
        return hashlib.sha256(content).hexdigest()

    @staticmethod
    def _estimate_tokens(text: str) -> int:
        return math.ceil(len(text) / 1.5)

    @classmethod
    def _build_batches(
        cls,
        chunks: list[Document],
        max_chunks: int = BATCH_MAX_CHUNKS,
        max_est_tokens: int = BATCH_MAX_EST_TOKENS,
    ) -> list[list[Document]]:
        """Group chunks into token- and count-bounded batches."""
        batches: list[list[Document]] = []
        current_batch: list[Document] = []
        current_tokens = 0

        for chunk in chunks:
            est_tokens = cls._estimate_tokens(chunk.page_content)
            if current_batch and (
                len(current_batch) >= max_chunks
                or current_tokens + est_tokens > max_est_tokens
            ):
                batches.append(current_batch)
                current_batch = [chunk]
                current_tokens = est_tokens
            else:
                current_batch.append(chunk)
                current_tokens += est_tokens

        if current_batch:
            batches.append(current_batch)

        return batches

    @staticmethod
    def _load_documents(
        filename: str, raw_bytes: bytes, file_hash: str, company_id: str
    ) -> list[Document]:
        if not raw_bytes:
            raise InvalidUploadError(f"Uploaded file '{filename}' is empty.")

        ext = Path(filename).suffix.lower()
        allowed_extensions = set(settings.file_allowed_extensions)
        if ext not in allowed_extensions:
            raise InvalidUploadError(
                f"Unsupported file type '{ext}' for '{filename}'. "
                f"Supported: {', '.join(sorted(allowed_extensions))}"
            )

        if ext == ".pdf":
            if raw_bytes[:4] != b"%PDF":
                raise InvalidUploadError(
                    f"File '{filename}' is not a valid PDF document."
                )
            try:
                reader = PdfReader(io.BytesIO(raw_bytes))
                docs = []
                for page_num, page in enumerate(reader.pages, start=1):
                    text = (page.extract_text() or "").strip()
                    if settings.ocr_enabled and len(text) < settings.ocr_min_page_chars:
                        ocr_text = extract_text_from_pdf_page(
                            page,
                            filename=filename,
                            page_num=page_num,
                        )
                        if ocr_text:
                            text = ocr_text
                    if text:
                        docs.append(
                            Document(
                                page_content=text,
                                metadata={
                                    METADATA_FILENAME_KEY: filename,
                                    METADATA_PAGE_KEY: page_num,
                                    METADATA_FILE_HASH_KEY: file_hash,
                                    METADATA_COMPANY_ID_KEY: company_id,
                                },
                            )
                        )
            except AppError:
                raise
            except Exception as exc:
                raise InvalidUploadError(
                    f"Failed to read PDF '{filename}': {exc}"
                ) from exc
        else:
            try:
                text = raw_bytes.decode("utf-8-sig").strip()
            except UnicodeDecodeError as exc:
                raise InvalidUploadError(
                    f"File '{filename}' must be valid UTF-8 encoded text."
                ) from exc

            docs = (
                [
                    Document(
                        page_content=text,
                        metadata={
                            METADATA_FILENAME_KEY: filename,
                            METADATA_FILE_HASH_KEY: file_hash,
                            METADATA_COMPANY_ID_KEY: company_id,
                        },
                    )
                ]
                if text
                else []
            )

        if not docs:
            raise EmptyDocumentError(f"No extractable text found in '{filename}'.")

        return docs

    @staticmethod
    def _parse_retry_delay(error_text: str) -> float | None:
        """Extract provider-suggested retry delay in seconds from a 429 error message."""
        return parse_retry_delay(error_text)

    def _add_batch_with_retry(
        self,
        vectorstore,
        batch: list[Document],
        batch_ids: list[str],
        filename: str,
    ) -> None:
        """Embed and store a single batch with bounded retry honoring provider retryDelay."""
        for attempt in range(self.max_embed_retries + 1):
            try:
                vectorstore.add_documents(documents=batch, ids=batch_ids)
                return
            except Exception as exc:
                raw_err = str(exc)
                err_str = raw_err.lower()
                is_rate_limit = is_rate_limit_error(raw_err)
                is_daily_quota = is_daily_quota_error(raw_err)

                if is_rate_limit and not is_daily_quota and attempt < self.max_embed_retries:
                    delay = compute_retry_delay(
                        raw_err,
                        attempt,
                        self.retry_base_delay,
                        max_delay=MAX_RETRY_DELAY_SECONDS,
                    )
                    index_log.log_rate_limit_retry(
                        filename,
                        attempt + 1,
                        self.max_embed_retries,
                        delay,
                    )
                    time.sleep(delay)
                    continue

                if is_rate_limit or any(m in err_str for m in _EMBEDDING_ERROR_MARKERS):
                    raise EmbeddingFailedError(
                        f"Embedding request failed while indexing '{filename}': {exc}"
                    ) from exc

                raise StorageError(
                    f"Failed to store chunks for '{filename}' in ChromaDB: {exc}"
                ) from exc

    @staticmethod
    def _rollback_chunks(vectorstore, chunk_ids: list[str], filename: str) -> None:
        if not chunk_ids:
            return
        try:
            vectorstore.delete(ids=chunk_ids)
            index_log.log_rollback_succeeded(filename, len(chunk_ids))
        except Exception:
            index_log.log_rollback_failed(filename, len(chunk_ids))

    def index_files(
        self, files: list[tuple[str, bytes]], company_id: str
    ) -> tuple[int, list[str]]:
        """Parse, chunk, embed, and store uploaded files.

        Args:
            files: List of (filename, raw_bytes) pairs.

        Returns:
            A tuple of (indexed_count, indexed_filenames).
        """
        if not files:
            raise InvalidUploadError("No files provided.")
        company_id = company_id.strip() if company_id else ""
        if not company_id:
            raise InvalidUploadError("company_id is required for indexing.")

        try:
            vectorstore = get_vectorstore()
        except Exception as exc:
            raise StorageError(f"Failed to initialize vector store: {exc}") from exc

        indexed_count = 0
        indexed_filenames: list[str] = []

        for filename, raw_bytes in files:
            if not raw_bytes:
                raise InvalidUploadError(f"Uploaded file '{filename}' is empty.")

            file_hash = self._compute_hash(raw_bytes)
            try:
                existing = vectorstore.get(
                    where={
                        "$and": [
                            {METADATA_FILENAME_KEY: filename},
                            {METADATA_COMPANY_ID_KEY: company_id},
                        ]
                    },
                    include=["metadatas"],
                )
            except Exception as exc:
                raise StorageError(
                    f"Failed to query existing chunks for '{filename}': {exc}"
                ) from exc

            old_ids = existing.get("ids") or []
            old_metadatas = existing.get("metadatas") or []

            if old_ids and all(
                meta and meta.get(METADATA_FILE_HASH_KEY) == file_hash
                for meta in old_metadatas
            ):
                index_log.log_file_skipped(filename)
                continue

            index_log.log_loading_file(filename)
            docs = self._load_documents(filename, raw_bytes, file_hash, company_id)

            index_log.log_chunking_file(filename)
            chunks = self.splitter.split_documents(docs)
            if not chunks:
                raise EmptyDocumentError(
                    f"Document '{filename}' produced zero text chunks."
                )

            batches = self._build_batches(chunks)
            index_log.log_embedding_batches(filename, len(chunks), len(batches))
            inserted_ids: list[str] = []
            try:
                for batch in batches:
                    batch_ids = [str(uuid.uuid4()) for _ in batch]
                    self._add_batch_with_retry(vectorstore, batch, batch_ids, filename)
                    inserted_ids.extend(batch_ids)

                if old_ids:
                    vectorstore.delete(ids=old_ids)
                    index_log.log_replaced_chunks(filename, len(old_ids))
            except Exception:
                self._rollback_chunks(vectorstore, inserted_ids, filename)
                index_log.log_indexing_failed(filename)
                raise

            indexed_count += 1
            indexed_filenames.append(filename)

        return indexed_count, indexed_filenames

    def get_collection_stats(self, company_id: str) -> dict[str, int]:
        """Return document/chunk counts scoped to one company."""
        company_id = company_id.strip() if company_id else ""
        if not company_id:
            raise InvalidUploadError("company_id is required.")
        try:
            data = get_vectorstore().get(
                where={METADATA_COMPANY_ID_KEY: company_id}, include=["metadatas"]
            )
        except Exception as exc:
            raise StorageError(f"Failed to retrieve index statistics: {exc}") from exc

        ids = data.get("ids") or []
        metadatas = data.get("metadatas") or []

        unique_docs = {
            meta.get(METADATA_FILENAME_KEY)
            for meta in metadatas
            if meta and meta.get(METADATA_FILENAME_KEY)
        }

        return {
            "total_documents": len(unique_docs),
            "total_chunks": len(ids),
        }

    def list_documents(self, company_id: str) -> list[dict]:
        """List indexed files belonging to one company only."""
        company_id = company_id.strip() if company_id else ""
        if not company_id:
            raise InvalidUploadError("company_id is required.")
        try:
            metadatas = get_vectorstore().get(
                where={METADATA_COMPANY_ID_KEY: company_id}, include=["metadatas"]
            ).get("metadatas") or []
        except Exception as exc:
            raise StorageError(f"Failed to list indexed documents: {exc}") from exc

        chunk_counts: dict[str, int] = {}
        pages: dict[str, set[int]] = {}
        for meta in metadatas:
            filename = meta.get(METADATA_FILENAME_KEY) if meta else None
            if not filename:
                continue
            chunk_counts[filename] = chunk_counts.get(filename, 0) + 1
            page = meta.get(METADATA_PAGE_KEY)
            if isinstance(page, int):
                pages.setdefault(filename, set()).add(page)

        return [
            {
                "filename": filename,
                "chunks": chunk_counts[filename],
                "pages": len(pages[filename]) if filename in pages else None,
            }
            for filename in sorted(chunk_counts, key=str.lower)
        ]

    def delete_document(self, filename: str, company_id: str) -> int:
        """Delete a file only within the specified company."""
        company_id = company_id.strip() if company_id else ""
        if not company_id:
            raise InvalidUploadError("company_id is required.")
        try:
            vectorstore = get_vectorstore()
            ids = (
                vectorstore.get(
                    where={"$and": [{METADATA_FILENAME_KEY: filename}, {METADATA_COMPANY_ID_KEY: company_id}]},
                    include=[],
                ).get("ids")
                or []
            )
        except Exception as exc:
            raise StorageError(f"Failed to look up '{filename}': {exc}") from exc

        if not ids:
            raise DocumentNotFoundError(f"Document '{filename}' is not in the index.")

        try:
            vectorstore.delete(ids=ids)
        except Exception as exc:
            raise StorageError(f"Failed to delete '{filename}': {exc}") from exc

        index_log.log_deleted_document_chunks(filename, len(ids))
        return len(ids)

    def clear_index(self, company_id: str) -> int:
        """Delete all indexed chunks belonging to one company only."""
        company_id = company_id.strip() if company_id else ""
        if not company_id:
            raise InvalidUploadError("company_id is required.")
        try:
            vectorstore = get_vectorstore()
            ids = vectorstore.get(
                where={METADATA_COMPANY_ID_KEY: company_id}, include=[]
            ).get("ids") or []
            if ids:
                vectorstore.delete(ids=ids)
                index_log.log_cleared_index_chunks(len(ids))
        except Exception as exc:
            raise StorageError(f"Failed to clear index: {exc}") from exc
        return len(ids)
