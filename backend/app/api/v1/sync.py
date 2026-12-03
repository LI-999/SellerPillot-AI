"""Synchronization trigger and job history endpoints."""

import logging

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal, get_db
from app.core.deps import AuthContext, get_current_context
from app.schemas.common import ApiResponse, PaginatedData
from app.schemas.sync import SyncJobRead, SyncTriggerRequest, SyncTriggerResponse
from app.services.sync_service import create_sync_job, execute_sync_job, list_sync_jobs
from app.tasks.sync_tasks import run_store_sync

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/sync", tags=["sync"])


def _run_sync_in_background(job_id: int) -> None:
    db = SessionLocal()
    try:
        execute_sync_job(db, job_id)
    finally:
        db.close()


def dispatch_sync_job(job_id: int) -> str | None:
    """Enqueue sync job via Celery; returns Celery task id if queued."""
    async_result = run_store_sync.delay(job_id)
    return str(async_result.id)


def get_sync_dispatcher():
    """FastAPI dependency returning the sync task dispatcher."""
    return dispatch_sync_job


@router.post("/trigger", response_model=ApiResponse[SyncTriggerResponse], summary="Trigger store sync")
def trigger_sync(
    payload: SyncTriggerRequest,
    background_tasks: BackgroundTasks,
    ctx: AuthContext = Depends(get_current_context),
    db: Session = Depends(get_db),
    dispatcher=Depends(get_sync_dispatcher),
) -> ApiResponse[SyncTriggerResponse]:
    """Create a sync job and enqueue it to Celery (with dev fallback if broker unavailable)."""
    job = create_sync_job(db, ctx.store_id, payload.job_type)
    celery_task_id: str | None = None
    try:
        celery_task_id = dispatcher(job.id)
        if celery_task_id:
            job.celery_task_id = celery_task_id
            db.commit()
            db.refresh(job)
    except Exception as exc:
        logger.warning("Celery dispatch failed (%s); falling back in dev", exc.__class__.__name__)
        if not settings.is_production:
            background_tasks.add_task(_run_sync_in_background, job.id)

    return ApiResponse(
        data=SyncTriggerResponse(
            job_id=job.id,
            status=job.status,
            sync_mode=job.sync_mode,
            job_type=job.job_type,
            celery_task_id=job.celery_task_id,
        )
    )


@router.get("/jobs", response_model=ApiResponse[PaginatedData[SyncJobRead]], summary="List sync jobs")
def get_sync_jobs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: AuthContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> ApiResponse[PaginatedData[SyncJobRead]]:
    """List synchronization job logs for the authenticated store."""
    return ApiResponse(data=list_sync_jobs(db, ctx.store_id, page=page, page_size=page_size))
