"""Unit tests for inventory risk classification boundaries and store listing."""

from datetime import datetime, timezone
from decimal import Decimal

from app.adapters.mock_provider import MockAmazonAdapter
from app.models.store import AmazonStore
from app.schemas.inventory import RiskLevel
from app.services.inventory_service import classify_inventory_risk, list_inventory
from app.services.sync_service import create_sync_job, execute_sync_job


def test_classify_inventory_risk_boundaries() -> None:
    # Missing inventory -> INSUFFICIENT_DATA
    level, daily, dos = classify_inventory_risk(None, 300)
    assert level == RiskLevel.INSUFFICIENT_DATA
    assert dos is None
    assert daily == Decimal("10.0000")

    # Zero sales -> NO_RECENT_SALES (even when stock is 0 or high)
    level, daily, dos = classify_inventory_risk(100, 0)
    assert level == RiskLevel.NO_RECENT_SALES
    assert dos is None
    assert daily == Decimal("0.0000")

    # Exactly 7.0 days -> HIGH
    level, _, dos = classify_inventory_risk(70, 300)
    assert level == RiskLevel.HIGH
    assert dos == 7.0

    # 7.1 days -> MEDIUM
    level, _, dos = classify_inventory_risk(71, 300)
    assert level == RiskLevel.MEDIUM
    assert dos == 7.1

    # Exactly 15.0 days -> MEDIUM
    level, _, dos = classify_inventory_risk(150, 300)
    assert level == RiskLevel.MEDIUM
    assert dos == 15.0

    # 15.1 days -> LOW
    level, _, dos = classify_inventory_risk(151, 300)
    assert level == RiskLevel.LOW
    assert dos == 15.1


def test_mock_inventory_distribution(db_session) -> None:
    ref = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)
    store = AmazonStore(
        store_name="Inv Store",
        seller_id="S-INV",
        marketplace_id="ATVPDKIKX0DER",
        region="NA",
    )
    db_session.add(store)
    db_session.commit()
    db_session.refresh(store)

    job = create_sync_job(db_session, store.id, "FULL")
    execute_sync_job(db_session, job.id, adapter=MockAmazonAdapter(reference_now=ref))

    res = list_inventory(db_session, store.id, page=1, page_size=50, as_of=ref)
    assert res.summary.total_skus == 18
    assert res.summary.high_risk_count == 4
    assert res.summary.medium_risk_count == 5  # 4 medium + SP-SSD-ENC-18 (10d)
    assert res.summary.low_risk_count == 5
    assert res.summary.no_recent_sales_count == 2
    assert res.summary.insufficient_data_count == 2

    filtered = list_inventory(db_session, store.id, risk_level=RiskLevel.INSUFFICIENT_DATA, as_of=ref)
    assert filtered.total == 2
    assert {i.sku for i in filtered.items} == {"SP-NEW-DOCK-16", "SP-NEW-MIC-17"}
