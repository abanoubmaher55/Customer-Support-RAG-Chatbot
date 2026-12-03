import hashlib
import io
import logging
import math
import os
import re
import time
import uuid
from pathlib import Path

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

from app.core.config import settings
from app.core.exceptions import (
    DocumentNotFoundError,
    EmbeddingFailedError,
    EmptyDocumentError,
    InvalidUploadError,
    StorageError,
)
from app.services.vectorstore import (
    METADATA_FILE_HASH_KEY,
    METADATA_FILENAME_KEY,
    METADATA_PAGE_KEY,
    get_vectorstore,
)

logger = logging.getLogger(__name__)

BATCH_MAX_CHUNKS = 80
BATCH_MAX_EST_TOKENS = 24_000
MAX_EMBED_RETRIES = 3
RETRY_BASE_DELAY_SECONDS = 2.0
MAX_RETRY_DELAY_SECONDS = 65.0

_RATE_LIMIT_MARKERS = ("429", "quota", "rate limit", "resource exhausted", "resource_exhausted")
_DAILY_QUOTA_MARKERS = ("perday", "per_day", "daily")
_EMBEDDING_ERROR_MARKERS = ("google", "gemini", "api", "auth", "key", "permission", "deadline")
_RETRY_DELAY_PATTERNS = (
    re.compile(r"retry in (\d+(?:\.\d+)?)s", re.IGNORECASE),
    re.compile(r"['\"]retryDelay['\"]\s*:\s*['\"](\d+(?:\.\d+)?)s['\"]", re.IGNORECASE),
)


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
        filename: str, raw_bytes: bytes, file_hash: str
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
                docs = [
                    Document(
                        page_content=text,
                        metadata={
                            METADATA_FILENAME_KEY: filename,
                            METADATA_PAGE_KEY: page_num,
                            METADATA_FILE_HASH_KEY: file_hash,
                        },
                    )
                    for page_num, page in enumerate(reader.pages, start=1)
                    if (text := (page.extract_text() or "").strip())
                ]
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
        for pattern in _RETRY_DELAY_PATTERNS:
            match = pattern.search(error_text)
            if match:
                return float(match.group(1))
        return None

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
                is_rate_limit = any(m in err_str for m in _RATE_LIMIT_MARKERS)
                is_daily_quota = any(m in err_str for m in _DAILY_QUOTA_MARKERS)

                if is_rate_limit and not is_daily_quota and attempt < self.max_embed_retries:
                    suggested = self._parse_retry_delay(raw_err)
                    if suggested is not None and self.retry_base_delay > 0:
                        delay = min(suggested + 1.0, MAX_RETRY_DELAY_SECONDS)
                    else:
                        delay = min(
                            self.retry_base_delay * (2**attempt),
                            MAX_RETRY_DELAY_SECONDS,
                        )
                    logger.warning(
                        "Rate limit hit while indexing '%s' (attempt %d/%d). "
                        "Retrying in %.1fs...",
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
            logger.warning(
                "Rolled back %d partial chunks for '%s'.",
                len(chunk_ids),
                filename,
            )
        except Exception:
            logger.exception(
                "Rollback failed for '%s' (%d orphaned chunks).",
                filename,
                len(chunk_ids),
            )

    def index_files(self, files: list[tuple[str, bytes]]) -> tuple[int, list[str]]:
        """Parse, chunk, embed, and store uploaded files.

        Args:
            files: List of (filename, raw_bytes) pairs.

        Returns:
            A tuple of (indexed_count, indexed_filenames).
        """
        if not files:
            raise InvalidUploadError("No files provided.")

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
                    where={METADATA_FILENAME_KEY: filename},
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
                logger.info("Skipping '%s': content hash unchanged.", filename)
                continue

            logger.info("Step 1/3: Loading '%s'...", filename)
            docs = self._load_documents(filename, raw_bytes, file_hash)

            logger.info("Step 2/3: Chunking '%s'...", filename)
            chunks = self.splitter.split_documents(docs)
            if not chunks:
                raise EmptyDocumentError(
                    f"Document '{filename}' produced zero text chunks."
                )

            batches = self._build_batches(chunks)
            logger.info(
                "Step 3/3: Embedding and storing %d chunks in %d batch(es) for '%s'...",
                len(chunks),
                len(batches),
                filename,
            )
            inserted_ids: list[str] = []
            try:
                for batch in batches:
                    batch_ids = [str(uuid.uuid4()) for _ in batch]
                    self._add_batch_with_retry(vectorstore, batch, batch_ids, filename)
                    inserted_ids.extend(batch_ids)

                if old_ids:
                    vectorstore.delete(ids=old_ids)
                    logger.info(
                        "Replaced %d outdated chunks for '%s'.",
                        len(old_ids),
                        filename,
                    )
            except Exception:
                self._rollback_chunks(vectorstore, inserted_ids, filename)
                logger.exception("Indexing failed for '%s'.", filename)
                raise

            indexed_count += 1
            indexed_filenames.append(filename)

        return indexed_count, indexed_filenames

    def get_collection_stats(self) -> dict[str, int]:
        """Return {'total_documents': int, 'total_chunks': int} for the shared collection."""
        try:
            data = get_vectorstore().get(include=["metadatas"])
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

    def list_documents(self) -> list[dict]:
        """Return one entry per indexed file: {'filename', 'chunks', 'pages'}, sorted by filename."""
        try:
            metadatas = get_vectorstore().get(include=["metadatas"]).get("metadatas") or []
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

    def delete_document(self, filename: str) -> int:
        """Delete every chunk of one file and return how many were deleted."""
        try:
            vectorstore = get_vectorstore()
            ids = (
                vectorstore.get(where={METADATA_FILENAME_KEY: filename}, include=[]).get("ids")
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

        logger.info("Deleted %d chunks for '%s'.", len(ids), filename)
        return len(ids)

    def clear_index(self) -> int:
        """Delete all indexed chunks and return the number of deleted chunks."""
        try:
            vectorstore = get_vectorstore()
            ids = vectorstore.get(include=[]).get("ids") or []
            if ids:
                vectorstore.delete(ids=ids)
                logger.info("Cleared %d chunks from index.", len(ids))
        except Exception as exc:
            raise StorageError(f"Failed to clear index: {exc}") from exc
        return len(ids)
