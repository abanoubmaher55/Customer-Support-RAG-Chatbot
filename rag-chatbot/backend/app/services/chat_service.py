from app.models.schemas import ChatResponse


class ChatService:
    """RAG chat service. Implemented by Person 2."""

    def ask(self, message: str, session_id: str | None = None) -> ChatResponse:
        """Retrieve relevant chunks and generate a grounded customer-support answer."""
        raise NotImplementedError("ChatService.ask is not implemented yet.")
