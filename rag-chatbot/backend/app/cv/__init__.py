"""Computer vision module: Gemini Vision OCR for scanned PDFs and images."""

from app.cv.ocr import (
    MAX_OCR_RETRIES,
    OCR_RETRY_BASE_DELAY_SECONDS,
    extract_text_from_bytes,
    extract_text_from_pdf_page,
)

__all__ = [
    "MAX_OCR_RETRIES",
    "OCR_RETRY_BASE_DELAY_SECONDS",
    "extract_text_from_bytes",
    "extract_text_from_pdf_page",
]
