"""TASK-004 contract tests for the deterministic 60-day Mock provider."""

from collections import Counter
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.adapters.base import BaseAmazonAdapter
from app.adapters.mock_provider import MockAmazonAdapter


REFERENCE = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)
VALID_STATUSES = {"Shipped", "Unshipped", "PartiallyShipped"}


@pytest.fixture()
def adapter() -> MockAmazonAdapter:
    return MockAmazonAdapter(reference_now=REFERENCE)


def _orders_in_last_30_days(orders) -> list:
    cutoff = REFERENCE.date() - timedelta(days=29)
    return [
        order
        for order in orders
        if cutoff <= order.purchase_date.date() <= REFERENCE.date()
    ]


def test_adapter_contract_and_deterministic_catalog(adapter) -> None:
    assert isinstance(adapter, BaseAmazonAdapter)

    first = adapter.fetch_products()
    second = MockAmazonAdapter(reference_now=REFERENCE).fetch_products()
    assert first == second
    assert len(first) == 18
    assert len({product.sku for product in first}) == 18

    inventory_first = adapter.fetch_inventory()
    inventory_second = MockAmazonAdapter(reference_now=REFERENCE).fetch_inventory()
    assert inventory_first == inventory_second
    assert len(inventory_first) == 16
    assert all(item.inbound_eligible_qty <= item.inbound_qty for item in inventory_first)

    inventory_skus = {item.sku for item in inventory_first}
    assert {product.sku for product in first} - inventory_skus == {
        "SP-NEW-DOCK-16",
        "SP-NEW-MIC-17",
    }


def test_orders_cover_exactly_60_days_and_totals_are_exact(adapter) -> None:
    orders = adapter.fetch_orders(REFERENCE - timedelta(days=60), REFERENCE)
    assert orders
    assert len({order.purchase_date.date() for order in orders}) == 60
    assert min(order.purchase_date for order in orders).date() == (
        REFERENCE - timedelta(days=59)
    ).date()
    assert max(order.purchase_date for order in orders).date() == REFERENCE.date()

    for order in orders:
        assert order.order_status in VALID_STATUSES | {"Canceled"}
        expected_total = sum(
            (item.item_price * Decimal(item.quantity) for item in order.items),
            Decimal("0.00"),
        )
        assert isinstance(order.order_total, Decimal)
        assert order.order_total == expected_total.quantize(Decimal("0.01"))

    assert any(order.order_status == "Canceled" for order in orders)
    assert orders == MockAmazonAdapter(reference_now=REFERENCE).fetch_orders(
        REFERENCE - timedelta(days=60),
        REFERENCE,
    )


def test_risk_distribution_matches_spec(adapter) -> None:
    products = adapter.fetch_products()
    inventory = {item.sku: item for item in adapter.fetch_inventory()}
    orders = adapter.fetch_orders(REFERENCE - timedelta(days=60), REFERENCE)
    recent_orders = _orders_in_last_30_days(orders)

    sales: Counter[str] = Counter()
    canceled: Counter[str] = Counter()
    for order in recent_orders:
        for item in order.items:
            if order.order_status == "Canceled":
                canceled[item.sku] += item.quantity
            elif order.order_status in VALID_STATUSES:
                sales[item.sku] += item.quantity

    risk: dict[str, str] = {}
    for product in products:
        item = inventory.get(product.sku)
        if item is None:
            risk[product.sku] = "INSUFFICIENT_DATA"
            continue
        if sales[product.sku] == 0:
            risk[product.sku] = "NO_RECENT_SALES"
            continue

        daily_sales = Decimal(sales[product.sku]) / Decimal(30)
        days_of_supply = Decimal(item.fulfillable_qty) / daily_sales
        if days_of_supply <= Decimal(7):
            risk[product.sku] = "HIGH"
        elif days_of_supply <= Decimal(15):
            risk[product.sku] = "MEDIUM"
        else:
            risk[product.sku] = "LOW"

    assert {sku for sku, level in risk.items() if level == "HIGH"} == {
        "SP-USBC-HUB-01",
        "SP-STAND-ALU-02",
        "SP-DESK-MAT-03",
        "SP-LED-BAR-04",
    }
    assert {sku for sku, level in risk.items() if level == "MEDIUM"} == {
        "SP-CABLE-ORG-05",
        "SP-WEBCAM-CV-06",
        "SP-MUG-WARM-07",
        "SP-PHONE-MT-08",
        "SP-SSD-ENC-18",
    }
    assert {sku for sku, level in risk.items() if level == "LOW"} == {
        "SP-BT-SPK-09",
        "SP-YOGA-BLK-10",
        "SP-TRAVEL-AD-11",
        "SP-KITCH-SCL-12",
        "SP-LAPTOP-SL-13",
    }
    assert {sku for sku, level in risk.items() if level == "NO_RECENT_SALES"} == {
        "SP-WINTER-GL-14",
        "SP-CASE-OLD-15",
    }
    assert {sku for sku, level in risk.items() if level == "INSUFFICIENT_DATA"} == {
        "SP-NEW-DOCK-16",
        "SP-NEW-MIC-17",
    }

    assert sales["SP-SSD-ENC-18"] == 90
    assert canceled["SP-SSD-ENC-18"] > 0


def test_fetch_orders_respects_inclusive_range(adapter) -> None:
    since = REFERENCE - timedelta(days=10)
    orders = adapter.fetch_orders(since, REFERENCE)
    assert orders
    assert all(since <= order.purchase_date <= REFERENCE for order in orders)

