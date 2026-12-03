"""TASK-005 tests for SP-API LWA caching, retries, and pagination."""

from decimal import Decimal

import httpx
import pytest

from app.adapters.sp_api_adapter import ExternalApiError, SpApiAmazonAdapter

_LWA_URL = "https://api.amazon.com/auth/o2/token"


class FakeRedis:
    """Minimal Redis client covering the adapter's cache operations."""

    def __init__(self) -> None:
        self.store: dict[str, str] = {}
        self.ttls: dict[str, int] = {}

    def get(self, key: str) -> str | None:
        return self.store.get(key)

    def setex(self, key: str, ttl: int, value: str) -> None:
        self.store[key] = value
        self.ttls[key] = ttl


def _make_adapter(
    handler: httpx.MockTransport,
    redis_client: FakeRedis,
    *,
    refresh_token: str = "refresh-secret",
    store_id: int = 7,
) -> tuple[SpApiAmazonAdapter, httpx.Client]:
    http_client = httpx.Client(transport=handler)
    adapter = SpApiAmazonAdapter(
        seller_id="SELLER-1",
        marketplace_id="ATVPDKIKX0DER",
        region="NA",
        refresh_token=refresh_token,
        store_id=store_id,
        redis_client=redis_client,
        http_client=http_client,
        sandbox=True,
        retry_min_wait=0.0,
        retry_max_wait=0.0,
    )
    return adapter, http_client


def _lwa_handler(calls: dict[str, int]) -> httpx.Response:
    calls["lwa"] += 1
    return httpx.Response(
        200,
        json={"access_token": f"token-{calls['lwa']}", "expires_in": 3600},
    )


def test_access_token_cache_ttl_and_refresh_after_expiry() -> None:
    calls = {"lwa": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == _LWA_URL:
            return _lwa_handler(calls)
        if request.url.path == "/catalog/2022-04-01/items":
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "asin": "B001",
                            "sku": "SKU-1",
                            "summaries": [
                                {
                                    "itemName": "Cached Product",
                                    "listPrice": {"amount": "19.99"},
                                }
                            ],
                        }
                    ]
                },
            )
        raise AssertionError(f"unexpected request: {request.url}")

    redis = FakeRedis()
    adapter, http_client = _make_adapter(httpx.MockTransport(handler), redis)
    cache_key = "spapi:lwa_token:7"
    try:
        first = adapter.fetch_products()
        assert len(first) == 1
        assert first[0].price == Decimal("19.99")
        assert calls["lwa"] == 1
        assert redis.store[cache_key] == "token-1"
        assert redis.ttls[cache_key] == 3540

        adapter.fetch_products()
        assert calls["lwa"] == 1

        redis.store.pop(cache_key)
        adapter.fetch_products()
        assert calls["lwa"] == 2
        assert redis.store[cache_key] == "token-2"
    finally:
        http_client.close()


@pytest.mark.parametrize("status_code", [429, 502, 503, 504])
def test_retries_transient_statuses_then_succeeds(status_code: int) -> None:
    calls = {"lwa": 0, "catalog": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == _LWA_URL:
            return _lwa_handler(calls)
        if request.url.path == "/catalog/2022-04-01/items":
            calls["catalog"] += 1
            if calls["catalog"] == 1:
                return httpx.Response(status_code)
            return httpx.Response(200, json={"items": []})
        raise AssertionError(f"unexpected request: {request.url}")

    adapter, http_client = _make_adapter(
        httpx.MockTransport(handler),
        FakeRedis(),
    )
    try:
        assert adapter.fetch_products() == []
        assert calls["catalog"] == 2
    finally:
        http_client.close()


def test_retry_stops_after_four_attempts_without_leaking_secret() -> None:
    calls = {"lwa": 0, "catalog": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == _LWA_URL:
            return _lwa_handler(calls)
        calls["catalog"] += 1
        return httpx.Response(503)

    adapter, http_client = _make_adapter(
        httpx.MockTransport(handler),
        FakeRedis(),
    )
    try:
        with pytest.raises(ExternalApiError) as exc_info:
            adapter.fetch_products()
        assert calls["catalog"] == 4
        assert exc_info.value.code == 5020
        assert "refresh-secret" not in exc_info.value.message
    finally:
        http_client.close()


def test_non_retryable_status_raises_structured_error() -> None:
    calls = {"lwa": 0, "catalog": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == _LWA_URL:
            return _lwa_handler(calls)
        calls["catalog"] += 1
        return httpx.Response(403)

    adapter, http_client = _make_adapter(
        httpx.MockTransport(handler),
        FakeRedis(),
    )
    try:
        with pytest.raises(ExternalApiError) as exc_info:
            adapter.fetch_products()
        assert calls["catalog"] == 1
        assert exc_info.value.code == 5020
        assert "403" in exc_info.value.message
        assert "refresh-secret" not in exc_info.value.message
    finally:
        http_client.close()


def test_network_timeout_retries_then_succeeds() -> None:
    calls = {"lwa": 0, "catalog": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == _LWA_URL:
            return _lwa_handler(calls)
        calls["catalog"] += 1
        if calls["catalog"] <= 2:
            raise httpx.ReadTimeout("timed out", request=request)
        return httpx.Response(200, json={"items": []})

    adapter, http_client = _make_adapter(
        httpx.MockTransport(handler),
        FakeRedis(),
    )
    try:
        assert adapter.fetch_products() == []
        assert calls["catalog"] == 3
    finally:
        http_client.close()


def test_product_and_inventory_pagination_are_merged() -> None:
    calls = {"lwa": 0, "catalog": 0, "inventory": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == _LWA_URL:
            return _lwa_handler(calls)
        if request.url.path == "/catalog/2022-04-01/items":
            calls["catalog"] += 1
            if request.url.params.get("pageToken") == "PRODUCT-2":
                return httpx.Response(
                    200,
                    json={
                        "items": [
                            {
                                "asin": "B002",
                                "sku": "SKU-2",
                                "summaries": [{"itemName": "Second Product"}],
                            }
                        ]
                    },
                )
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "asin": "B001",
                            "sku": "SKU-1",
                            "summaries": [
                                {
                                    "itemName": "First Product",
                                    "listPrice": {"amount": "10.00"},
                                }
                            ],
                        }
                    ],
                    "pagination": {"nextToken": "PRODUCT-2"},
                },
            )
        if request.url.path == "/fba/inventory/v1/summaries":
            calls["inventory"] += 1
            if request.url.params.get("nextToken") == "INVENTORY-2":
                return httpx.Response(
                    200,
                    json={
                        "payload": {
                            "inventorySummaries": [
                                {
                                    "sellerSku": "SKU-2",
                                    "asin": "B002",
                                    "inventoryDetails": {"fulfillableQuantity": 4},
                                }
                            ]
                        }
                    },
                )
            return httpx.Response(
                200,
                json={
                    "payload": {
                        "inventorySummaries": [
                            {
                                "sellerSku": "SKU-1",
                                "asin": "B001",
                                "inventoryDetails": {
                                    "fulfillableQuantity": 7,
                                    "reservedQuantity": {"totalReservedQuantity": 2},
                                    "inboundWorkingQuantity": 3,
                                    "inboundShippedQuantity": 1,
                                    "inboundReceivingQuantity": 1,
                                },
                            }
                        ]
                    },
                    "pagination": {"nextToken": "INVENTORY-2"},
                },
            )
        raise AssertionError(f"unexpected request: {request.url}")

    adapter, http_client = _make_adapter(
        httpx.MockTransport(handler),
        FakeRedis(),
    )
    try:
        products = adapter.fetch_products()
        inventories = adapter.fetch_inventory()
        assert [product.sku for product in products] == ["SKU-1", "SKU-2"]
        assert products[1].price == Decimal("0.00")
        assert [inventory.sku for inventory in inventories] == ["SKU-1", "SKU-2"]
        assert inventories[0].fulfillable_qty == 7
        assert inventories[0].reserved_qty == 2
        assert inventories[0].inbound_qty == 5
        assert inventories[0].inbound_eligible_qty == 0
        assert calls["catalog"] == 2
        assert calls["inventory"] == 2
    finally:
        http_client.close()


def test_adapter_instantiates_without_real_credentials() -> None:
    adapter = SpApiAmazonAdapter(
        seller_id="",
        marketplace_id="",
        refresh_token="",
        store_id=1,
        sandbox=True,
    )
    try:
        assert adapter.retry_min_wait == 2.0
        assert adapter.retry_max_wait == 16.0
        assert adapter.base_url.startswith("https://sandbox.sellingpartnerapi-na.amazon.com")
    finally:
        adapter.close()
