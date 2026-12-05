import io
import time

from google.genai import types
from pypdf import PageObject, PdfWriter

from app.core.config import settings
from app.core.exceptions import OcrFailedError
from app.core.gemini import (
    MAX_RETRY_DELAY_SECONDS,
    compute_retry_delay,
    get_gemini_client,
    is_daily_quota_error,
    is_rate_limit_error,
)
from app.logger import ocr as ocr_log

MAX_OCR_RETRIES = 3
OCR_RETRY_BASE_DELAY_SECONDS = 2.0

_OCR_PROMPT = (
    "Extract all visible text from this document page accurately. "
    "Preserve headings, lists, and tables in clean Markdown. "
    "Keep the original language (Arabic, English, or mixed). "
    "Do not add commentary or explanations. "
    "If the page has no readable text, return an empty string."
)


def _page_to_pdf_bytes(page: PageObject) -> bytes:
    """Wrap a single pypdf page into an in-memory 1-page PDF."""
    writer = PdfWriter()
    writer.add_page(page)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def extract_text_from_bytes(
    raw_bytes: bytes,
    mime_type: str,
    *,
    filename: str = "",
    page_num: int | None = None,
    max_retries: int = MAX_OCR_RETRIES,
    retry_base_delay: float = OCR_RETRY_BASE_DELAY_SECONDS,
) -> str:
    """Extract text from a 1-page PDF or image using Gemini Vision with bounded 429 retry."""
    if not raw_bytes:
        return ""

    retries = max(0, max_retries)
    base_delay = max(0.0, retry_base_delay)
    ocr_log.log_ocr_started(filename, page_num)

    for attempt in range(retries + 1):
        try:
            response = get_gemini_client().models.generate_content(
                model=settings.gemini_ocr_model,
                contents=[
                    types.Part.from_bytes(data=raw_bytes, mime_type=mime_type),
                    _OCR_PROMPT,
                ],
                config=types.GenerateContentConfig(temperature=0.0),
            )
            text = (response.text or "").strip()
            ocr_log.log_ocr_completed(filename, page_num, len(text))
            return text
        except Exception as exc:
            raw_err = str(exc)
            if (
                is_rate_limit_error(raw_err)
                and not is_daily_quota_error(raw_err)
                and attempt < retries
            ):
                delay = compute_retry_delay(
                    raw_err,
                    attempt,
                    base_delay,
                    max_delay=MAX_RETRY_DELAY_SECONDS,
                )
                ocr_log.log_ocr_rate_limit_retry(
                    filename,
                    page_num,
                    attempt + 1,
                    retries,
                    delay,
                )
                time.sleep(delay)
                continue

            ocr_log.log_ocr_failed(filename, page_num)
            location = f" page {page_num}" if page_num is not None else ""
            raise OcrFailedError(
                f"OCR failed while reading '{filename}'{location}: {exc}"
            ) from exc

    return ""


def extract_text_from_pdf_page(
    page: PageObject,
    *,
    filename: str,
    page_num: int,
    max_retries: int = MAX_OCR_RETRIES,
    retry_base_delay: float = OCR_RETRY_BASE_DELAY_SECONDS,
) -> str:
    """Convert one scanned PDF page to bytes and extract its text via Gemini Vision."""
    page_bytes = _page_to_pdf_bytes(page)
    return extract_text_from_bytes(
        page_bytes,
        mime_type="application/pdf",
        filename=filename,
        page_num=page_num,
        max_retries=max_retries,
        retry_base_delay=retry_base_delay,
    )
