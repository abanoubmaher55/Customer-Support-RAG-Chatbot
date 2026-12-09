import logging

logger = logging.getLogger("app.chat")


def log_question_embed_failed(exc: Exception) -> None:
    logger.warning(
        "Embedding the question for analytics failed (will retry later): %s", exc
    )


def log_question_record_failed() -> None:
    logger.exception("Recording the question for analytics failed.")


def log_chat_received(session_id: str | None, message_len: int) -> None:
    logger.info(
        "POST /chat received | session_id=%s | message_len=%d",
        session_id,
        message_len,
    )


def log_chat_invalid_request(exc: Exception) -> None:
    logger.warning("Invalid chat request: %s", exc)


def log_chat_unexpected_error() -> None:
    logger.exception("Unexpected error while processing chat request.")


def log_chat_completed(
    session_id: str | None, sources_count: int, elapsed_ms: float
) -> None:
    logger.info(
        "POST /chat completed | session_id=%s | sources=%d | elapsed_ms=%.1f",
        session_id,
        sources_count,
        elapsed_ms,
    )


def log_rerank_completed(
    candidates_count: int, selected_count: int, elapsed_ms: float
) -> None:
    logger.info(
        "Reranking completed | candidates=%d | selected=%d | elapsed_ms=%.1f",
        candidates_count,
        selected_count,
        elapsed_ms,
    )


def log_rerank_failed(exc: Exception) -> None:
    logger.warning(
        "Cross-encoder reranking failed; falling back to vector search order: %s",
        exc,
    )