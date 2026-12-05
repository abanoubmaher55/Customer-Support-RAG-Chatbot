import logging

logger = logging.getLogger("app.ocr")


def _target_label(filename: str, page_num: int | None) -> str:
    if page_num is not None:
        return f"'{filename}' (page {page_num})"
    return f"'{filename}'" if filename else "document"


def log_ocr_started(filename: str, page_num: int | None = None) -> None:
    logger.info("Running Gemini Vision OCR on %s...", _target_label(filename, page_num))


def log_ocr_completed(
    filename: str, page_num: int | None, char_count: int
) -> None:
    logger.info(
        "Gemini Vision OCR completed on %s | extracted_chars=%d",
        _target_label(filename, page_num),
        char_count,
    )


def log_ocr_rate_limit_retry(
    filename: str,
    page_num: int | None,
    attempt: int,
    max_retries: int,
    delay: float,
) -> None:
    logger.warning(
        "Rate limit hit during OCR on %s (attempt %d/%d). Retrying in %.1fs...",
        _target_label(filename, page_num),
        attempt,
        max_retries,
        delay,
    )


def log_ocr_failed(filename: str, page_num: int | None = None) -> None:
    logger.exception("Gemini Vision OCR failed on %s.", _target_label(filename, page_num))
