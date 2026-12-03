"""TASK-003 tests for JWT auth, Fernet secrets, redaction, and store APIs."""

import json
import logging

import pytest

from app.core.config import settings
from app.core.exceptions import AuthError, ValidationAppError
from app.core.security import (
    SensitiveDataFilter,
    create_access_token,
    decode_access_token,
    decrypt_secret,
    encrypt_secret,
    redact_sensitive_text,
)


def _login(client) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": settings.DEMO_USERNAME, "password": settings.DEMO_PASSWORD},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['data']['access_token']}"}


def test_login_success_wrong_password_and_me(client) -> None:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": settings.DEMO_USERNAME, "password": settings.DEMO_PASSWORD},
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["token_type"] == "bearer"
    assert data["expires_in"] > 0
    assert data["user"]["username"] == settings.DEMO_USERNAME
    assert data["user"]["store_id"] > 0

    bad = client.post(
        "/api/v1/auth/login",
        json={"username": settings.DEMO_USERNAME, "password": "wrong-password"},
    )
    assert bad.status_code == 401
    assert bad.json()["code"] == 4010
    assert set(bad.json()) == {"code", "message", "detail"}

    headers = {"Authorization": f"Bearer {data['access_token']}"}
    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["data"]["username"] == settings.DEMO_USERNAME
    assert me.json()["data"]["store_id"] == data["user"]["store_id"]
    assert me.json()["data"]["sync_mode"] == "mock"


def test_jwt_expiry_invalid_token_and_missing_store(client) -> None:
    expired, _ = create_access_token(
        username=settings.DEMO_USERNAME,
        store_id=1,
        expires_minutes=-1,
    )
    with pytest.raises(AuthError):
        decode_access_token(expired)
    expired_response = client.get(
        "/api/v1/stores/current",
        headers={"Authorization": f"Bearer {expired}"},
    )
    assert expired_response.status_code == 401

    invalid_response = client.get(
        "/api/v1/stores/current",
        headers={"Authorization": "Bearer not-a-jwt"},
    )
    assert invalid_response.status_code == 401

    missing_store_token, _ = create_access_token(
        username=settings.DEMO_USERNAME,
        store_id=999999,
    )
    missing_store_response = client.get(
        "/api/v1/stores/current",
        headers={"Authorization": f"Bearer {missing_store_token}"},
    )
    assert missing_store_response.status_code == 401


def test_store_current_requires_token_and_never_exposes_ciphertext(client) -> None:
    assert client.get("/api/v1/stores/current").status_code == 401

    headers = _login(client)
    initial = client.get("/api/v1/stores/current", headers=headers)
    assert initial.status_code == 200
    initial_data = initial.json()["data"]
    assert "encrypted_refresh_token" not in initial_data
    assert initial_data["has_sp_api_token"] is False
    assert initial_data["sync_mode"] == "mock"

    updated = client.put(
        "/api/v1/stores/current",
        headers=headers,
        json={
            "store_name": "SellerPilot Updated Store",
            "default_lead_time_days": 18,
            "refresh_token": "Atzr|plain-refresh-token",
            "sync_mode": "sp_api",
        },
    )
    assert updated.status_code == 200
    updated_data = updated.json()["data"]
    assert updated_data["has_sp_api_token"] is True
    assert updated_data["sync_mode"] == "sp_api"
    assert "encrypted_refresh_token" not in updated_data
    assert "Atzr|plain-refresh-token" not in json.dumps(updated_data)

    fetched = client.get("/api/v1/stores/current", headers=headers)
    assert fetched.status_code == 200
    fetched_data = fetched.json()["data"]
    assert fetched_data["has_sp_api_token"] is True
    assert "encrypted_refresh_token" not in fetched_data
    assert "Atzr|plain-refresh-token" not in json.dumps(fetched_data)


def test_store_update_validation_and_sp_api_requires_token(client) -> None:
    headers = _login(client)

    invalid_range = client.put(
        "/api/v1/stores/current",
        headers=headers,
        json={"default_lead_time_days": 0},
    )
    assert invalid_range.status_code == 422
    assert invalid_range.json()["code"] == 4220

    missing_token = client.put(
        "/api/v1/stores/current",
        headers=headers,
        json={"sync_mode": "sp_api"},
    )
    assert missing_token.status_code == 422
    assert missing_token.json()["code"] == 4220


def test_fernet_roundtrip_and_invalid_ciphertext() -> None:
    ciphertext = encrypt_secret("Atzr|roundtrip")
    assert ciphertext != "Atzr|roundtrip"
    assert decrypt_secret(ciphertext) == "Atzr|roundtrip"

    with pytest.raises(ValidationAppError):
        decrypt_secret("not-a-valid-fernet-token")


def test_log_redaction_handles_bearer_and_json_fields() -> None:
    message = (
        'Authorization: Bearer abc.def.ghi api_key=sk-123456 '
        '"refresh_token": "refresh-secret" client_secret: client-secret'
    )
    record = logging.LogRecord("test", logging.INFO, __file__, 1, message, None, None)
    SensitiveDataFilter().filter(record)

    for secret in ("abc.def.ghi", "sk-123456", "refresh-secret", "client-secret"):
        assert secret not in record.msg
    assert "[REDACTED]" in record.msg

    redacted = redact_sensitive_text(
        'access_token=access-secret "password": "password-secret"'
    )
    assert "access-secret" not in redacted
    assert "password-secret" not in redacted
    assert "[REDACTED]" in redacted

