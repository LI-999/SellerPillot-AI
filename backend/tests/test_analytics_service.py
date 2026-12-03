"""Unit tests for sales analytics, valid-order filtering, and store isolation."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.adapters.mock_provider import MockAmazonAdapter
from app.core.exceptions import ValidationAppError
from app.models.order import AmazonOrder, AmazonOrderItem
from app.models.product import AmazonProduct
from app.models.store import AmazonStore
from app.services.analytics_service import (
    get_sales_overview,
    get_sales_trend,
    get_top_selling_skus,
    list_products_with_sales,
)
from app.services.inventory_service import get_inventory_summary
from app.services.sync_service import create_sync_job, execute_sync_job


def test_analytics_excludes_canceled_and_matches_totals(db_session) -> None:
    ref = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)
    store = AmazonStore(
        store_name="Test Store",
        seller_id="S-ANA",
        marketplace_id="ATVPDKIKX0DER",
        region="NA",
        currency="USD",
        sync_mode="mock",
    )
    db_session.add(store)
    db_session.commit()
    db_session.refresh(store)

    job = create_sync_job(db_session, store.id, "FULL")
    execute_sync_job(db_session, job.id, adapter=MockAmazonAdapter(reference_now=ref))

    overview = get_sales_overview(db_session, store.id, days=30, as_of=ref)
    trend = get_sales_trend(db_session, store.id, days=30, as_of=ref)
    top_all = get_top_selling_skus(db_session, store.id, days=30, limit=50, as_of=ref)
    inv_summary = get_inventory_summary(db_session, store.id, as_of=ref)

    assert len(trend.points) == 30
    assert sum((pt.sales_amount for pt in trend.points), Decimal("0.00")) == overview.total_sales
    assert sum(pt.order_count for pt in trend.points) == overview.total_orders
    assert top_all.total_sales == overview.total_sales
    assert sum((i.sales_amount for i in top_all.items), Decimal("0.00")) == overview.total_sales
    assert overview.low_stock_count == inv_summary.high_risk_count + inv_summary.medium_risk_count

    # Verify SP-SSD-ENC-18 has exact 90 valid units (6 canceled orders of 2 units excluded)
    enc = next(i for i in top_all.items if i.sku == "SP-SSD-ENC-18")
    assert enc.units_sold == 90

    # Product list search
    prods = list_products_with_sales(db_session, store.id, keyword="SP-USBC-HUB-01", days=30, as_of=ref)
    assert prods.total == 1
    assert prods.items[0].units_sold == 300


def test_analytics_store_isolation_and_date_validation(db_session) -> None:
    s1 = AmazonStore(store_name="S1", seller_id="S1", marketplace_id="US", region="NA")
    s2 = AmazonStore(store_name="S2", seller_id="S2", marketplace_id="US", region="NA")
    db_session.add_all([s1, s2])
    db_session.commit()

    db_session.add(AmazonProduct(store_id=s1.id, sku="SKU-A", asin="A1", title="Prod A", price=Decimal("10.00")))
    o1 = AmazonOrder(
        store_id=s1.id,
        amazon_order_id="O-1",
        purchase_date=datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc),
        order_status="Shipped",
        order_total=Decimal("20.00"),
        currency="USD",
    )
    o_cancel = AmazonOrder(
        store_id=s1.id,
        amazon_order_id="O-2",
        purchase_date=datetime(2026, 12, 2, 11, 0, tzinfo=timezone.utc),
        order_status="Canceled",
        order_total=Decimal("50.00"),
        currency="USD",
    )
    db_session.add_all([o1, o_cancel])
    db_session.flush()
    db_session.add_all(
        [
            AmazonOrderItem(store_id=s1.id, order_id=o1.id, amazon_order_item_id="OI-1", sku="SKU-A", asin="A1", quantity=2, item_price=Decimal("10.00")),
            AmazonOrderItem(store_id=s1.id, order_id=o_cancel.id, amazon_order_item_id="OI-2", sku="SKU-A", asin="A1", quantity=5, item_price=Decimal("10.00")),
        ]
    )
    db_session.commit()

    ref = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)
    ov1 = get_sales_overview(db_session, s1.id, days=7, as_of=ref)
    ov2 = get_sales_overview(db_session, s2.id, days=7, as_of=ref)
    assert ov1.total_sales == Decimal("20.00")
    assert ov1.total_orders == 1
    assert ov2.total_sales == Decimal("0.00")
    assert ov2.total_orders == 0

    # Invalid custom range
    with pytest.raises(ValidationAppError):
        get_sales_overview(db_session, s1.id, start_date=date(2026, 12, 5), end_date=date(2026, 12, 1))
    with pytest.raises(ValidationAppError):
        get_sales_overview(db_session, s1.id, start_date=date(2025, 1, 1), end_date=date(2026, 12, 1))
    # Trend zero-filling check
    trend = get_sales_trend(
        db_session,
        s1.id,
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 3),
    )
    assert len(trend.points) == 3
    assert trend.points[0].sales_amount == Decimal("0.00")
    assert trend.points[1].sales_amount == Decimal("20.00")
    assert trend.points[2].sales_amount == Decimal("0.00")
