"""Company-scoped RAG chat orchestration (stateless; history is persisted in PostgreSQL)."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from uuid import UUID

from app.core.config import settings
from app.core.gemini import contextualize_question, generate_grounded_answer
from app.ml.reranker import rerank_matches
from app.models.schemas import Source
from app.services.vectorstore import (
    METADATA_COMPANY_ID_KEY,
    METADATA_FILENAME_KEY,
    METADATA_PAGE_KEY,
    get_vectorstore,
)

logger = logging.getLogger(__name__)
UNANSWERED_MESSAGE_EN = "I’m sorry, but I couldn’t find that information in this company’s knowledge base."
UNANSWERED_MESSAGE_AR = "آسف، لم أجد هذه المعلومة في قاعدة المعرفة الخاصة بالشركة."


def _unanswered_message(message: str) -> str:
    return (
        UNANSWERED_MESSAGE_AR
        if any("\u0600" <= char <= "\u06ff" for char in message)
        else UNANSWERED_MESSAGE_EN
    )


@dataclass(frozen=True)
class RAGAnswer:
    answer: str
    sources: list[Source] = field(default_factory=list)


class ChatService:
    """Retrieve company-owned chunks and generate source-grounded answers."""

    def ask(
        self,
        message: str,
        *,
        company_id: UUID | str,
        history: list[tuple[str, str]] | None = None,
    ) -> RAGAnswer:
        message = (message or "").strip()
        company_str = str(company_id).strip() if company_id is not None else ""
        if not message:
            raise ValueError("Message must not be empty or whitespace-only.")
        if not company_str:
            raise ValueError("company_id is required for company-scoped chat.")

        bounded_history = list(history[-settings.chat_max_history_turns :]) if history else []
        search_query = (
            contextualize_question(message, bounded_history) if bounded_history else message
        )
        vectorstore = get_vectorstore()

        # Always filter ChromaDB by company_id. Never run an unfiltered retrieval.
        tenant_filter = {METADATA_COMPANY_ID_KEY: company_str}
        tenant_data = vectorstore.get(where=tenant_filter, include=["metadatas"])
        if not (tenant_data.get("ids") or []):
            return RAGAnswer(answer=_unanswered_message(message), sources=[])

        retrieval_k = (
            max(1, settings.reranker_candidates_k)
            if settings.reranker_enabled
            else max(1, settings.chat_top_k)
        )
        matches = vectorstore.similarity_search_with_relevance_scores(
            search_query,
            k=retrieval_k,
            filter=tenant_filter,
        )
        relevant = [
            (doc, float(score))
            for doc, score in matches
            if float(score) >= settings.chat_min_relevance_score
        ]
        if not relevant:
            return RAGAnswer(answer=_unanswered_message(message), sources=[])

        if settings.reranker_enabled:
            relevant = rerank_matches(
                search_query,
                relevant,
                top_n=settings.reranker_top_n,
                min_score=settings.reranker_min_score,
            )
            if not relevant:
                return RAGAnswer(answer=_unanswered_message(message), sources=[])

        context_blocks: list[str] = []
        for index, (doc, _score) in enumerate(relevant):
            filename = str(doc.metadata.get(METADATA_FILENAME_KEY, "unknown"))
            page = doc.metadata.get(METADATA_PAGE_KEY)
            page_label = f"page {page}" if isinstance(page, int) and page >= 1 else "text document"
            context_blocks.append(f"[{index}] {filename} ({page_label}): {doc.page_content}")

        generated = generate_grounded_answer(message, context_blocks)
        if not generated.grounded:
            return RAGAnswer(
                answer=generated.answer or _unanswered_message(message),
                sources=[],
            )

        sources: list[Source] = []
        seen: set[tuple[str, int | None]] = set()
        for index in generated.cited_indices:
            if not isinstance(index, int) or index < 0 or index >= len(relevant):
                continue
            doc = relevant[index][0]
            filename = str(doc.metadata.get(METADATA_FILENAME_KEY, "")).strip()
            if not filename:
                continue
            raw_page = doc.metadata.get(METADATA_PAGE_KEY)
            page = raw_page if isinstance(raw_page, int) and raw_page >= 1 else None
            key = (filename, page)
            if key in seen:
                continue
            seen.add(key)
            snippet = " ".join(doc.page_content.split())[:250]
            sources.append(Source(filename=filename, page=page, snippet=snippet))

        if not sources:
            return RAGAnswer(answer=_unanswered_message(message), sources=[])
        return RAGAnswer(answer=generated.answer.strip(), sources=sources)
