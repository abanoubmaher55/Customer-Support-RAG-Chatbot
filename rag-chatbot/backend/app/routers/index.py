import time
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import TenantAuthContext, require_company_admin
from app.core.exceptions import AppError
from app.db.session import get_db
from app.logger import index as index_log
from app.models.schemas import (
    DeleteDocumentResponse,
    DeleteIndexResponse,
    IndexDocumentsResponse,
    IndexResponse,
    IndexStatusResponse,
)
from app.services.index_service import IndexService

router = APIRouter(prefix="/index", tags=["index"])


def get_index_service() -> IndexService:
    """Dependency provider for IndexService."""
    return IndexService()


@router.post(
    "/upload",
    response_model=IndexResponse,
    status_code=status.HTTP_200_OK,
    summary="Upload and index PDF, TXT, or MD documents (Company Admin only)",
)
async def upload_documents(
    files: list[UploadFile] = File(
        ...,
        description="One or more PDF, TXT, or MD files to index into the company's knowledge base.",
    ),
    auth: TenantAuthContext = Depends(require_company_admin),
    index_service: IndexService = Depends(get_index_service),
) -> IndexResponse:
    start_time = time.perf_counter()

    if not files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one file must be uploaded.",
        )

    parsed_files: list[tuple[str, bytes]] = []
    for upload in files:
        try:
            raw_name = upload.filename or ""
            filename = Path(raw_name).name.strip()
            if not filename:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Uploaded file is missing a valid filename.",
                )

            ext = Path(filename).suffix.lower()
            if ext not in settings.file_allowed_extensions:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"Unsupported file type for '{filename}'. "
                        f"Allowed extensions: {', '.join(sorted(settings.file_allowed_extensions))}."
                    ),
                )

            content = await upload.read(settings.max_file_size_bytes + 1)
            if not content:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Uploaded file '{filename}' is empty.",
                )

            if len(content) > settings.max_file_size_bytes:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail=(
                        f"File '{filename}' exceeds the maximum allowed size of "
                        f"{settings.max_file_size_bytes // (1024 * 1024)} MB."
                    ),
                )

            parsed_files.append((filename, content))
        finally:
            await upload.close()

    filenames_preview = [name for name, _ in parsed_files]
    index_log.log_upload_received(filenames_preview)

    try:
        indexed_count, indexed_filenames = await run_in_threadpool(
            index_service.index_files,
            parsed_files,
            auth.company.id,
            auth.user.id,
        )
    except (HTTPException, AppError):
        raise
    except ValueError as exc:
        index_log.log_upload_validation_error(exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        index_log.log_upload_unexpected_error()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while indexing the uploaded files.",
        ) from exc

    elapsed_ms = (time.perf_counter() - start_time) * 1000
    index_log.log_upload_completed(indexed_count, elapsed_ms)
    return IndexResponse(
        status="ok",
        indexed_count=indexed_count,
        filenames=indexed_filenames,
    )


@router.get(
    "/status",
    response_model=IndexStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Get current company knowledge base index statistics (Company Admin only)",
)
def get_index_status(
    auth: TenantAuthContext = Depends(require_company_admin),
    db: Session = Depends(get_db),
    index_service: IndexService = Depends(get_index_service),
) -> IndexStatusResponse:
    index_log.log_status_received()

    try:
        stats = index_service.get_collection_stats(auth.company.id, db=db)
        total_documents = int(stats.get("total_documents", 0))
        total_chunks = int(stats.get("total_chunks", 0))
    except (HTTPException, AppError):
        raise
    except Exception as exc:
        index_log.log_status_error()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while retrieving index status.",
        ) from exc

    index_log.log_status_completed(total_documents, total_chunks)
    return IndexStatusResponse(
        total_documents=total_documents,
        total_chunks=total_chunks,
    )


@router.get(
    "/documents",
    response_model=IndexDocumentsResponse,
    status_code=status.HTTP_200_OK,
    summary="List indexed documents for the authenticated admin's company",
)
def list_documents(
    auth: TenantAuthContext = Depends(require_company_admin),
    db: Session = Depends(get_db),
    index_service: IndexService = Depends(get_index_service),
) -> IndexDocumentsResponse:
    index_log.log_list_documents_received()

    try:
        documents = index_service.list_documents(auth.company.id, db=db)
    except (HTTPException, AppError):
        raise
    except Exception as exc:
        index_log.log_list_documents_error()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while listing indexed documents.",
        ) from exc

    index_log.log_list_documents_completed(len(documents))
    return IndexDocumentsResponse(documents=documents)


@router.delete(
    "/documents/{filename}",
    response_model=DeleteDocumentResponse,
    status_code=status.HTTP_200_OK,
    summary="Remove one indexed document and all of its chunks (Company Admin only)",
)
async def delete_document(
    filename: str,
    auth: TenantAuthContext = Depends(require_company_admin),
    index_service: IndexService = Depends(get_index_service),
) -> DeleteDocumentResponse:
    index_log.log_delete_document_received(filename)

    try:
        deleted_chunks = await run_in_threadpool(
            index_service.delete_document,
            filename,
            auth.company.id,
            auth.user.id,
        )
    except (HTTPException, AppError):
        raise
    except Exception as exc:
        index_log.log_delete_document_error(filename)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while removing the document.",
        ) from exc

    index_log.log_delete_document_completed(filename, deleted_chunks)
    return DeleteDocumentResponse(status="ok", filename=filename, deleted_chunks=deleted_chunks)


@router.delete(
    "",
    response_model=DeleteIndexResponse,
    status_code=status.HTTP_200_OK,
    summary="Clear all indexed documents and chunks for the admin's company",
)
async def clear_index(
    auth: TenantAuthContext = Depends(require_company_admin),
    index_service: IndexService = Depends(get_index_service),
) -> DeleteIndexResponse:
    index_log.log_clear_index_received()

    try:
        deleted_chunks = await run_in_threadpool(
            index_service.clear_index,
            auth.company.id,
            auth.user.id,
        )
    except (HTTPException, AppError):
        raise
    except Exception as exc:
        index_log.log_clear_index_error()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while clearing the index.",
        ) from exc

    index_log.log_clear_index_completed(deleted_chunks)
    return DeleteIndexResponse(
        status="ok",
        deleted_chunks=deleted_chunks,
    )
