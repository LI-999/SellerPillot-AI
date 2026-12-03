"""Tests for ORM schema, auth/security, Mock/SP-API adapters, and sync idempotency."""

from datetime import datetime, timedelta, timezone
import json
import logging

import httpx
from sqlalchemy import inspect, select

from app.adapters.base import BaseAmazonAdapter
from app.adapters.mock_provider import MockAmazonAdapter
from app.adapters.sp_api_adapter import SpApiAmazonAdapter
from app.api.v1.sync import get_sync_dispatcher
from app.core.config import settings
from app.core.database import Base
from app.core.security import SensitiveDataFilter, decrypt_secret, encrypt_secret
from app.main import app
from app.models import (
    AmazonInventory,
    AmazonOrder,
    AmazonOrderItem,
    AmazonProduct,
    AmazonStore,
    SyncJob,
)
from app.services.store_service import get_or_create_default_store
from app.services.sync_service import create_sync_job, execute_sync_job


def test_all_eight_tables_registered(db_session) -> None:
    inspector = inspect(db_session.get_bind())
    tables = set(inspector.get_table_names())
    expected = {
        "amazon_store",
        "amazon_product",
        "amazon_order",
        "amazon_order_item",
        "amazon_inventory",
        "sync_job",
        "replenishment_plan",
        "agent_conversation",
    }
    assert expected.issubset(tables)
    assert len(Base.metadata.tables) == 8


def test_auth_store_and_fernet_redaction(client, db_session) -> None:
    # Unauthenticated access rejected
    assert client.get("/api/v1/stores/current").status_code == 401

    # Bad password rejected
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"username": settings.DEMO_USERNAME, "password": "wrong-password"},
    )
    assert bad_login.status_code == 401

    # Valid login succeeds
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"username": settings.DEMO_USERNAME, "password": settings.DEMO_PASSWORD},
    )
    assert login_resp.status_code == 200
    token = login_resp.json()["data"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    me_resp = client.get("/api/v1/auth/me", headers=headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["data"]["sync_mode"] == "mock"

    # Update store with refresh token and verify ciphertext is never exposed
    put_resp = client.put(
        "/api/v1/stores/current",
        headers=headers,
        json={
            "store_name": "SellerPilot Updated Store",
            "default_lead_time_days": 18,
            "refresh_token": "Atzr|secret-refresh-token-value",
        },
    )
    assert put_resp.status_code == 200
    store_data = put_resp.json()["data"]
    assert store_data["has_sp_api_token"] is True
    assert "encrypted_refresh_token" not in store_data
    assert "secret-refresh-token-value" not in json.dumps(store_data)

    # Fernet round-trip
    cipher = encrypt_secret("Atzr|roundtrip")
    assert cipher != "Atzr|roundtrip"
    assert decrypt_secret(cipher) == "Atzr|roundtrip"

    # Log filter redaction
    record = logging.LogRecord("test", logging.INFO, __file__, 1, "Authorization: Bearer abc.def.ghi api_key=sk-123456", None, None)
    SensitiveDataFilter().filter(record)
    assert "abc.def.ghi" not in record.msg
    assert "sk-123456" not in record.msg


def test_mock_adapter_determinism_and_edge_cases() -> None:
    ref = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)
    a1 = MockAmazonAdapter(reference_now=ref)
    a2 = MockAmazonAdapter(reference_now=ref)

    p1 = a1.fetch_products()
    p2 = a2.fetch_products()
    assert len(p1) == 18
    assert p1 == p2

    inv = a1.fetch_inventory()
    # 2 SKUs intentionally omit inventory records for INSUFFICIENT_DATA testing
    assert len(inv) == 16

    orders1 = a1.fetch_orders(ref - timedelta(days=60), ref)
    orders2 = a2.fetch_orders(ref - timedelta(days=60), ref)
    assert orders1 == orders2
    assert any(o.order_status == "Canceled" for o in orders1)
    min_dt = min(o.purchase_date for o in orders1)
    assert (ref - min_dt).days >= 55


def test_sp_api_adapter_retry_cache_and_pagination() -> None:
    class FakeRedis:
        def __init__(self) -> None:
            self.store: dict[str, str] = {}

        def get(self, key: str) -> str | None:
            return self.store.get(key)

        def setex(self, key: str, _ttl: int, value: str) -> None:
            self.store[key] = value

    calls = {"lwa": 0, "orders": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if "api.amazon.com/auth/o2/token" in str(request.url):
            calls["lwa"] += 1
            return httpx.Response(200, json={"access_token": "cached-lwa-token", "expires_in": 3600})
        if request.url.path == "/orders/v0/orders":
            calls["orders"] += 1
            if calls["orders"] <= 2:
                return httpx.Response(429, json={"errors": [{"code": "QuotaExceeded"}]})
            if "NextToken" not in request.url.params:
                return httpx.Response(
                    200,
                    json={
                        "payload": {
                            "Orders": [
                                {
                                    "AmazonOrderId": "AMZ-1",
                                    "PurchaseDate": "2026-12-01T10:00:00Z",
                                    "OrderStatus": "Shipped",
                                    "OrderTotal": {"Amount": "40.00", "CurrencyCode": "USD"},
                                }
                            ],
                            "NextToken": "PAGE2",
                        }
                    },
                )
            return httpx.Response(
                200,
                json={
                    "payload": {
                        "Orders": [
                            {
                                "AmazonOrderId": "AMZ-2",
                                "PurchaseDate": "2026-12-02T10:00:00Z",
                                "OrderStatus": "Unshipped",
                                "OrderTotal": {"Amount": "20.00", "CurrencyCode": "USD"},
                            }
                        ]
                    }
                },
            )
        if request.url.path.endswith("/orderItems"):
            oid = request.url.path.split("/")[-2]
            return httpx.Response(
                200,
                json={
                    "payload": {
                        "OrderItems": [
                            {
                                "OrderItemId": f"{oid}-ITEM",
                                "SellerSKU": "SKU-1",
                                "ASIN": "B001",
                                "QuantityOrdered": 2,
                                "ItemPrice": {"Amount": "40.00"},
                            }
                        ]
                    }
                },
            )
        return httpx.Response(404)

    fake_redis = FakeRedis()
    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    adapter = SpApiAmazonAdapter(
        seller_id="S1",
        marketplace_id="ATVPDKIKX0DER",
        region="NA",
        refresh_token="refresh-xyz",
        store_id=1,
        redis_client=fake_redis,
        http_client=http_client,
        retry_min_wait=0.0,
        retry_max_wait=0.0,
    )
    now = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)
    orders = adapter.fetch_orders(now - timedelta(days=7), now)
    assert len(orders) == 2
    assert calls["orders"] == 4  # 2x 429 + page1 + page2
    assert calls["lwa"] == 1  # cached in FakeRedis across retries & pages
    assert orders[0].items[0].item_price == 20  # 40.00 / qty 2 = 20.00 unit price


def test_sync_idempotency_and_failure_tracking(client, db_session) -> None:
    store = get_or_create_default_store(db_session)
    fixed_adapter = MockAmazonAdapter(reference_now=datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc))

    job1 = create_sync_job(db_session, store.id, "FULL")
    res1 = execute_sync_job(db_session, job1.id, adapter=fixed_adapter)
    assert res1.status == "SUCCESS"
    assert res1.products_synced == 18
    assert res1.inventory_synced == 16

    counts_after_first = (
        db_session.query(AmazonProduct).count(),
        db_session.query(AmazonOrder).count(),
        db_session.query(AmazonOrderItem).count(),
        db_session.query(AmazonInventory).count(),
    )

    # Repeat sync must produce zero duplicate rows
    job2 = create_sync_job(db_session, store.id, "FULL")
    res2 = execute_sync_job(db_session, job2.id, adapter=fixed_adapter)
    assert res2.status == "SUCCESS"

    counts_after_second = (
        db_session.query(AmazonProduct).count(),
        db_session.query(AmazonOrder).count(),
        db_session.query(AmazonOrderItem).count(),
        db_session.query(AmazonInventory).count(),
    )
    assert counts_after_first == counts_after_second

    # Failing adapter records FAILED status and error_message
    class BrokenAdapter(BaseAmazonAdapter):
        def fetch_products(self):
            raise RuntimeError("upstream timeout Bearer secret-token-abc")

        def fetch_orders(self, since, until):
            return []

        def fetch_inventory(self):
            return []

    job3 = create_sync_job(db_session, store.id, "FULL")
    res3 = execute_sync_job(db_session, job3.id, adapter=BrokenAdapter())
    assert res3.status == "FAILED"
    assert res3.error_message is not None
    assert "secret-token-abc" not in res3.error_message

    # Trigger & list jobs endpoints
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"username": settings.DEMO_USERNAME, "password": settings.DEMO_PASSWORD},
    )
    headers = {"Authorization": f"Bearer {login_resp.json()['data']['access_token']}"}
    app.dependency_overrides[get_sync_dispatcher] = lambda: (lambda jid: f"celery-task-{jid}")
    try:
        trig = client.post("/api/v1/sync/trigger", headers=headers, json={"job_type": "FULL"})
        assert trig.status_code == 200
        assert trig.json()["data"]["celery_task_id"].startswith("celery-task-")
    finally:
        app.dependency_overrides.pop(get_sync_dispatcher, None)

    jobs_resp = client.get("/api/v1/sync/jobs", headers=headers)
    assert jobs_resp.status_code == 200
    assert jobs_resp.json()["data"]["total"] >= 4
    latest = db_session.scalar(select(SyncJob).order_by(SyncJob.id.desc()).limit(1))
    assert latest is not None
