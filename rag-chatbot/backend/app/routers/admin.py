import logging
import threading

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.concurrency import run_in_threadpool

from app.models.schemas import AnalyticsResponse, DeleteDemoResponse
from app.services import analytics_service, question_log
from app.services.topic_clustering import warm_up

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
    "/analytics",
    response_model=AnalyticsResponse,
    summary="Question analytics with automatic topic clustering (UMAP + HDBSCAN / K-Means)",
)
async def get_analytics(
    days: int = Query(30, ge=1, le=365, description="Range in days, counting today."),
    tz_offset_minutes: int = Query(
        0, ge=-840, le=840, description="The browser's Date#getTimezoneOffset(), for local days and hours."
    ),
) -> AnalyticsResponse:
    try:
        return await run_in_threadpool(analytics_service.build_analytics, days, tz_offset_minutes)
    except Exception as exc:
        logger.exception("Building analytics failed.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while building analytics.",
        ) from exc


@router.delete(
    "/analytics/demo-questions",
    response_model=DeleteDemoResponse,
    summary="Remove the sample questions added by scripts/seed_demo_questions.py",
)
async def delete_demo_questions() -> DeleteDemoResponse:
    deleted = await run_in_threadpool(question_log.delete_demo_questions)
    analytics_service.invalidate_cache()
    logger.info("Deleted %d demo questions.", deleted)
    return DeleteDemoResponse(status="ok", deleted_questions=deleted)
