import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

import pytest

from app.config import Settings, assert_runtime_safe
from app.services.money import kopecks_to_value, value_to_kopecks


def _init_data(user_id: int = 4242, auth_date: int | None = None, token: str = "test-token") -> str:
    user = json.dumps(
        {"id": user_id, "first_name": "Анна", "last_name": "Тест", "username": "anna", "language_code": "ru"},
        ensure_ascii=False,
        separators=(",", ":"),
    )
    pairs = {
        "auth_date": str(auth_date or int(time.time())),
        "query_id": "qid-1",
        "user": user,
    }
    launch = "\n".join(f"{key}={value}" for key, value in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    digest = hmac.new(secret, launch.encode(), hashlib.sha256).hexdigest()
    return urlencode({**pairs, "hash": digest})


def test_money_uses_kopecks_not_float():
    assert kopecks_to_value(9900) == "99.00"
    assert kopecks_to_value(1050) == "10.50"
    assert value_to_kopecks("10.5") == 1050
    assert value_to_kopecks("0.07") == 7


def test_valid_init_data_registers_once(api):
    first = api.post("/api/v1/auth/max", json={"init_data": _init_data()})
    assert first.status_code == 200, first.text
    assert first.json()["first_name"] == "Анна"
    assert first.json()["free_balance"] == 2
    second = api.post("/api/v1/auth/max", json={"init_data": _init_data()})
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]
    assert second.json()["free_balance"] == 2


def test_tampered_init_data_rejected(api):
    payload = _init_data(user_id=7)
    payload = payload.replace("id%22%3A7", "id%22%3A8").replace('"id":7', '"id":8')
    response = api.post("/api/v1/auth/max", json={"init_data": payload})
    assert response.status_code == 401


def test_expired_init_data_rejected(api):
    response = api.post("/api/v1/auth/max", json={"init_data": _init_data(auth_date=int(time.time()) - 7200)})
    assert response.status_code == 401


def test_duplicate_init_key_rejected(api):
    response = api.post("/api/v1/auth/max", json={"init_data": "a=1&a=2&hash=abc"})
    assert response.status_code == 401


def test_webhook_secret_required(client):
    response = client.post("/api/v1/max/webhook", json={"update_type": "bot_started"})
    assert response.status_code == 401
    ok = client.post(
        "/api/v1/max/webhook",
        json={"update_type": "bot_started", "chat_id": 10, "user": {"user_id": 77, "first_name": "Макс"}},
        headers={"X-Max-Bot-Api-Secret": "hooksecret"},
    )
    assert ok.status_code == 200, ok.text


def test_csrf_header_required(client, api):
    api.post("/api/v1/auth/dev")
    response = client.post("/api/v1/readings", json={"spread_id": 1, "deck_id": 1})
    assert response.status_code == 403


def test_production_refuses_unsafe_flags():
    unsafe = Settings(
        app_env="production",
        dev_mode=True,
        payment_provider="yookassa",
        admin_password="VeryStrongPassword123",
        session_secret="s" * 40,
        yookassa_shop_id="shop",
        yookassa_secret_key="key",
        max_bot_token="",
        max_webhook_secret="",
    )
    with pytest.raises(RuntimeError, match="DEV_MODE"):
        assert_runtime_safe(unsafe)
    mocked = unsafe.model_copy(update={"dev_mode": False, "payment_provider": "mock"})
    with pytest.raises(RuntimeError, match="mock"):
        assert_runtime_safe(mocked)
