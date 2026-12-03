"""Pure deterministic FBA replenishment calculation engine (zero DB dependency)."""

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
import math
from typing import Any


@dataclass(frozen=True, slots=True)
class ReplenishmentCalculationResult:
    """Deterministic output and full audit snapshot for one SKU."""

    sku: str
    asin: str
    lead_time_days: int
    safety_stock_days: int
    sales_30d: int
    daily_sales: Decimal
    fulfillable_qty: int | None
    eligible_inbound_qty: int
    target_stock: Decimal
    recommended_qty: int
    skipped_reason: str | None
    calculation_snapshot: dict[str, Any]


def calculate_sku_replenishment(
    *,
    sku: str,
    asin: str,
    sales_30d: int,
    fulfillable_qty: int | None,
    inbound_eligible_qty: int,
    lead_time_days: int,
    safety_stock_days: int,
) -> ReplenishmentCalculationResult:
    """Calculate recommended FBA replenishment quantity per SPEC.md section 4.4."""
    if not (1 <= lead_time_days <= 180):
        raise ValueError("lead_time_days must be between 1 and 180")
    if not (0 <= safety_stock_days <= 90):
        raise ValueError("safety_stock_days must be between 0 and 90")
    if sales_30d < 0:
        raise ValueError("sales_30d cannot be negative")
    if inbound_eligible_qty < 0:
        raise ValueError("inbound_eligible_qty cannot be negative")

    formula_str = (
        "max(0, ceil(daily_sales * (lead_time_days + safety_stock_days) "
        "- fulfillable_qty - eligible_inbound_qty))"
    )
    coverage_days = lead_time_days + safety_stock_days

    if fulfillable_qty is None:
        return ReplenishmentCalculationResult(
            sku=sku,
            asin=asin,
            lead_time_days=lead_time_days,
            safety_stock_days=safety_stock_days,
            sales_30d=sales_30d,
            daily_sales=(Decimal(sales_30d) / Decimal(30)).quantize(
                Decimal("0.0001"), rounding=ROUND_HALF_UP
            ),
            fulfillable_qty=None,
            eligible_inbound_qty=inbound_eligible_qty,
            target_stock=Decimal("0.00"),
            recommended_qty=0,
            skipped_reason="INSUFFICIENT_DATA",
            calculation_snapshot={
                "formula": formula_str,
                "inputs": {
                    "sales_30d": sales_30d,
                    "lead_time_days": lead_time_days,
                    "safety_stock_days": safety_stock_days,
                    "fulfillable_qty": None,
                    "eligible_inbound_qty": inbound_eligible_qty,
                },
                "intermediates": {},
                "recommended_qty": 0,
                "skipped_reason": "INSUFFICIENT_DATA",
                "note": "缺失库存记录，不生成补货建议",
            },
        )

    if sales_30d == 0:
        return ReplenishmentCalculationResult(
            sku=sku,
            asin=asin,
            lead_time_days=lead_time_days,
            safety_stock_days=safety_stock_days,
            sales_30d=0,
            daily_sales=Decimal("0.0000"),
            fulfillable_qty=fulfillable_qty,
            eligible_inbound_qty=inbound_eligible_qty,
            target_stock=Decimal("0.00"),
            recommended_qty=0,
            skipped_reason="NO_RECENT_SALES",
            calculation_snapshot={
                "formula": formula_str,
                "inputs": {
                    "sales_30d": 0,
                    "lead_time_days": lead_time_days,
                    "safety_stock_days": safety_stock_days,
                    "fulfillable_qty": fulfillable_qty,
                    "eligible_inbound_qty": inbound_eligible_qty,
                },
                "intermediates": {
                    "daily_sales": "0.0000",
                    "coverage_days": coverage_days,
                    "target_stock": "0.00",
                    "raw_gap": "0.00",
                },
                "recommended_qty": 0,
                "skipped_reason": "NO_RECENT_SALES",
                "note": "近30天无有效销量，不生成常规自动补货量",
            },
        )

    exact_daily = Decimal(sales_30d) / Decimal(30)
    daily_sales = exact_daily.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    target_stock = (exact_daily * Decimal(coverage_days)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    raw_gap = target_stock - Decimal(fulfillable_qty) - Decimal(inbound_eligible_qty)
    recommended_qty = max(0, math.ceil(raw_gap))

    snapshot = {
        "formula": formula_str,
        "inputs": {
            "sales_30d": sales_30d,
            "lead_time_days": lead_time_days,
            "safety_stock_days": safety_stock_days,
            "fulfillable_qty": fulfillable_qty,
            "eligible_inbound_qty": inbound_eligible_qty,
        },
        "intermediates": {
            "daily_sales": f"{daily_sales:.4f}",
            "coverage_days": coverage_days,
            "target_stock": f"{target_stock:.2f}",
            "raw_gap": f"{raw_gap:.2f}",
        },
        "recommended_qty": recommended_qty,
        "note": "仅抵扣预计在采购周期内到仓的在途库存",
    }

    return ReplenishmentCalculationResult(
        sku=sku,
        asin=asin,
        lead_time_days=lead_time_days,
        safety_stock_days=safety_stock_days,
        sales_30d=sales_30d,
        daily_sales=daily_sales,
        fulfillable_qty=fulfillable_qty,
        eligible_inbound_qty=inbound_eligible_qty,
        target_stock=target_stock,
        recommended_qty=recommended_qty,
        skipped_reason=None,
        calculation_snapshot=snapshot,
    )
