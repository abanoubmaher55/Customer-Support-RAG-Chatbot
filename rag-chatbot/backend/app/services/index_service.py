import hashlib
import io
import math
import mimetypes
import os
import time
import uuid
from pathlib import Path
from uuid import UUID

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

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
from app.cv.ocr import extract_text_from_pdf_page
from app.db.models import DocumentRecord, DocumentStatus, UserRole
from app.db.session import SessionLocal, set_rls_context
from app.logger import index as index_log
from app.services.vectorstore import (
    METADATA_COMPANY_ID_KEY,
    METADATA_DOCUMENT_ID_KEY,
    METADATA_FILE_HASH_KEY,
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
        filename: str,
        raw_bytes: bytes,
        file_hash: str,
        company_id: str,
        document_id: str | None = None,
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

        base_meta: dict[str, object] = {
            METADATA_FILENAME_KEY: filename,
            METADATA_FILE_HASH_KEY: file_hash,
            METADATA_COMPANY_ID_KEY: company_id,
        }
        if document_id:
            base_meta[METADATA_DOCUMENT_ID_KEY] = document_id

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
                                metadata={**base_meta, METADATA_PAGE_KEY: page_num},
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
                [Document(page_content=text, metadata=dict(base_meta))]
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

    @staticmethod
    def _coerce_uuid(value: UUID | str, label: str) -> UUID:
        if isinstance(value, UUID):
            return value
        cleaned = (value or "").strip()
        if not cleaned:
            raise InvalidUploadError(f"{label} is required.")
        try:
            return UUID(cleaned)
        except ValueError as exc:
            raise InvalidUploadError(f"Invalid {label}.") from exc

    def index_files(
        self,
        files: list[tuple[str, bytes]],
        company_id: UUID | str,
        uploaded_by: UUID | None = None,
    ) -> tuple[int, list[str]]:
        """Parse, chunk, embed, and store uploaded files synced between Postgres & ChromaDB."""
        if not files:
            raise InvalidUploadError("No files provided.")
        company_uuid = self._coerce_uuid(company_id, "company_id")
        company_str = str(company_uuid)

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
            mime_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"

            # Check existing PostgreSQL document record under admin RLS.
            previous_snapshot: dict[str, object] | None = None
            with SessionLocal() as db:
                set_rls_context(
                    db,
                    role=UserRole.ADMIN,
                    company_id=company_uuid,
                    user_id=uploaded_by,
                )
                record = db.execute(
                    select(DocumentRecord).where(
                        DocumentRecord.company_id == company_uuid,
                        DocumentRecord.filename == filename,
                    )
                ).scalar_one_or_none()

                if (
                    record is not None
                    and record.status == DocumentStatus.INDEXED
                    and record.file_hash == file_hash
                ):
                    index_log.log_file_skipped(filename)
                    continue

                if record is not None:
                    previous_snapshot = {
                        "file_hash": record.file_hash,
                        "file_size_bytes": record.file_size_bytes,
                        "mime_type": record.mime_type,
                        "chunk_count": record.chunk_count,
                        "page_count": record.page_count,
                        "status": record.status,
                        "error_message": record.error_message,
                        "uploaded_by": record.uploaded_by,
                    }
                    record.file_hash = file_hash
                    record.file_size_bytes = len(raw_bytes)
                    record.mime_type = mime_type
                    record.uploaded_by = uploaded_by
                    record.status = DocumentStatus.PROCESSING
                    record.error_message = None
                else:
                    record = DocumentRecord(
                        company_id=company_uuid,
                        uploaded_by=uploaded_by,
                        filename=filename,
                        file_hash=file_hash,
                        mime_type=mime_type,
                        file_size_bytes=len(raw_bytes),
                        chunk_count=0,
                        page_count=None,
                        status=DocumentStatus.PROCESSING,
                        error_message=None,
                    )
                    db.add(record)
                db.commit()
                document_uuid = record.id

            try:
                existing_chroma = vectorstore.get(
                    where={
                        "$and": [
                            {METADATA_FILENAME_KEY: filename},
                            {METADATA_COMPANY_ID_KEY: company_str},
                        ]
                    },
                    include=["metadatas"],
                )
                old_ids = existing_chroma.get("ids") or []
            except Exception as exc:
                self._mark_document_failed(
                    company_uuid, uploaded_by, document_uuid, previous_snapshot, str(exc)
                )
                raise StorageError(
                    f"Failed to query existing chunks for '{filename}': {exc}"
                ) from exc

            inserted_ids: list[str] = []
            try:
                index_log.log_loading_file(filename)
                docs = self._load_documents(
                    filename,
                    raw_bytes,
                    file_hash,
                    company_str,
                    document_id=str(document_uuid),
                )

                index_log.log_chunking_file(filename)
                chunks = self.splitter.split_documents(docs)
                if not chunks:
                    raise EmptyDocumentError(
                        f"Document '{filename}' produced zero text chunks."
                    )

                pages = {
                    doc.metadata.get(METADATA_PAGE_KEY)
                    for doc in docs
                    if isinstance(doc.metadata.get(METADATA_PAGE_KEY), int)
                }
                page_count = len(pages) if pages else None

                batches = self._build_batches(chunks)
                index_log.log_embedding_batches(filename, len(chunks), len(batches))
                for batch in batches:
                    batch_ids = [str(uuid.uuid4()) for _ in batch]
                    self._add_batch_with_retry(vectorstore, batch, batch_ids, filename)
                    inserted_ids.extend(batch_ids)

                if old_ids:
                    vectorstore.delete(ids=old_ids)
                    index_log.log_replaced_chunks(filename, len(old_ids))

                with SessionLocal() as db:
                    set_rls_context(
                        db,
                        role=UserRole.ADMIN,
                        company_id=company_uuid,
                        user_id=uploaded_by,
                    )
                    db_record = db.get(DocumentRecord, document_uuid)
                    if db_record is not None:
                        db_record.chunk_count = len(chunks)
                        db_record.page_count = page_count
                        db_record.status = DocumentStatus.INDEXED
                        db_record.error_message = None
                        db.commit()
            except Exception as exc:
                self._rollback_chunks(vectorstore, inserted_ids, filename)
                self._mark_document_failed(
                    company_uuid, uploaded_by, document_uuid, previous_snapshot, str(exc)
                )
                index_log.log_indexing_failed(filename)
                raise

            indexed_count += 1
            indexed_filenames.append(filename)

        return indexed_count, indexed_filenames

    @staticmethod
    def _mark_document_failed(
        company_uuid: UUID,
        uploaded_by: UUID | None,
        document_uuid: UUID,
        previous_snapshot: dict[str, object] | None,
        error_message: str,
    ) -> None:
        with SessionLocal() as db:
            set_rls_context(
                db,
                role=UserRole.ADMIN,
                company_id=company_uuid,
                user_id=uploaded_by,
            )
            db_record = db.get(DocumentRecord, document_uuid)
            if db_record is None:
                return
            if previous_snapshot is not None:
                for key, value in previous_snapshot.items():
                    setattr(db_record, key, value)
            else:
                db_record.status = DocumentStatus.FAILED
                db_record.error_message = error_message[:1000]
            db.commit()

    def get_collection_stats(
        self,
        company_id: UUID | str,
        db: Session | None = None,
    ) -> dict[str, int]:
        """Return indexed document & chunk counts from PostgreSQL for one company."""
        company_uuid = self._coerce_uuid(company_id, "company_id")
        try:
            if db is not None:
                row = db.execute(
                    select(
                        func.count(DocumentRecord.id),
                        func.coalesce(func.sum(DocumentRecord.chunk_count), 0),
                    ).where(
                        DocumentRecord.company_id == company_uuid,
                        DocumentRecord.status == DocumentStatus.INDEXED,
                    )
                ).one()
            else:
                with SessionLocal() as local_db:
                    set_rls_context(local_db, role=UserRole.ADMIN, company_id=company_uuid)
                    row = local_db.execute(
                        select(
                            func.count(DocumentRecord.id),
                            func.coalesce(func.sum(DocumentRecord.chunk_count), 0),
                        ).where(
                            DocumentRecord.company_id == company_uuid,
                            DocumentRecord.status == DocumentStatus.INDEXED,
                        )
                    ).one()
        except Exception as exc:
            raise StorageError(f"Failed to retrieve index statistics: {exc}") from exc

        return {
            "total_documents": int(row[0] or 0),
            "total_chunks": int(row[1] or 0),
        }

    def list_documents(
        self,
        company_id: UUID | str,
        db: Session | None = None,
    ) -> list[dict]:
        """List indexed files belonging to one company from PostgreSQL."""
        company_uuid = self._coerce_uuid(company_id, "company_id")
        try:
            stmt = (
                select(DocumentRecord)
                .where(
                    DocumentRecord.company_id == company_uuid,
                    DocumentRecord.status == DocumentStatus.INDEXED,
                )
                .order_by(func.lower(DocumentRecord.filename))
            )
            if db is not None:
                records = list(db.execute(stmt).scalars())
            else:
                with SessionLocal() as local_db:
                    set_rls_context(local_db, role=UserRole.ADMIN, company_id=company_uuid)
                    records = list(local_db.execute(stmt).scalars())
        except Exception as exc:
            raise StorageError(f"Failed to list indexed documents: {exc}") from exc

        return [
            {
                "id": str(rec.id),
                "filename": rec.filename,
                "chunks": rec.chunk_count,
                "pages": rec.page_count,
                "file_size_bytes": rec.file_size_bytes,
                "uploaded_by": str(rec.uploaded_by) if rec.uploaded_by else None,
                "created_at": rec.created_at.isoformat(),
            }
            for rec in records
        ]

    def delete_document(
        self,
        filename: str,
        company_id: UUID | str,
        admin_id: UUID | None = None,
    ) -> int:
        """Delete a file's chunks from ChromaDB and its registry row from PostgreSQL."""
        company_uuid = self._coerce_uuid(company_id, "company_id")
        company_str = str(company_uuid)

        with SessionLocal() as db:
            set_rls_context(
                db,
                role=UserRole.ADMIN,
                company_id=company_uuid,
                user_id=admin_id,
            )
            record = db.execute(
                select(DocumentRecord).where(
                    DocumentRecord.company_id == company_uuid,
                    DocumentRecord.filename == filename,
                )
            ).scalar_one_or_none()
            record_chunks = record.chunk_count if record is not None else 0

        try:
            vectorstore = get_vectorstore()
            ids = (
                vectorstore.get(
                    where={
                        "$and": [
                            {METADATA_FILENAME_KEY: filename},
                            {METADATA_COMPANY_ID_KEY: company_str},
                        ]
                    },
                    include=[],
                ).get("ids")
                or []
            )
        except Exception as exc:
            raise StorageError(f"Failed to look up '{filename}': {exc}") from exc

        if not ids and record is None:
            raise DocumentNotFoundError(f"Document '{filename}' is not in the index.")

        if ids:
            try:
                vectorstore.delete(ids=ids)
            except Exception as exc:
                raise StorageError(f"Failed to delete '{filename}': {exc}") from exc

        with SessionLocal() as db:
            set_rls_context(
                db,
                role=UserRole.ADMIN,
                company_id=company_uuid,
                user_id=admin_id,
            )
            db.execute(
                delete(DocumentRecord).where(
                    DocumentRecord.company_id == company_uuid,
                    DocumentRecord.filename == filename,
                )
            )
            db.commit()

        deleted_chunks = len(ids) if ids else record_chunks
        index_log.log_deleted_document_chunks(filename, deleted_chunks)
        return deleted_chunks

    def clear_index(
        self,
        company_id: UUID | str,
        admin_id: UUID | None = None,
    ) -> int:
        """Delete all ChromaDB chunks and PostgreSQL document rows belonging to one company."""
        company_uuid = self._coerce_uuid(company_id, "company_id")
        company_str = str(company_uuid)
        try:
            vectorstore = get_vectorstore()
            ids = (
                vectorstore.get(
                    where={METADATA_COMPANY_ID_KEY: company_str},
                    include=[],
                ).get("ids")
                or []
            )
            if ids:
                vectorstore.delete(ids=ids)
                index_log.log_cleared_index_chunks(len(ids))
        except Exception as exc:
            raise StorageError(f"Failed to clear index: {exc}") from exc

        with SessionLocal() as db:
            set_rls_context(
                db,
                role=UserRole.ADMIN,
                company_id=company_uuid,
                user_id=admin_id,
            )
            db.execute(
                delete(DocumentRecord).where(DocumentRecord.company_id == company_uuid)
            )
            db.commit()

        return len(ids)
