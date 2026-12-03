"""Idempotent CLI script to seed the demo store and run an initial Mock sync."""

import logging

from app.core.database import SessionLocal
from app.services.store_service import get_or_create_default_store
from app.services.sync_service import create_sync_job, execute_sync_job

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def seed_demo_data() -> None:
    """Create the default demo store and populate 60-day Mock data idempotently."""
    db = SessionLocal()
    try:
        store = get_or_create_default_store(db)
        job = create_sync_job(db, store.id, job_type="FULL")
        finished = execute_sync_job(db, job.id)
        logger.info(
            "Demo seed complete: store_id=%s status=%s products=%s orders=%s inventory=%s",
            store.id,
            finished.status,
            finished.products_synced,
            finished.orders_synced,
            finished.inventory_synced,
        )
    finally:
        db.close()


if __name__ == "__main__":
    seed_demo_data()
