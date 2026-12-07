"""Tenant-scoped customer chat and persistent conversation history endpoints."""

from __future__ import annotations

import time
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import TenantAuthContext, require_company_customer
from app.db.models import Message, UserRole
from app.db.session import SessionLocal, get_db, set_rls_context
from app.logger import chat as chat_log
from app.ml import embeddings as ml_embeddings
from app.models.schemas import (
    ChatRequest,
    ChatResponse,
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationSummaryResponse,
    DeleteConversationResponse,
    MessageFeedbackRequest,
    MessageResponse,
    Source,
)
from app.services import conversation_service, question_log
from app.services.chat_service import ChatService

router = APIRouter(prefix="/c/{slug}", tags=["chat"])


def _log_question(
    message: str,
    *,
    company_id: UUID,
    conversation_id: UUID | None,
    user_id: UUID | None,
    message_id: UUID | None,
    sources: list[str],
    elapsed_ms: float,
    failed: bool = False,
) -> None:
    """Record the company-scoped question in PostgreSQL for admin analytics."""
    embedding = None
    if not failed:
        try:
            embedding = ml_embeddings.embed_for_clustering([message])[0]
        except Exception as exc:
            chat_log.log_question_embed_failed(exc)
    try:
        question_log.record_question(
            message,
            company_id=company_id,
            conversation_id=conversation_id,
            user_id=user_id,
            message_id=message_id,
            sources=sources,
            response_ms=elapsed_ms,
            failed=failed,
            embedding=embedding,
            actor_role=UserRole.CUSTOMER,
        )
    except Exception:
        chat_log.log_question_record_failed()


def _to_message_response(msg: Message) -> MessageResponse:
    return MessageResponse(
        id=msg.id,
        role=msg.role,  # type: ignore[arg-type]
        content=msg.content,
        sources=[Source(**s) for s in (msg.sources or [])],
        feedback=msg.feedback,  # type: ignore[arg-type]
        response_ms=msg.response_ms,
        created_at=msg.created_at,
    )


def get_chat_service() -> ChatService:
    """Dependency provider for ChatService."""
    return ChatService()


@router.get(
    "/conversations",
    response_model=ConversationListResponse,
    summary="List the current visitor's saved conversations for this company",
)
def list_conversations(
    auth: TenantAuthContext = Depends(require_company_customer),
    db: Session = Depends(get_db),
) -> ConversationListResponse:
    conversations = conversation_service.list_user_conversations(
        db,
        company_id=auth.company.id,
        user_id=auth.user.id,
    )
    return ConversationListResponse(
        conversations=[
            ConversationSummaryResponse(
                id=c.id,
                title=c.title,
                message_count=c.message_count,
                created_at=c.created_at,
                updated_at=c.updated_at,
            )
            for c in conversations
        ]
    )


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationDetailResponse,
    summary="Load all messages in one of the current visitor's conversations",
)
def get_conversation(
    conversation_id: UUID,
    auth: TenantAuthContext = Depends(require_company_customer),
    db: Session = Depends(get_db),
) -> ConversationDetailResponse:
    conv = conversation_service.get_user_conversation(
        db,
        company_id=auth.company.id,
        user_id=auth.user.id,
        conversation_id=conversation_id,
    )
    if conv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )
    messages = conversation_service.get_conversation_messages(
        db,
        company_id=auth.company.id,
        conversation_id=conv.id,
    )
    return ConversationDetailResponse(
        id=conv.id,
        title=conv.title,
        message_count=conv.message_count,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=[_to_message_response(m) for m in messages],
    )


@router.delete(
    "/conversations/{conversation_id}",
    response_model=DeleteConversationResponse,
    summary="Delete one of the current visitor's conversations",
)
def delete_conversation(
    conversation_id: UUID,
    auth: TenantAuthContext = Depends(require_company_customer),
    db: Session = Depends(get_db),
) -> DeleteConversationResponse:
    deleted = conversation_service.delete_user_conversation(
        db,
        company_id=auth.company.id,
        user_id=auth.user.id,
        conversation_id=conversation_id,
    )
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )
    return DeleteConversationResponse(status="ok", conversation_id=conversation_id)


@router.patch(
    "/messages/{message_id}/feedback",
    response_model=MessageResponse,
    summary="Save helpful ('up') or not-helpful ('down') feedback on an assistant reply",
)
def set_message_feedback(
    message_id: UUID,
    body: MessageFeedbackRequest,
    auth: TenantAuthContext = Depends(require_company_customer),
    db: Session = Depends(get_db),
) -> MessageResponse:
    updated = conversation_service.update_message_feedback(
        db,
        company_id=auth.company.id,
        user_id=auth.user.id,
        message_id=message_id,
        feedback=body.feedback,
    )
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assistant message not found.",
        )
    return _to_message_response(updated)


@router.post(
    "/chat",
    response_model=ChatResponse,
    status_code=status.HTTP_200_OK,
    summary="Ask this company's RAG chatbot and persist the exchange in PostgreSQL",
)
async def chat(
    request: ChatRequest,
    background_tasks: BackgroundTasks,
    auth: TenantAuthContext = Depends(require_company_customer),
    db: Session = Depends(get_db),
    chat_service: ChatService = Depends(get_chat_service),
) -> ChatResponse:
    start_time = time.perf_counter()

    # 1. Load existing conversation + history, or create a new one (RLS-enforced).
    if request.conversation_id is not None:
        conv = conversation_service.get_user_conversation(
            db,
            company_id=auth.company.id,
            user_id=auth.user.id,
            conversation_id=request.conversation_id,
        )
        if conv is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation not found.",
            )
        history = conversation_service.get_recent_turns(
            db,
            company_id=auth.company.id,
            conversation_id=conv.id,
            max_turns=settings.chat_max_history_turns,
        )
        conv_id = conv.id
        conv_title = conv.title
    else:
        conv = conversation_service.create_conversation(
            db,
            company_id=auth.company.id,
            user_id=auth.user.id,
            title=conversation_service.title_from_question(request.message),
        )
        history = []
        conv_id = conv.id
        conv_title = conv.title

    chat_log.log_chat_received(str(conv_id), len(request.message))

    # 2. Run RAG retrieval & generation in a worker thread (no shared DB session).
    try:
        rag_result = await run_in_threadpool(
            chat_service.ask,
            request.message,
            company_id=auth.company.id,
            history=history,
        )
    except HTTPException:
        raise
    except ValueError as exc:
        chat_log.log_chat_invalid_request(exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        chat_log.log_chat_unexpected_error()
        _log_question(
            request.message,
            company_id=auth.company.id,
            conversation_id=conv_id,
            user_id=auth.user.id,
            message_id=None,
            sources=[],
            elapsed_ms=(time.perf_counter() - start_time) * 1000,
            failed=True,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while generating the answer.",
        ) from exc

    elapsed_ms = (time.perf_counter() - start_time) * 1000

    # 3. Persist both user & assistant messages under a fresh RLS-enforced transaction.
    with SessionLocal() as write_db:
        set_rls_context(
            write_db,
            role=UserRole.CUSTOMER,
            company_id=auth.company.id,
            user_id=auth.user.id,
        )
        user_msg, assistant_msg = conversation_service.save_exchange(
            write_db,
            company_id=auth.company.id,
            conversation_id=conv_id,
            question=request.message,
            answer=rag_result.answer,
            sources=rag_result.sources,
            response_ms=elapsed_ms,
        )

    chat_log.log_chat_completed(str(conv_id), len(rag_result.sources), elapsed_ms)
    background_tasks.add_task(
        _log_question,
        request.message,
        company_id=auth.company.id,
        conversation_id=conv_id,
        user_id=auth.user.id,
        message_id=user_msg.id,
        sources=[source.filename for source in rag_result.sources],
        elapsed_ms=elapsed_ms,
    )
    return ChatResponse(
        conversation_id=conv_id,
        title=conv_title,
        user_message_id=user_msg.id,
        assistant_message_id=assistant_msg.id,
        answer=rag_result.answer,
        sources=rag_result.sources,
    )
