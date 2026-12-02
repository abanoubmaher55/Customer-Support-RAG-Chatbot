import logging
import time

from fastapi import APIRouter, Depends, HTTPException, status

from app.models.schemas import ChatRequest, ChatResponse, Source
from app.services.chat_service import ChatService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["chat"])


def get_chat_service() -> ChatService:
    """Dependency provider for ChatService."""
    return ChatService()


def _build_mock_chat_response(request: ChatRequest) -> ChatResponse:
    return ChatResponse(
        answer=(
            f"[Mock Response] Received your question: '{request.message}'. "
            "ChatService is not implemented yet; this mock response will be "
            "replaced automatically once Person 2 completes the RAG pipeline."
        ),
        sources=[
            Source(
                filename="policy.pdf",
                page=2,
                snippet="Mock excerpt: Eligible products can be returned within 14 days of delivery.",
            )
        ],
    )


@router.post(
    "",
    response_model=ChatResponse,
    status_code=status.HTTP_200_OK,
    summary="Ask the customer-support RAG chatbot",
)
async def chat(
    request: ChatRequest,
    chat_service: ChatService = Depends(get_chat_service),
) -> ChatResponse:
    start_time = time.perf_counter()
    logger.info(
        "POST /chat received | session_id=%s | message_len=%d",
        request.session_id,
        len(request.message),
    )

    try:
        response = chat_service.ask(
            message=request.message,
            session_id=request.session_id,
        )
    except NotImplementedError:
        logger.warning(
            "ChatService.ask is not implemented yet; returning mock response | session_id=%s",
            request.session_id,
        )
        response = _build_mock_chat_response(request)
    except HTTPException:
        raise
    except ValueError as exc:
        logger.warning("Invalid chat request: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        logger.exception("Unexpected error while processing chat request.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while generating the answer.",
        ) from exc

    elapsed_ms = (time.perf_counter() - start_time) * 1000
    logger.info(
        "POST /chat completed | session_id=%s | sources=%d | elapsed_ms=%.1f",
        request.session_id,
        len(response.sources),
        elapsed_ms,
    )
    return response
