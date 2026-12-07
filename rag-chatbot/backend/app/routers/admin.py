"""Company-scoped admin endpoints: analytics, full conversation browser, and company profile."""

from __future__ import annotations

import logging
import threading
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import TenantAuthContext, require_company_admin
from app.db.models import User, UserRole
from app.db.session import get_db
from app.ml.topic_clustering import warm_up
from app.models.schemas import (
    AdminCompanyInfoResponse,
    AdminConversationDetailResponse,
    AdminConversationListResponse,
    AdminConversationSummary,
    AdminTeamMember,
    AnalyticsResponse,
    DeleteDemoResponse,
    MessageResponse,
    Source,
)
from app.services import analytics_service, conversation_service, question_log

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["admin"])


def _warm_up() -> None:
    try:
        warm_up()
        logger.info("UMAP warm-up finished; topic clustering is ready.")
    except Exception:
        logger.exception("UMAP warm-up failed; the first analytics request will be slower.")


# numba compiles UMAP on first use (tens of seconds); do it before anyone opens the dashboard.
threading.Thread(target=_warm_up, name="umap-warm-up", daemon=True).start()


@router.get(
    "/company",
    response_model=AdminCompanyInfoResponse,
    summary="Return the authenticated admin's company info, /c/{slug} link, and admin team",
)
def get_admin_company(
    auth: TenantAuthContext = Depends(require_company_admin),
    db: Session = Depends(get_db),
) -> AdminCompanyInfoResponse:
    admins = list(
        db.execute(
            select(User)
            .where(User.company_id == auth.company.id, User.role == UserRole.ADMIN)
            .order_by(User.created_at.asc())
        ).scalars()
    )
    return AdminCompanyInfoResponse(
        id=auth.company.id,
        name=auth.company.name,
        slug=auth.company.slug,
        chat_url_path=f"/c/{auth.company.slug}",
        logo_url=auth.company.logo_url,
        welcome_message=auth.company.welcome_message,
        primary_color=auth.company.primary_color,
        admins=[
            AdminTeamMember(
                id=a.id,
                email=a.email,
                full_name=a.full_name,
                is_active=a.is_active,
                last_login_at=a.last_login_at,
            )
            for a in admins
        ],
    )


@router.get(
    "/analytics",
    response_model=AnalyticsResponse,
    summary="Company-scoped question analytics with automatic topic clustering",
)
async def get_analytics(
    days: int = Query(30, ge=1, le=365, description="Range in days, counting today."),
    tz_offset_minutes: int = Query(
        0,
        ge=-840,
        le=840,
        description="The browser's Date#getTimezoneOffset(), for local days and hours.",
    ),
    auth: TenantAuthContext = Depends(require_company_admin),
) -> AnalyticsResponse:
    try:
        return await run_in_threadpool(
            analytics_service.build_analytics,
            auth.company.id,
            days,
            tz_offset_minutes,
            admin_id=auth.user.id,
        )
    except Exception as exc:
        logger.exception("Building analytics failed.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while building analytics.",
        ) from exc


@router.delete(
    "/analytics/demo-questions",
    response_model=DeleteDemoResponse,
    summary="Remove demo questions for the authenticated admin's company only",
)
async def delete_demo_questions(
    auth: TenantAuthContext = Depends(require_company_admin),
) -> DeleteDemoResponse:
    deleted = await run_in_threadpool(
        question_log.delete_demo_questions,
        auth.company.id,
        admin_id=auth.user.id,
    )
    analytics_service.invalidate_cache(auth.company.id)
    logger.info("Deleted %d demo questions for company %s.", deleted, auth.company.id)
    return DeleteDemoResponse(status="ok", deleted_questions=deleted)


@router.get(
    "/conversations",
    response_model=AdminConversationListResponse,
    summary="Browse all customer conversations belonging to the admin's company",
)
def list_company_conversations(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    search: str | None = Query(default=None, max_length=200),
    auth: TenantAuthContext = Depends(require_company_admin),
    db: Session = Depends(get_db),
) -> AdminConversationListResponse:
    rows, total = conversation_service.list_company_conversations(
        db,
        company_id=auth.company.id,
        page=page,
        limit=limit,
        search=search,
    )
    return AdminConversationListResponse(
        conversations=[
            AdminConversationSummary(
                id=conv.id,
                title=conv.title,
                visitor_id=user.id,
                visitor_name=user.full_name,
                message_count=conv.message_count,
                created_at=conv.created_at,
                updated_at=conv.updated_at,
            )
            for conv, user in rows
        ],
        total=total,
        page=page,
        limit=limit,
    )


@router.get(
    "/conversations/{conversation_id}",
    response_model=AdminConversationDetailResponse,
    summary="View a full customer conversation thread belonging to the admin's company",
)
def get_company_conversation(
    conversation_id: UUID,
    auth: TenantAuthContext = Depends(require_company_admin),
    db: Session = Depends(get_db),
) -> AdminConversationDetailResponse:
    result = conversation_service.get_company_conversation(
        db,
        company_id=auth.company.id,
        conversation_id=conversation_id,
    )
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )
    conv, user, messages = result
    return AdminConversationDetailResponse(
        id=conv.id,
        title=conv.title,
        visitor_id=user.id,
        visitor_name=user.full_name,
        message_count=conv.message_count,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=[
            MessageResponse(
                id=m.id,
                role=m.role,  # type: ignore[arg-type]
                content=m.content,
                sources=[Source(**s) for s in (m.sources or [])],
                feedback=m.feedback,  # type: ignore[arg-type]
                response_ms=m.response_ms,
                created_at=m.created_at,
            )
            for m in messages
        ],
    )
