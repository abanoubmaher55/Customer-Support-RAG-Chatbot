import logging

logger = logging.getLogger("app.index")


# ---------------------------------------------------------------- router logs


def log_upload_received(filenames: list[str]) -> None:
    logger.info(
        "POST /index/upload received | file_count=%d | filenames=%s",
        len(filenames),
        filenames,
    )


def log_upload_validation_error(exc: Exception) -> None:
    logger.warning("Validation error during document indexing: %s", exc)


def log_upload_unexpected_error() -> None:
    logger.exception("Unexpected error while indexing uploaded files.")


def log_upload_completed(indexed_count: int, elapsed_ms: float) -> None:
    logger.info(
        "POST /index/upload completed | indexed_count=%d | elapsed_ms=%.1f",
        indexed_count,
        elapsed_ms,
    )


def log_status_received() -> None:
    logger.info("GET /index/status received")


def log_status_error() -> None:
    logger.exception("Unexpected error while retrieving index status.")


def log_status_completed(total_documents: int, total_chunks: int) -> None:
    logger.info(
        "GET /index/status completed | total_documents=%d | total_chunks=%d",
        total_documents,
        total_chunks,
    )


def log_list_documents_received() -> None:
    logger.info("GET /index/documents received")


def log_list_documents_error() -> None:
    logger.exception("Unexpected error while listing indexed documents.")


def log_list_documents_completed(count: int) -> None:
    logger.info("GET /index/documents completed | documents=%d", count)


def log_delete_document_received(filename: str) -> None:
    logger.info("DELETE /index/documents received | filename=%s", filename)


def log_delete_document_error(filename: str) -> None:
    logger.exception("Unexpected error while deleting '%s'.", filename)


def log_delete_document_completed(filename: str, deleted_chunks: int) -> None:
    logger.info(
        "DELETE /index/documents completed | filename=%s | deleted_chunks=%d",
        filename,
        deleted_chunks,
    )


def log_clear_index_received() -> None:
    logger.info("DELETE /index received")


def log_clear_index_error() -> None:
    logger.exception("Unexpected error while clearing index.")


def log_clear_index_completed(deleted_chunks: int) -> None:
    logger.info("DELETE /index completed | deleted_chunks=%d", deleted_chunks)


# ---------------------------------------------------------------- service logs


def log_rate_limit_retry(
    filename: str, attempt: int, max_retries: int, delay: float
) -> None:
    logger.warning(
        "Rate limit hit while indexing '%s' (attempt %d/%d). Retrying in %.1fs...",
        filename,
        attempt,
        max_retries,
        delay,
    )


def log_rollback_succeeded(filename: str, count: int) -> None:
    logger.warning("Rolled back %d partial chunks for '%s'.", count, filename)


def log_rollback_failed(filename: str, count: int) -> None:
    logger.exception("Rollback failed for '%s' (%d orphaned chunks).", filename, count)


def log_file_skipped(filename: str) -> None:
    logger.info("Skipping '%s': content hash unchanged.", filename)


def log_loading_file(filename: str) -> None:
    logger.info("Step 1/3: Loading '%s'...", filename)


def log_chunking_file(filename: str) -> None:
    logger.info("Step 2/3: Chunking '%s'...", filename)


def log_embedding_batches(
    filename: str, chunk_count: int, batch_count: int
) -> None:
    logger.info(
        "Step 3/3: Embedding and storing %d chunks in %d batch(es) for '%s'...",
        chunk_count,
        batch_count,
        filename,
    )


def log_replaced_chunks(filename: str, count: int) -> None:
    logger.info("Replaced %d outdated chunks for '%s'.", count, filename)


def log_indexing_failed(filename: str) -> None:
    logger.exception("Indexing failed for '%s'.", filename)


def log_deleted_document_chunks(filename: str, count: int) -> None:
    logger.info("Deleted %d chunks for '%s'.", count, filename)


def log_cleared_index_chunks(count: int) -> None:
    logger.info("Cleared %d chunks from index.", count)
