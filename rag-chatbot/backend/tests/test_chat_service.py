from types import SimpleNamespace

import pytest

from app.models.schemas import ChatResponse
from app.services import chat_service


class EmptyVectorStore:
    def __init__(self):
        self.get_calls = []
        self.search_calls = []

    def get(self, **kwargs):
        self.get_calls.append(kwargs)
        return {"ids": [], "metadatas": []}

    def similarity_search_with_relevance_scores(self, *args, **kwargs):
        self.search_calls.append((args, kwargs))
        return []


def test_empty_tenant_index_returns_unanswered_without_global_search(monkeypatch):
    store = EmptyVectorStore()
    monkeypatch.setattr(chat_service, "get_vectorstore", lambda: store)
    response = chat_service.ChatService().ask("Where is my order?", company_id="tenant-a")

    assert isinstance(response, ChatResponse)
    assert response.sources == []
    assert "knowledge base" in response.answer
    assert store.get_calls[0]["where"] == {"company_id": "tenant-a"}
    assert store.search_calls == []


def test_empty_message_is_rejected():
    with pytest.raises(ValueError, match="Message"):
        chat_service.ChatService().ask("   ", company_id="tenant-a")


def test_company_id_is_required():
    with pytest.raises(ValueError, match="company_id"):
        chat_service.ChatService().ask("hello")


def test_session_history_is_scoped_by_company():
    chat_service._sessions.clear()
    chat_service._save_turn("tenant-a", "same-session", "Hi", "Hello")
    assert chat_service._get_history("tenant-a", "same-session") == [("Hi", "Hello")]
    assert chat_service._get_history("tenant-b", "same-session") == []
