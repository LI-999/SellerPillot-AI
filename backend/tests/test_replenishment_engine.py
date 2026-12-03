"""Unit tests for deterministic replenishment engine and plan persistence service."""

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.adapters.mock_provider import MockAmazonAdapter
from app.core.exceptions import NotFoundError
from app.models.store import AmazonStore
from app.services.replenishment_engine import calculate_sku_replenishment
from app.services.replenishment_service import (
    calculate_and_save_plans,
    list_plans,
    update_plan_status,
)
from app.services.sync_service import create_sync_job, execute_sync_job


def test_prd_reference_replenishment_formula() -> None:
    # Exact PRD example: sales_30d=300, fulfillable=80, eligible_inbound=50, lead=15, safety=7 -> 90
    res = calculate_sku_replenishment(
        sku="SKU-PRD",
        asin="B0PRD",
        sales_30d=300,
        fulfillable_qty=80,
        inbound_eligible_qty=50,
        lead_time_days=15,
        safety_stock_days=7,
    )
    assert res.daily_sales == Decimal("10.0000")
    assert res.target_stock == Decimal("220.00")
    assert res.recommended_qty == 90
    assert res.skipped_reason is None
    assert res.calculation_snapshot["recommended_qty"] == 90


def test_replenishment_edge_cases_and_rounding() -> None:
    # Fractional target_stock rounds UP via math.ceil
    res_ceil = calculate_sku_replenishment(
        sku="SKU-CEIL",
        asin="B0CEIL",
        sales_30d=10,
        fulfillable_qty=0,
        inbound_eligible_qty=0,
        lead_time_days=10,
        safety_stock_days=0,
    )
    # 10/30 * 10 = 3.33 -> ceil = 4
    assert res_ceil.target_stock == Decimal("3.33")
    assert res_ceil.recommended_qty == 4

    # Surplus inventory -> max(0, ...) = 0
    res_surplus = calculate_sku_replenishment(
        sku="SKU-FULL",
        asin="B0FULL",
        sales_30d=30,
        fulfillable_qty=100,
        inbound_eligible_qty=20,
        lead_time_days=15,
        safety_stock_days=7,
    )
    assert res_surplus.recommended_qty == 0

    # Missing inventory -> INSUFFICIENT_DATA
    res_missing = calculate_sku_replenishment(
        sku="SKU-MISS",
        asin="B0MISS",
        sales_30d=60,
        fulfillable_qty=None,
        inbound_eligible_qty=0,
        lead_time_days=15,
        safety_stock_days=7,
    )
    assert res_missing.skipped_reason == "INSUFFICIENT_DATA"
    assert res_missing.recommended_qty == 0

    # Zero sales -> NO_RECENT_SALES
    res_zero = calculate_sku_replenishment(
        sku="SKU-ZERO",
        asin="B0ZERO",
        sales_30d=0,
        fulfillable_qty=50,
        inbound_eligible_qty=0,
        lead_time_days=15,
        safety_stock_days=7,
    )
    assert res_zero.skipped_reason == "NO_RECENT_SALES"
    assert res_zero.recommended_qty == 0

    with pytest.raises(ValueError):
        calculate_sku_replenishment(
            sku="BAD",
            asin="B0",
            sales_30d=30,
            fulfillable_qty=10,
            inbound_eligible_qty=0,
            lead_time_days=0,
            safety_stock_days=7,
        )


def test_replenishment_service_persistence_and_status_flow(db_session) -> None:
    ref = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)
    store = AmazonStore(
        store_name="Rep Store",
        seller_id="S-REP",
        marketplace_id="ATVPDKIKX0DER",
        region="NA",
    )
    other_store = AmazonStore(
        store_name="Other Store",
        seller_id="S-OTHER",
        marketplace_id="ATVPDKIKX0DER",
        region="NA",
    )
    db_session.add_all([store, other_store])
    db_session.commit()
    db_session.refresh(store)

    job = create_sync_job(db_session, store.id, "FULL")
    execute_sync_job(db_session, job.id, adapter=MockAmazonAdapter(reference_now=ref))

    calc1 = calculate_and_save_plans(db_session, store.id, as_of=ref)
    assert calc1.skipped_insufficient_data == 2
    assert calc1.skipped_no_recent_sales == 2
    assert calc1.generated_count == 14

    # Re-running updates PENDING plans instead of duplicating them
    calc2 = calculate_and_save_plans(db_session, store.id, lead_time_days=20, as_of=ref)
    assert calc2.generated_count == 14
    listed = list_plans(db_session, store.id, page_size=50)
    assert listed.summary.pending_count == 14

    target_plan = listed.items[0]
    updated = update_plan_status(db_session, store.id, target_plan.id, "CONFIRMED")
    assert updated.status == "CONFIRMED"

    # Cross-store status update blocked
    with pytest.raises(NotFoundError):
        update_plan_status(db_session, other_store.id, target_plan.id, "IGNORED")
