"""Company-scoped RAG chat orchestration with bounded in-process session memory."""

import logging
import threading
from collections import OrderedDict
from dataclasses import dataclass, field

from app.core.config import settings
from app.core.gemini import contextualize_question, generate_grounded_answer
from app.models.schemas import ChatResponse, Source
from app.services.vectorstore import (
    METADATA_COMPANY_ID_KEY, METADATA_FILENAME_KEY, METADATA_PAGE_KEY, get_vectorstore,
)

logger = logging.getLogger(__name__)
UNANSWERED_MESSAGE_EN = "I’m sorry, but I couldn’t find that information in this company’s knowledge base."
UNANSWERED_MESSAGE_AR = "آسف، لم أجد هذه المعلومة في قاعدة المعرفة الخاصة بالشركة." 


def _unanswered_message(message: str) -> str:
    return UNANSWERED_MESSAGE_AR if any("\u0600" <= char <= "\u06ff" for char in message) else UNANSWERED_MESSAGE_EN

@dataclass
class _Session:
    turns: list[tuple[str, str]] = field(default_factory=list)

# Module-level store (not instance state), guarded for concurrent FastAPI requests.
_sessions: OrderedDict[tuple[str, str], _Session] = OrderedDict()
_sessions_lock = threading.RLock()


def _get_history(company_id: str, session_id: str | None) -> list[tuple[str, str]]:
    if not session_id:
        return []
    key = (company_id, session_id)
    with _sessions_lock:
        session = _sessions.get(key)
        if session is None:
            return []
        _sessions.move_to_end(key)
        return list(session.turns[-settings.chat_max_history_turns:])


def _save_turn(company_id: str, session_id: str | None, message: str, answer: str) -> None:
    if not session_id:
        return
    key = (company_id, session_id)
    with _sessions_lock:
        session = _sessions.setdefault(key, _Session())
        session.turns.append((message, answer))
        session.turns = session.turns[-settings.chat_max_history_turns:]
        _sessions.move_to_end(key)
        while len(_sessions) > settings.chat_max_sessions:
            _sessions.popitem(last=False)


class ChatService:
    """Retrieve company-owned chunks and generate source-grounded answers."""

    def ask(self, message: str, session_id: str | None = None, company_id: str | None = None) -> ChatResponse:
        message = (message or "").strip()
        company_id = (company_id or "").strip()
        if not message:
            raise ValueError("Message must not be empty or whitespace-only.")
        if not company_id:
            raise ValueError("company_id is required for company-scoped chat.")

        history = _get_history(company_id, session_id)
        search_query = contextualize_question(message, history) if history else message
        vectorstore = get_vectorstore()

        # Count only this tenant's chunks. Never run an unfiltered retrieval.
        tenant_filter = {METADATA_COMPANY_ID_KEY: company_id}
        tenant_data = vectorstore.get(where=tenant_filter, include=["metadatas"])
        if not (tenant_data.get("ids") or []):
            return self._finish(company_id, session_id, message, _unanswered_message(message), [])

        matches = vectorstore.similarity_search_with_relevance_scores(
            search_query, k=max(1, settings.chat_top_k), filter=tenant_filter
        )
        relevant = [(doc, float(score)) for doc, score in matches if float(score) >= settings.chat_min_relevance_score]
        if not relevant:
            return self._finish(company_id, session_id, message, _unanswered_message(message), [])

        context_blocks: list[str] = []
        for index, (doc, _score) in enumerate(relevant):
            filename = str(doc.metadata.get(METADATA_FILENAME_KEY, "unknown"))
            page = doc.metadata.get(METADATA_PAGE_KEY)
            page_label = f"page {page}" if isinstance(page, int) and page >= 1 else "text document"
            context_blocks.append(f"[{index}] {filename} ({page_label}): {doc.page_content}")

        generated = generate_grounded_answer(message, context_blocks)
        if not generated.grounded:
            return self._finish(company_id, session_id, message, generated.answer or _unanswered_message(message), [])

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
            return self._finish(company_id, session_id, message, _unanswered_message(message), [])
        return self._finish(company_id, session_id, message, generated.answer.strip(), sources)

    @staticmethod
    def _finish(company_id: str, session_id: str | None, message: str, answer: str, sources: list[Source]) -> ChatResponse:
        _save_turn(company_id, session_id, message, answer)
        return ChatResponse(answer=answer, sources=sources)
