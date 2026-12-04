import logging
import time
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.concurrency import run_in_threadpool

from app.core.config import settings
from app.core.exceptions import AppError
from app.models.schemas import (
    DeleteDocumentResponse,
    DeleteIndexResponse,
    IndexDocumentsResponse,
    IndexResponse,
    IndexStatusResponse,
)
from app.services.index_service import IndexService
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/index", tags=["index"])

_MOCK_CHUNKS_PER_DOC = 10

# In-memory fallback state used only when IndexService is not implemented yet.
_mock_indexed_filenames: list[str] = []


def get_index_service() -> IndexService:
    """Dependency provider for IndexService."""
    return IndexService()


@router.post(
    "/upload",
    response_model=IndexResponse,
    status_code=status.HTTP_200_OK,
    summary="Upload and index PDF, TXT, or MD documents",
)
async def upload_documents(
    files: list[UploadFile] = File(
        ...,
        description="One or more PDF, TXT, or MD files to index into the knowledge base.",
    ),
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
    logger.info(
        "POST /index/upload received | file_count=%d | filenames=%s",
        len(parsed_files),
        filenames_preview,
    )

    try:
        indexed_count, indexed_filenames = await run_in_threadpool(
            index_service.index_files, parsed_files
        )
    except NotImplementedError:
        logger.warning(
            "IndexService.index_files is not implemented yet; returning mock response."
        )
        indexed_filenames = filenames_preview
        indexed_count = len(indexed_filenames)
        for name in indexed_filenames:
            if name not in _mock_indexed_filenames:
                _mock_indexed_filenames.append(name)
    except (HTTPException, AppError):
        raise
    except ValueError as exc:
        logger.warning("Validation error during document indexing: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        logger.exception("Unexpected error while indexing uploaded files.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while indexing the uploaded files.",
        ) from exc

    elapsed_ms = (time.perf_counter() - start_time) * 1000
    logger.info(
        "POST /index/upload completed | indexed_count=%d | elapsed_ms=%.1f",
        indexed_count,
        elapsed_ms,
    )
    return IndexResponse(
        status="ok",
        indexed_count=indexed_count,
        filenames=indexed_filenames,
    )


@router.get(
    "/status",
    response_model=IndexStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Get current knowledge base index statistics",
)
async def get_index_status(
    index_service: IndexService = Depends(get_index_service),
) -> IndexStatusResponse:
    logger.info("GET /index/status received")

    try:
        stats = await run_in_threadpool(index_service.get_collection_stats)
        total_documents = int(stats.get("total_documents", 0))
        total_chunks = int(stats.get("total_chunks", 0))
    except NotImplementedError:
        logger.warning(
            "IndexService.get_collection_stats is not implemented yet; returning mock stats."
        )
        total_documents = len(_mock_indexed_filenames)
        total_chunks = total_documents * _MOCK_CHUNKS_PER_DOC
    except (HTTPException, AppError):
        raise
    except Exception as exc:
        logger.exception("Unexpected error while retrieving index status.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while retrieving index status.",
        ) from exc

    logger.info(
        "GET /index/status completed | total_documents=%d | total_chunks=%d",
        total_documents,
        total_chunks,
    )
    return IndexStatusResponse(
        total_documents=total_documents,
        total_chunks=total_chunks,
    )


@router.get(
    "/documents",
    response_model=IndexDocumentsResponse,
    status_code=status.HTTP_200_OK,
    summary="List indexed documents with their chunk counts",
)
async def list_documents(
    index_service: IndexService = Depends(get_index_service),
) -> IndexDocumentsResponse:
    logger.info("GET /index/documents received")

    try:
        documents = await run_in_threadpool(index_service.list_documents)
    except (HTTPException, AppError):
        raise
    except Exception as exc:
        logger.exception("Unexpected error while listing indexed documents.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while listing indexed documents.",
        ) from exc

    logger.info("GET /index/documents completed | documents=%d", len(documents))
    return IndexDocumentsResponse(documents=documents)


@router.delete(
    "/documents/{filename}",
    response_model=DeleteDocumentResponse,
    status_code=status.HTTP_200_OK,
    summary="Remove one indexed document and all of its chunks",
)
async def delete_document(
    filename: str,
    index_service: IndexService = Depends(get_index_service),
) -> DeleteDocumentResponse:
    logger.info("DELETE /index/documents received | filename=%s", filename)

    try:
        deleted_chunks = await run_in_threadpool(index_service.delete_document, filename)
    except (HTTPException, AppError):
        raise
    except Exception as exc:
        logger.exception("Unexpected error while deleting '%s'.", filename)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while removing the document.",
        ) from exc

    logger.info(
        "DELETE /index/documents completed | filename=%s | deleted_chunks=%d",
        filename,
        deleted_chunks,
    )
    return DeleteDocumentResponse(status="ok", filename=filename, deleted_chunks=deleted_chunks)


@router.delete(
    "",
    response_model=DeleteIndexResponse,
    status_code=status.HTTP_200_OK,
    summary="Clear all indexed documents and chunks",
)
async def clear_index(
    index_service: IndexService = Depends(get_index_service),
) -> DeleteIndexResponse:
    logger.info("DELETE /index received")

    try:
        deleted_chunks = await run_in_threadpool(index_service.clear_index)
    except NotImplementedError:
        logger.warning(
            "IndexService.clear_index is not implemented yet; clearing mock state."
        )
        deleted_chunks = len(_mock_indexed_filenames) * _MOCK_CHUNKS_PER_DOC
        _mock_indexed_filenames.clear()
    except (HTTPException, AppError):
        raise
    except Exception as exc:
        logger.exception("Unexpected error while clearing index.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while clearing the index.",
        ) from exc

    logger.info("DELETE /index completed | deleted_chunks=%d", deleted_chunks)
    return DeleteIndexResponse(
        status="ok",
        deleted_chunks=deleted_chunks,
    )
