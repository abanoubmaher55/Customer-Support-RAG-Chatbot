import logging

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Base domain exception mapped to an HTTP status code."""

    status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class InvalidUploadError(AppError, ValueError):
    """Raised when an uploaded file is empty, invalid, or unsupported (HTTP 400)."""

    status_code = status.HTTP_400_BAD_REQUEST


class EmptyDocumentError(AppError, ValueError):
    """Raised when a document contains no extractable text or chunks (HTTP 400)."""

    status_code = status.HTTP_400_BAD_REQUEST


class DocumentNotFoundError(AppError):
    """Raised when a document to remove has no chunks in the index (HTTP 404)."""

    status_code = status.HTTP_404_NOT_FOUND


class EmbeddingFailedError(AppError):
    """Raised when the external embedding provider call fails or exhausts retries (HTTP 502)."""

    status_code = status.HTTP_502_BAD_GATEWAY


class OcrFailedError(AppError):
    """Raised when Gemini Vision OCR fails or exhausts retries (HTTP 502)."""

    status_code = status.HTTP_502_BAD_GATEWAY


class StorageError(AppError):
    """Raised when reading from or persisting to the vector store fails (HTTP 500)."""

    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR


def register_exception_handlers(app: FastAPI) -> None:
    """Register global domain exception handlers on the FastAPI app."""

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        if exc.status_code >= 500:
            logger.error("Domain error (%d): %s", exc.status_code, exc.detail)
        else:
            logger.warning("Client error (%d): %s", exc.status_code, exc.detail)
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
        )
