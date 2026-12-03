import hashlib
import io
import logging
import os
import uuid
from pathlib import Path

from fastapi import HTTPException
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

from app.core.config import settings
from app.services.vectorstore import (
    METADATA_FILE_HASH_KEY,
    METADATA_FILENAME_KEY,
    METADATA_PAGE_KEY,
    get_vectorstore,
)

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {".pdf", ".txt", ".md"}
BATCH_SIZE = 100


class IndexService:
    """Document indexing service."""

    def __init__(
        self,
        chunk_size: int | None = None,
        chunk_overlap: int | None = None,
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

        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=resolved_chunk_size,
            chunk_overlap=resolved_chunk_overlap,
            separators=["\n\n", "\n", ". ", " ", ""],
        )

    @staticmethod
    def _compute_hash(content: bytes) -> str:
        return hashlib.sha256(content).hexdigest()

    @staticmethod
    def _load_documents(
        filename: str, raw_bytes: bytes, file_hash: str
    ) -> list[Document]:
        if not raw_bytes:
            raise HTTPException(
                status_code=400,
                detail=f"Uploaded file '{filename}' is empty.",
            )

        ext = Path(filename).suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Unsupported file type '{ext}' for '{filename}'. "
                    f"Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
                ),
            )

        if ext == ".pdf":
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
                raise HTTPException(
                    status_code=400,
                    detail=f"Failed to read PDF '{filename}': {exc}",
                ) from exc
        else:
            try:
                text = raw_bytes.decode("utf-8-sig").strip()
            except UnicodeDecodeError as exc:
                raise HTTPException(
                    status_code=400,
                    detail=f"File '{filename}' must be valid UTF-8 encoded text.",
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
            raise HTTPException(
                status_code=400,
                detail=f"No extractable text found in '{filename}'.",
            )

        return docs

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
            raise HTTPException(status_code=400, detail="No files provided.")

        vectorstore = get_vectorstore()
        indexed_count = 0
        indexed_filenames: list[str] = []

        for filename, raw_bytes in files:
            if not raw_bytes:
                raise HTTPException(
                    status_code=400,
                    detail=f"Uploaded file '{filename}' is empty.",
                )

            file_hash = self._compute_hash(raw_bytes)
            existing = vectorstore.get(
                where={METADATA_FILENAME_KEY: filename},
                include=["metadatas"],
            )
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
                raise HTTPException(
                    status_code=400,
                    detail=f"Document '{filename}' produced zero text chunks.",
                )

            logger.info(
                "Step 3/3: Embedding and storing %d chunks for '%s'...",
                len(chunks),
                filename,
            )
            inserted_ids: list[str] = []
            try:
                for start in range(0, len(chunks), BATCH_SIZE):
                    batch = chunks[start : start + BATCH_SIZE]
                    batch_ids = [str(uuid.uuid4()) for _ in batch]
                    vectorstore.add_documents(documents=batch, ids=batch_ids)
                    inserted_ids.extend(batch_ids)

                if old_ids:
                    vectorstore.delete(ids=old_ids)
                    logger.info(
                        "Replaced %d outdated chunks for '%s'.",
                        len(old_ids),
                        filename,
                    )
            except Exception as exc:
                self._rollback_chunks(vectorstore, inserted_ids, filename)
                logger.exception("Indexing failed for '%s'.", filename)
                raise HTTPException(
                    status_code=500,
                    detail=f"Failed to index '{filename}': {exc}",
                ) from exc

            indexed_count += len(chunks)
            indexed_filenames.append(filename)

        return indexed_count, indexed_filenames

    def get_collection_stats(self) -> dict[str, int]:
        """Return {'total_documents': int, 'total_chunks': int} for the shared collection."""
        data = get_vectorstore().get(include=["metadatas"])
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

    def clear_index(self) -> int:
        """Delete all indexed chunks and return the number of deleted chunks."""
        vectorstore = get_vectorstore()
        ids = vectorstore.get(include=[]).get("ids") or []
        if ids:
            vectorstore.delete(ids=ids)
            logger.info("Cleared %d chunks from index.", len(ids))
        return len(ids)