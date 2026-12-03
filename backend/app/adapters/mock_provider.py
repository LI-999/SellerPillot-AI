"""Deterministic 60-day Mock Amazon data provider covering all MVP edge cases."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import random

from app.adapters.base import (
    BaseAmazonAdapter,
    InventoryDTO,
    OrderDTO,
    OrderItemDTO,
    ProductDTO,
)


@dataclass(frozen=True, slots=True)
class _MockSkuSpec:
    sku: str
    asin: str
    title: str
    category: str
    price: Decimal
    units_30d: int
    units_prev_30d: int
    fulfillable_qty: int | None
    reserved_qty: int
    inbound_qty: int
    inbound_eligible_qty: int
    canceled_orders_30d: int = 0


# 18 SKUs matching SPEC.md section 6:
# 4 HIGH risk, 4 MEDIUM risk, 5 LOW risk, 2 NO_RECENT_SALES, 2 INSUFFICIENT_DATA, 1 Canceled-order boundary.
_MOCK_CATALOG: tuple[_MockSkuSpec, ...] = (
    # 4 HIGH risk (<= 7 days of supply)
    _MockSkuSpec(
        sku="SP-USBC-HUB-01",
        asin="B0MOCK0001",
        title="SellerPilot 7-in-1 USB-C Hub 4K HDMI Aluminum Adapter",
        category="Computer Accessories",
        price=Decimal("29.99"),
        units_30d=300,
        units_prev_30d=270,
        fulfillable_qty=40,
        reserved_qty=6,
        inbound_qty=60,
        inbound_eligible_qty=40,
    ),
    _MockSkuSpec(
        sku="SP-STAND-ALU-02",
        asin="B0MOCK0002",
        title="SellerPilot Ergonomic Aluminum Laptop Stand Adjustable",
        category="Office Products",
        price=Decimal("39.99"),
        units_30d=240,
        units_prev_30d=210,
        fulfillable_qty=36,
        reserved_qty=4,
        inbound_qty=50,
        inbound_eligible_qty=30,
    ),
    _MockSkuSpec(
        sku="SP-DESK-MAT-03",
        asin="B0MOCK0003",
        title="SellerPilot Dual-Sided Vegan Leather Desk Mat XL",
        category="Office Products",
        price=Decimal("24.99"),
        units_30d=360,
        units_prev_30d=330,
        fulfillable_qty=24,
        reserved_qty=5,
        inbound_qty=0,
        inbound_eligible_qty=0,
    ),
    _MockSkuSpec(
        sku="SP-LED-BAR-04",
        asin="B0MOCK0004",
        title="SellerPilot Monitor Light Bar Asymmetric Optics",
        category="Lighting",
        price=Decimal("34.99"),
        units_30d=180,
        units_prev_30d=165,
        fulfillable_qty=39,
        reserved_qty=3,
        inbound_qty=80,
        inbound_eligible_qty=0,  # Arrives outside lead time
    ),
    # 4 MEDIUM risk (7 < days <= 15)
    _MockSkuSpec(
        sku="SP-CABLE-ORG-05",
        asin="B0MOCK0005",
        title="SellerPilot Magnetic Cable Organizer Clips 6-Pack",
        category="Computer Accessories",
        price=Decimal("15.99"),
        units_30d=180,
        units_prev_30d=150,
        fulfillable_qty=60,
        reserved_qty=8,
        inbound_qty=40,
        inbound_eligible_qty=20,
    ),
    _MockSkuSpec(
        sku="SP-WEBCAM-CV-06",
        asin="B0MOCK0006",
        title="SellerPilot 2K QHD Streaming Webcam with Privacy Cover",
        category="Electronics",
        price=Decimal("49.99"),
        units_30d=120,
        units_prev_30d=110,
        fulfillable_qty=48,
        reserved_qty=4,
        inbound_qty=25,
        inbound_eligible_qty=10,
    ),
    _MockSkuSpec(
        sku="SP-MUG-WARM-07",
        asin="B0MOCK0007",
        title="SellerPilot Smart Coffee Mug Warmer Auto Shut-Off",
        category="Home & Kitchen",
        price=Decimal("27.99"),
        units_30d=150,
        units_prev_30d=135,
        fulfillable_qty=45,
        reserved_qty=5,
        inbound_qty=30,
        inbound_eligible_qty=0,
    ),
    _MockSkuSpec(
        sku="SP-PHONE-MT-08",
        asin="B0MOCK0008",
        title="SellerPilot MagSafe Car Vent Phone Mount Pro",
        category="Cell Phone Accessories",
        price=Decimal("19.99"),
        units_30d=210,
        units_prev_30d=195,
        fulfillable_qty=98,
        reserved_qty=6,
        inbound_qty=0,
        inbound_eligible_qty=0,
    ),
    # 5 LOW risk (> 15 days)
    _MockSkuSpec(
        sku="SP-BT-SPK-09",
        asin="B0MOCK0009",
        title="SellerPilot Waterproof Portable Bluetooth Speaker 20W",
        category="Electronics",
        price=Decimal("59.99"),
        units_30d=150,
        units_prev_30d=140,
        fulfillable_qty=180,
        reserved_qty=12,
        inbound_qty=0,
        inbound_eligible_qty=0,
    ),
    _MockSkuSpec(
        sku="SP-YOGA-BLK-10",
        asin="B0MOCK0010",
        title="SellerPilot High-Density Cork Yoga Blocks 2-Pack",
        category="Sports & Outdoors",
        price=Decimal("22.99"),
        units_30d=120,
        units_prev_30d=100,
        fulfillable_qty=120,
        reserved_qty=6,
        inbound_qty=0,
        inbound_eligible_qty=0,
    ),
    _MockSkuSpec(
        sku="SP-TRAVEL-AD-11",
        asin="B0MOCK0011",
        title="SellerPilot Universal Travel Power Adapter GaN 65W",
        category="Travel Accessories",
        price=Decimal("32.99"),
        units_30d=90,
        units_prev_30d=85,
        fulfillable_qty=90,
        reserved_qty=4,
        inbound_qty=0,
        inbound_eligible_qty=0,
    ),
    _MockSkuSpec(
        sku="SP-KITCH-SCL-12",
        asin="B0MOCK0012",
        title="SellerPilot Digital Precision Kitchen Scale 0.1g",
        category="Home & Kitchen",
        price=Decimal("26.99"),
        units_30d=90,
        units_prev_30d=80,
        fulfillable_qty=75,
        reserved_qty=3,
        inbound_qty=0,
        inbound_eligible_qty=0,
    ),
    _MockSkuSpec(
        sku="SP-LAPTOP-SL-13",
        asin="B0MOCK0013",
        title="SellerPilot Shockproof 14-Inch Laptop Sleeve Case",
        category="Computer Accessories",
        price=Decimal("35.99"),
        units_30d=60,
        units_prev_30d=60,
        fulfillable_qty=60,
        reserved_qty=2,
        inbound_qty=0,
        inbound_eligible_qty=0,
    ),
    # 2 NO_RECENT_SALES (0 units in last 30d; some historical sales in prev 30d)
    _MockSkuSpec(
        sku="SP-WINTER-GL-14",
        asin="B0MOCK0014",
        title="SellerPilot Thermal Touchscreen Winter Gloves",
        category="Apparel",
        price=Decimal("18.99"),
        units_30d=0,
        units_prev_30d=24,
        fulfillable_qty=85,
        reserved_qty=0,
        inbound_qty=0,
        inbound_eligible_qty=0,
    ),
    _MockSkuSpec(
        sku="SP-CASE-OLD-15",
        asin="B0MOCK0015",
        title="SellerPilot Classic Slim Silicone Protective Case",
        category="Cell Phone Accessories",
        price=Decimal("14.99"),
        units_30d=0,
        units_prev_30d=15,
        fulfillable_qty=0,
        reserved_qty=0,
        inbound_qty=0,
        inbound_eligible_qty=0,
    ),
    # 2 INSUFFICIENT_DATA (missing inventory records)
    _MockSkuSpec(
        sku="SP-NEW-DOCK-16",
        asin="B0MOCK0016",
        title="SellerPilot Thunderbolt 4 Pro Docking Station",
        category="Computer Accessories",
        price=Decimal("69.99"),
        units_30d=60,
        units_prev_30d=30,
        fulfillable_qty=None,
        reserved_qty=0,
        inbound_qty=0,
        inbound_eligible_qty=0,
    ),
    _MockSkuSpec(
        sku="SP-NEW-MIC-17",
        asin="B0MOCK0017",
        title="SellerPilot USB Condenser Podcast Microphone Kit",
        category="Electronics",
        price=Decimal("44.99"),
        units_30d=0,
        units_prev_30d=0,
        fulfillable_qty=None,
        reserved_qty=0,
        inbound_qty=0,
        inbound_eligible_qty=0,
    ),
    # 1 Canceled-order boundary SKU (90 valid units in 30d + canceled orders excluded from sales)
    _MockSkuSpec(
        sku="SP-SSD-ENC-18",
        asin="B0MOCK0018",
        title="SellerPilot NVMe M.2 USB 3.2 Gen2 SSD Enclosure",
        category="Computer Accessories",
        price=Decimal("31.99"),
        units_30d=90,
        units_prev_30d=75,
        fulfillable_qty=30,
        reserved_qty=2,
        inbound_qty=15,
        inbound_eligible_qty=15,
        canceled_orders_30d=6,
    ),
)


class MockAmazonAdapter(BaseAmazonAdapter):
    """Generates deterministic 60-day catalog, order, and FBA inventory datasets."""

    def __init__(
        self,
        *,
        seed: int = 20261203,
        currency: str = "USD",
        reference_now: datetime | None = None,
    ) -> None:
        self.seed = seed
        self.currency = currency
        now = reference_now or datetime.now(timezone.utc)
        # Normalize to start of current hour for deterministic day bucketing within tests.
        self.reference_now = now.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)

    def fetch_products(self) -> list[ProductDTO]:
        return [
            ProductDTO(
                sku=spec.sku,
                asin=spec.asin,
                title=spec.title,
                category=spec.category,
                price=spec.price,
                status="ACTIVE",
            )
            for spec in _MOCK_CATALOG
        ]

    def fetch_inventory(self) -> list[InventoryDTO]:
        items: list[InventoryDTO] = []
        for spec in _MOCK_CATALOG:
            if spec.fulfillable_qty is None:
                continue
            items.append(
                InventoryDTO(
                    sku=spec.sku,
                    asin=spec.asin,
                    fulfillable_qty=spec.fulfillable_qty,
                    reserved_qty=spec.reserved_qty,
                    inbound_qty=spec.inbound_qty,
                    inbound_eligible_qty=spec.inbound_eligible_qty,
                    snapshot_at=self.reference_now,
                )
            )
        return items

    def fetch_orders(self, since: datetime, until: datetime) -> list[OrderDTO]:
        since_utc = since.astimezone(timezone.utc)
        until_utc = until.astimezone(timezone.utc)
        all_orders = self._generate_60_day_orders()
        return [o for o in all_orders if since_utc <= o.purchase_date <= until_utc]

    def _generate_60_day_orders(self) -> list[OrderDTO]:
        rng = random.Random(self.seed)
        anchor_day = self.reference_now.replace(hour=12, minute=0, second=0, microsecond=0)
        orders: list[OrderDTO] = []
        seq = 1

        # Build exact daily unit allocations per window so 30-day totals match SPEC precisely.
        for sku_idx, spec in enumerate(_MOCK_CATALOG):
            # Recent 30 days: offsets 0..29 from anchor_day (inclusive)
            recent_alloc = _distribute_units(spec.units_30d, 30, rng)
            for day_offset, qty in enumerate(recent_alloc):
                if qty <= 0:
                    continue
                order_dt = anchor_day - timedelta(days=day_offset, hours=(sku_idx % 5))
                if order_dt > self.reference_now:
                    order_dt = self.reference_now - timedelta(minutes=15)
                status = _pick_valid_status(day_offset, seq)
                orders.append(self._make_order(seq, spec, qty, order_dt, status))
                seq += 1

            # Previous 30 days: offsets 30..59
            prev_alloc = _distribute_units(spec.units_prev_30d, 30, rng)
            for day_offset, qty in enumerate(prev_alloc):
                if qty <= 0:
                    continue
                order_dt = anchor_day - timedelta(days=30 + day_offset, hours=(sku_idx % 4))
                orders.append(self._make_order(seq, spec, qty, order_dt, "Shipped"))
                seq += 1

            # Deterministic Canceled orders in last 30 days for boundary verification
            for c_idx in range(spec.canceled_orders_30d):
                order_dt = anchor_day - timedelta(days=(c_idx * 4 + 2), hours=3)
                orders.append(self._make_order(seq, spec, 2, order_dt, "Canceled"))
                seq += 1

        orders.sort(key=lambda o: o.purchase_date)
        return orders

    def _make_order(
        self,
        seq: int,
        spec: _MockSkuSpec,
        qty: int,
        purchase_date: datetime,
        status: str,
    ) -> OrderDTO:
        order_id = f"114-{1000000 + seq:07d}-{self.seed % 10000000:07d}"
        item_id = f"{order_id}-ITEM-1"
        line_total = (spec.price * Decimal(qty)).quantize(Decimal("0.01"))
        return OrderDTO(
            amazon_order_id=order_id,
            purchase_date=purchase_date,
            order_status=status,
            order_total=line_total,
            currency=self.currency,
            items=[
                OrderItemDTO(
                    amazon_order_item_id=item_id,
                    sku=spec.sku,
                    asin=spec.asin,
                    quantity=qty,
                    item_price=spec.price,
                )
            ],
        )


def _distribute_units(total_units: int, days: int, rng: random.Random) -> list[int]:
    """Split ``total_units`` across ``days`` buckets while preserving the exact sum."""
    if total_units <= 0:
        return [0] * days
    base, remainder = divmod(total_units, days)
    buckets = [base] * days
    extra_days = rng.sample(range(days), remainder)
    for idx in extra_days:
        buckets[idx] += 1
    return buckets


def _pick_valid_status(day_offset: int, seq: int) -> str:
    if day_offset == 0:
        return "Unshipped" if seq % 2 == 0 else "PartiallyShipped"
    if day_offset == 1 and seq % 5 == 0:
        return "PartiallyShipped"
    return "Shipped"
