"""Celery task definitions for asynchronous store synchronization."""

import logging

from app.core.database import SessionLocal
from app.services.sync_service import execute_sync_job
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="app.tasks.sync_tasks.run_store_sync")
def run_store_sync(job_id: int) -> dict[str, object]:
    """Execute a pending ``sync_job`` inside a Celery worker session."""
    db = SessionLocal()
    try:
        job = execute_sync_job(db, job_id)
        return {
            "job_id": job.id,
            "status": job.status,
            "products_synced": job.products_synced,
            "orders_synced": job.orders_synced,
            "inventory_synced": job.inventory_synced,
        }
    except Exception as exc:
        logger.error("Celery sync task failed for job_id=%s: %s", job_id, exc.__class__.__name__)
        raise
    finally:
        db.close()
