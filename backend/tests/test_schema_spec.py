"""Schema contract tests for SPEC.md section 3 (TASK-002)."""

from decimal import Decimal

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.core.database import Base
from app.models import AmazonInventory, AmazonOrder, AmazonOrderItem, AmazonStore
from app.models.base import utc_now


EXPECTED_TABLES = {
    "amazon_store",
    "amazon_product",
    "amazon_order",
    "amazon_order_item",
    "amazon_inventory",
    "sync_job",
    "replenishment_plan",
    "agent_conversation",
}


def _columns(inspector, table_name: str) -> dict[str, dict]:
    return {column["name"]: column for column in inspector.get_columns(table_name)}


def _default_value(column: dict) -> str | None:
    value = column.get("default")
    if value is None:
        return None
    return str(value).strip("'\"")


def _new_store() -> AmazonStore:
    return AmazonStore(
        store_name="Schema Test Store",
        seller_id="MOCK-SCHEMA-001",
        marketplace_id="ATVPDKIKX0DER",
        region="NA",
    )


def test_eight_core_tables_registered() -> None:
    assert len(Base.metadata.tables) == 8
    assert set(Base.metadata.tables) == EXPECTED_TABLES


def test_unique_constraints_and_indexes_match_spec(db_session) -> None:
    inspector = inspect(db_session.get_bind())

    expected_unique = {
        "amazon_store": {"uq_store_seller_marketplace": ["seller_id", "marketplace_id"]},
        "amazon_product": {"uq_product_store_sku": ["store_id", "sku"]},
        "amazon_order": {"uq_order_store_amazon_id": ["store_id", "amazon_order_id"]},
        "amazon_order_item": {"uq_order_item_store_id": ["store_id", "amazon_order_item_id"]},
        "amazon_inventory": {"uq_inventory_store_sku": ["store_id", "sku"]},
        "agent_conversation": {"uq_agent_conv_uuid": ["conversation_uuid"]},
    }
    for table_name, expected in expected_unique.items():
        actual = {
            constraint["name"]: constraint["column_names"]
            for constraint in inspector.get_unique_constraints(table_name)
            if constraint["name"] is not None
        }
        for name, columns in expected.items():
            assert actual.get(name) == columns

    expected_indexes = {
        "amazon_product": {"idx_product_store_asin": ["store_id", "asin"]},
        "amazon_order": {
            "idx_order_store_date_status": ["store_id", "purchase_date", "order_status"]
        },
        "amazon_order_item": {
            "idx_order_item_store_sku": ["store_id", "sku"],
            "idx_order_item_order_id": ["order_id"],
        },
        "sync_job": {"idx_sync_job_store_created": ["store_id", "created_at"]},
        "replenishment_plan": {
            "idx_replenishment_store_status_sku": ["store_id", "status", "sku"]
        },
        "agent_conversation": {"idx_agent_conv_store_active": ["store_id", "last_active_at"]},
    }
    for table_name, expected in expected_indexes.items():
        actual = {
            index["name"]: index["column_names"]
            for index in inspector.get_indexes(table_name)
            if index["name"] is not None
        }
        for name, columns in expected.items():
            assert actual.get(name) == columns


def test_column_types_defaults_and_nullability_match_spec(db_session) -> None:
    inspector = inspect(db_session.get_bind())

    store = _columns(inspector, "amazon_store")
    assert store["store_name"]["type"].length == 128
    assert store["seller_id"]["type"].length == 64
    assert store["marketplace_id"]["type"].length == 32
    assert store["encrypted_refresh_token"]["nullable"] is True
    assert _default_value(store["currency"]) == "USD"
    assert _default_value(store["sync_mode"]) == "mock"
    assert _default_value(store["default_lead_time_days"]) == "15"
    assert _default_value(store["default_safety_stock_days"]) == "7"

    product = _columns(inspector, "amazon_product")
    assert product["category"]["nullable"] is True
    assert product["price"]["type"].precision == 12
    assert product["price"]["type"].scale == 2
    assert _default_value(product["price"]) == "0.00"
    assert _default_value(product["status"]) == "ACTIVE"

    order = _columns(inspector, "amazon_order")
    assert order["purchase_date"]["nullable"] is False
    assert order["order_total"]["type"].precision == 12
    assert order["order_total"]["type"].scale == 2
    assert _default_value(order["order_total"]) == "0.00"
    assert _default_value(order["currency"]) == "USD"

    order_item = _columns(inspector, "amazon_order_item")
    assert order_item["quantity"]["nullable"] is False
    assert order_item["item_price"]["type"].precision == 12
    assert order_item["item_price"]["type"].scale == 2

    inventory = _columns(inspector, "amazon_inventory")
    assert inventory["snapshot_at"]["nullable"] is False
    for column_name in (
        "fulfillable_qty",
        "reserved_qty",
        "inbound_qty",
        "inbound_eligible_qty",
    ):
        assert _default_value(inventory[column_name]) == "0"

    sync_job = _columns(inspector, "sync_job")
    assert sync_job["celery_task_id"]["nullable"] is True
    assert sync_job["error_message"]["nullable"] is True
    assert sync_job["started_at"]["nullable"] is True
    assert sync_job["finished_at"]["nullable"] is True
    assert _default_value(sync_job["job_type"]) == "FULL"
    assert _default_value(sync_job["status"]) == "PENDING"
    for column_name in ("products_synced", "orders_synced", "inventory_synced"):
        assert _default_value(sync_job[column_name]) == "0"

    replenishment = _columns(inspector, "replenishment_plan")
    assert replenishment["daily_sales"]["type"].precision == 10
    assert replenishment["daily_sales"]["type"].scale == 4
    assert replenishment["target_stock"]["type"].precision == 12
    assert replenishment["target_stock"]["type"].scale == 2
    assert replenishment["calculation_snapshot"]["nullable"] is False
    assert _default_value(replenishment["status"]) == "PENDING"

    conversation = _columns(inspector, "agent_conversation")
    assert conversation["messages_json"]["nullable"] is False
    assert conversation["last_active_at"]["nullable"] is False


def test_check_constraints_match_spec(db_session) -> None:
    inspector = inspect(db_session.get_bind())

    expected_checks = {
        "amazon_store": {
            "ck_store_lead_time_range",
            "ck_store_safety_stock_range",
        },
        "amazon_order_item": {"ck_order_item_quantity_non_negative"},
        "amazon_inventory": {"ck_inventory_eligible_le_inbound"},
    }
    for table_name, expected_names in expected_checks.items():
        actual_names = {
            constraint["name"]
            for constraint in inspector.get_check_constraints(table_name)
            if constraint["name"] is not None
        }
        assert expected_names.issubset(actual_names)


def test_database_level_defaults_apply_without_orm(db_session) -> None:
    db_session.execute(
        text(
            "INSERT INTO amazon_store "
            "(store_name, seller_id, marketplace_id, region, created_at, updated_at) "
            "VALUES (:store_name, :seller_id, :marketplace_id, :region, :now, :now)"
        ),
        {
            "store_name": "Raw Insert Store",
            "seller_id": "MOCK-RAW-001",
            "marketplace_id": "ATVPDKIKX0DER",
            "region": "NA",
            "now": utc_now(),
        },
    )
    db_session.commit()

    row = db_session.execute(
        text(
            "SELECT currency, sync_mode, default_lead_time_days, "
            "default_safety_stock_days FROM amazon_store WHERE seller_id = :seller_id"
        ),
        {"seller_id": "MOCK-RAW-001"},
    ).one()
    assert row == ("USD", "mock", 15, 7)


def test_quantity_and_eligible_inbound_constraints_enforced(db_session) -> None:
    store = _new_store()
    db_session.add(store)
    db_session.commit()
    db_session.refresh(store)

    order = AmazonOrder(
        store_id=store.id,
        amazon_order_id="ORDER-CHECK-001",
        purchase_date=utc_now(),
        order_status="Shipped",
        order_total=Decimal("10.00"),
        currency="USD",
    )
    db_session.add(order)
    db_session.commit()
    db_session.refresh(order)

    db_session.add(
        AmazonOrderItem(
            store_id=store.id,
            order_id=order.id,
            amazon_order_item_id="ITEM-CHECK-001",
            sku="SKU-CHECK-001",
            asin="B0CHECK001",
            quantity=-1,
            item_price=Decimal("10.00"),
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    db_session.add(
        AmazonInventory(
            store_id=store.id,
            sku="SKU-CHECK-002",
            asin="B0CHECK002",
            inbound_qty=5,
            inbound_eligible_qty=6,
            snapshot_at=utc_now(),
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

