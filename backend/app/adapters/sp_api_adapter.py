"""Amazon SP-API adapter skeleton with LWA OAuth caching and 429 retry backoff."""

from datetime import datetime, timezone
from decimal import Decimal
import logging
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.adapters.base import (
    BaseAmazonAdapter,
    InventoryDTO,
    OrderDTO,
    OrderItemDTO,
    ProductDTO,
)
from app.core.config import settings
from app.core.exceptions import AppError

logger = logging.getLogger(__name__)

_REGION_HOSTS = {
    "NA": "https://sellingpartnerapi-na.amazon.com",
    "EU": "https://sellingpartnerapi-eu.amazon.com",
    "FE": "https://sellingpartnerapi-fe.amazon.com",
}
_SANDBOX_HOSTS = {
    "NA": "https://sandbox.sellingpartnerapi-na.amazon.com",
    "EU": "https://sandbox.sellingpartnerapi-eu.amazon.com",
    "FE": "https://sandbox.sellingpartnerapi-fe.amazon.com",
}
_LWA_TOKEN_URL = "https://api.amazon.com/auth/o2/token"
_RETRYABLE_STATUS_CODES = {429, 502, 503, 504}


class _RetryableSpApiError(Exception):
    """Transient SP-API HTTP error eligible for exponential backoff."""


class ExternalApiError(AppError):
    """Structured error raised when SP-API or LWA requests fail."""

    def __init__(self, message: str = "Amazon SP-API 请求失败", status_code: int = 502) -> None:
        super().__init__(code=5020, message=message, status_code=status_code)


class SpApiAmazonAdapter(BaseAmazonAdapter):
    """SP-API client supporting LWA token refresh, Redis caching, pagination, and 429 retries."""

    def __init__(
        self,
        *,
        seller_id: str,
        marketplace_id: str,
        region: str = "NA",
        refresh_token: str,
        store_id: int | None = None,
        redis_client: Any = None,
        http_client: httpx.Client | None = None,
        sandbox: bool | None = None,
        retry_min_wait: float = 2.0,
        retry_max_wait: float = 16.0,
    ) -> None:
        self.seller_id = seller_id
        self.marketplace_id = marketplace_id
        self.region = region.upper()
        self.refresh_token = refresh_token
        self.store_id = store_id
        self.redis_client = redis_client
        self._owns_client = http_client is None
        self.http_client = http_client or httpx.Client(timeout=httpx.Timeout(30.0, connect=5.0))
        use_sandbox = settings.SP_API_SANDBOX if sandbox is None else sandbox
        host_map = _SANDBOX_HOSTS if use_sandbox else _REGION_HOSTS
        self.base_url = host_map.get(self.region, _REGION_HOSTS["NA"])
        self.retry_min_wait = retry_min_wait
        self.retry_max_wait = retry_max_wait

    def close(self) -> None:
        if self._owns_client:
            self.http_client.close()

    def _token_cache_key(self) -> str:
        return f"spapi:lwa_token:{self.store_id or self.seller_id}"

    def _get_access_token(self) -> str:
        if self.redis_client is not None:
            try:
                cached = self.redis_client.get(self._token_cache_key())
                if cached:
                    return cached.decode("utf-8") if isinstance(cached, bytes) else str(cached)
            except Exception as exc:
                logger.warning("Redis LWA token read failed: %s", exc.__class__.__name__)

        if not self.refresh_token:
            raise ExternalApiError("SP-API Refresh Token 未配置", status_code=400)

        try:
            resp = self.http_client.post(
                _LWA_TOKEN_URL,
                data={
                    "grant_type": "refresh_token",
                    "refresh_token": self.refresh_token,
                    "client_id": settings.SP_API_CLIENT_ID,
                    "client_secret": settings.SP_API_CLIENT_SECRET,
                },
            )
            resp.raise_for_status()
            payload = resp.json()
            access_token = str(payload["access_token"])
            expires_in = int(payload.get("expires_in", 3600))
        except Exception as exc:
            logger.error("LWA token exchange failed: %s", exc.__class__.__name__)
            raise ExternalApiError("Amazon LWA 授权换取 Access Token 失败") from exc

        if self.redis_client is not None:
            try:
                ttl = expires_in - 60
                if ttl > 0:
                    self.redis_client.setex(self._token_cache_key(), ttl, access_token)
            except Exception as exc:
                logger.warning("Redis LWA token write failed: %s", exc.__class__.__name__)

        return access_token

    def _request_with_retry(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        retrying = retry(
            reraise=True,
            stop=stop_after_attempt(4),
            wait=wait_exponential(multiplier=1, min=self.retry_min_wait, max=self.retry_max_wait),
            retry=retry_if_exception_type((_RetryableSpApiError, httpx.TimeoutException, httpx.TransportError)),
        )

        @retrying
        def _do_request() -> dict[str, Any]:
            access_token = self._get_access_token()
            headers = {
                "x-amz-access-token": access_token,
                "Accept": "application/json",
            }
            url = f"{self.base_url}{path}"
            response = self.http_client.request(method, url, params=params, headers=headers)
            if response.status_code in _RETRYABLE_STATUS_CODES:
                logger.warning("SP-API transient status %s on %s", response.status_code, path)
                raise _RetryableSpApiError(f"Transient HTTP {response.status_code}")
            if response.status_code >= 400:
                logger.error("SP-API non-retryable status %s on %s", response.status_code, path)
                raise ExternalApiError(f"Amazon SP-API 返回错误状态码 {response.status_code}")
            return response.json()

        try:
            return _do_request()
        except _RetryableSpApiError as exc:
            raise ExternalApiError("Amazon SP-API 限流或服务繁忙，重试次数耗尽") from exc
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            raise ExternalApiError("Amazon SP-API 网络请求超时") from exc

    def fetch_products(self) -> list[ProductDTO]:
        """Fetch catalog items using SP-API Catalog Items v2022-04-01 pagination."""
        items: list[ProductDTO] = []
        next_token: str | None = None
        while True:
            params: dict[str, Any] = {
                "marketplaceIds": self.marketplace_id,
                "sellerId": self.seller_id,
                "includedData": "summaries",
                "pageSize": 20,
            }
            if next_token:
                params["pageToken"] = next_token
            data = self._request_with_retry("GET", "/catalog/2022-04-01/items", params=params)
            for raw in data.get("items", []):
                summaries = raw.get("summaries") or [{}]
                summary = summaries[0]
                sku = str(raw.get("sku") or raw.get("asin", ""))
                asin = str(raw.get("asin", ""))
                if not asin or not sku:
                    continue
                items.append(
                    ProductDTO(
                        sku=sku,
                        asin=asin,
                        title=str(summary.get("itemName") or asin),
                        category=summary.get("websiteDisplayGroupName"),
                        price=Decimal(
                            str((summary.get("listPrice") or {}).get("amount", "0.00"))
                        ),
                        status="ACTIVE",
                    )
                )
            next_token = data.get("pagination", {}).get("nextToken")
            if not next_token:
                break
        return items

    def fetch_orders(self, since: datetime, until: datetime) -> list[OrderDTO]:
        """Fetch orders and their line items using SP-API Orders v0 with NextToken pagination."""
        orders: list[OrderDTO] = []
        next_token: str | None = None
        while True:
            params: dict[str, Any] = {
                "MarketplaceIds": self.marketplace_id,
                "CreatedAfter": since.astimezone(timezone.utc).isoformat(),
                "CreatedBefore": until.astimezone(timezone.utc).isoformat(),
            }
            if next_token:
                params = {"NextToken": next_token}
            data = self._request_with_retry("GET", "/orders/v0/orders", params=params)
            payload = data.get("payload", {})
            for raw_order in payload.get("Orders", []):
                amazon_order_id = str(raw_order["AmazonOrderId"])
                order_items = self._fetch_order_items(amazon_order_id)
                total_dict = raw_order.get("OrderTotal") or {}
                purchase_dt = datetime.fromisoformat(
                    str(raw_order["PurchaseDate"]).replace("Z", "+00:00")
                ).astimezone(timezone.utc)
                orders.append(
                    OrderDTO(
                        amazon_order_id=amazon_order_id,
                        purchase_date=purchase_dt,
                        order_status=str(raw_order.get("OrderStatus", "Shipped")),
                        order_total=Decimal(str(total_dict.get("Amount", "0.00"))),
                        currency=str(total_dict.get("CurrencyCode", "USD")),
                        items=order_items,
                    )
                )
            next_token = payload.get("NextToken")
            if not next_token:
                break
        return orders

    def _fetch_order_items(self, amazon_order_id: str) -> list[OrderItemDTO]:
        order_items: list[OrderItemDTO] = []
        next_token: str | None = None
        while True:
            params = {"NextToken": next_token} if next_token else None
            data = self._request_with_retry(
                "GET",
                f"/orders/v0/orders/{amazon_order_id}/orderItems",
                params=params,
            )
            payload = data.get("payload", {})
            for raw in payload.get("OrderItems", []):
                qty = int(raw.get("QuantityOrdered", 0))
                raw_price = Decimal(str((raw.get("ItemPrice") or {}).get("Amount", "0.00")))
                # SP-API ItemPrice.Amount represents line-item total; convert to per-unit price.
                unit_price = (
                    (raw_price / Decimal(qty)).quantize(Decimal("0.01"))
                    if qty > 0
                    else Decimal("0.00")
                )
                order_items.append(
                    OrderItemDTO(
                        amazon_order_item_id=str(raw["OrderItemId"]),
                        sku=str(raw.get("SellerSKU") or raw.get("ASIN", "")),
                        asin=str(raw.get("ASIN", "")),
                        quantity=qty,
                        item_price=unit_price,
                    )
                )
            next_token = payload.get("NextToken")
            if not next_token:
                break
        return order_items

    def fetch_inventory(self) -> list[InventoryDTO]:
        """Fetch FBA inventory summaries using SP-API FBA Inventory v1 pagination."""
        inventories: list[InventoryDTO] = []
        next_token: str | None = None
        now = datetime.now(timezone.utc)
        while True:
            params: dict[str, Any] = {
                "details": "true",
                "granularityType": "Marketplace",
                "granularityId": self.marketplace_id,
                "marketplaceIds": self.marketplace_id,
            }
            if next_token:
                params["nextToken"] = next_token
            data = self._request_with_retry("GET", "/fba/inventory/v1/summaries", params=params)
            payload = data.get("payload", {})
            for raw in payload.get("inventorySummaries", []):
                details = raw.get("inventoryDetails") or {}
                inbound = int(details.get("inboundWorkingQuantity", 0)) + int(
                    details.get("inboundShippedQuantity", 0)
                ) + int(details.get("inboundReceivingQuantity", 0))
                reserved = int((details.get("reservedQuantity") or {}).get("totalReservedQuantity", 0))
                # Conservative rule per SPEC: without shipment ETA, eligible inbound defaults to 0.
                inventories.append(
                    InventoryDTO(
                        sku=str(raw.get("sellerSku") or raw.get("asin", "")),
                        asin=str(raw.get("asin", "")),
                        fulfillable_qty=int(details.get("fulfillableQuantity", 0)),
                        reserved_qty=reserved,
                        inbound_qty=inbound,
                        inbound_eligible_qty=0,
                        snapshot_at=now,
                    )
                )
            next_token = data.get("pagination", {}).get("nextToken")
            if not next_token:
                break
        return inventories
