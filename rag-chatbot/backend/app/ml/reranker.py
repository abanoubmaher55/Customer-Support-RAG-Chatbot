"""Hosted multilingual cross-encoder reranker (Cohere / Jina REST API)."""

from __future__ import annotations

import time
from typing import Any

import httpx

from app.core.config import settings
from app.logger import chat as chat_log


def rerank_matches(
    query: str,
    matches: list[tuple[Any, float]],
    *,
    top_n: int | None = None,
    min_score: float | None = None,
    api_key: str | None = None,
    http_client: Any | None = None,
) -> list[tuple[Any, float]]:
    """Rerank (Document, score) pairs via a hosted rerank API and return top_n matches."""
    if not matches:
        return []

    limit = max(1, top_n if top_n is not None else settings.reranker_top_n)
    threshold = min_score if min_score is not None else settings.reranker_min_score
    active_key = (api_key if api_key is not None else settings.reranker_api_key).strip()

    if not active_key:
        chat_log.log_rerank_failed(ValueError("RERANKER_API_KEY is not configured."))
        return matches[:limit]

    documents = [doc.page_content for doc, _score in matches]
    payload = {
        "model": settings.reranker_model,
        "query": query,
        "documents": documents,
        "top_n": limit,
    }
    headers = {
        "Authorization": f"Bearer {active_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }

    start_time = time.perf_counter()
    try:
        if http_client is not None:
            response = http_client.post(
                settings.reranker_api_url,
                headers=headers,
                json=payload,
                timeout=settings.reranker_timeout_seconds,
            )
        else:
            with httpx.Client(timeout=settings.reranker_timeout_seconds) as client:
                response = client.post(
                    settings.reranker_api_url,
                    headers=headers,
                    json=payload,
                )
        response.raise_for_status()
        data = response.json()
        results = data.get("results")
        if not isinstance(results, list):
            raise ValueError("Rerank API response missing 'results' list.")

        ordered = sorted(
            results,
            key=lambda item: float(item["relevance_score"]),
            reverse=True,
        )

        reranked: list[tuple[Any, float]] = []
        for item in ordered:
            index = int(item["index"])
            score = float(item["relevance_score"])
            if index < 0 or index >= len(matches):
                continue
            if score < threshold:
                continue
            reranked.append((matches[index][0], score))
            if len(reranked) == limit:
                break
    except Exception as exc:
        chat_log.log_rerank_failed(exc)
        return matches[:limit]

    elapsed_ms = (time.perf_counter() - start_time) * 1000
    chat_log.log_rerank_completed(len(matches), len(reranked), elapsed_ms)
    return reranked


def warm_up() -> None:
    """No-op for hosted API rerankers (kept for startup hook compatibility)."""
    return None