import logging

from fastapi import APIRouter, File, HTTPException, UploadFile

from app.services.index_service import (
    EmbeddingFailedError,
    EmptyDocumentError,
    IndexService,
    InvalidUploadError,
    StorageError,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/index", tags=["index"])
_service = IndexService()

_ALLOWED_CONTENT_TYPES = {None, "application/pdf", "application/octet-stream"}


@router.post("")
async def index_document(file: UploadFile = File(...)) -> dict[str, object]:
    """Accept a single PDF upload, index it, and return the stored chunk count."""
    if file.content_type not in _ALLOWED_CONTENT_TYPES:
        raise HTTPException(status_code=400, detail="Uploaded file must be a PDF.")

    file_bytes = await file.read()
    filename = file.filename or "upload.pdf"

    try:
        chunks = _service.index_pdf(file_bytes, filename)
    except (InvalidUploadError, EmptyDocumentError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except EmbeddingFailedError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except StorageError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except Exception:  # noqa: BLE001 - never leak internals to the client
        logger.exception("Unexpected error while indexing '%s'.", filename)
        raise HTTPException(status_code=500, detail="Internal server error during indexing.")

    return {"status": "success", "chunks": chunks}
