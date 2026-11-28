import os

os.environ["APP_ENV"] = "development"
os.environ["DEV_MODE"] = "true"
os.environ["DATABASE_URL"] = "postgresql+psycopg://taro:taro@127.0.0.1:5432/taro_test"
os.environ["PAYMENT_PROVIDER"] = "mock"
os.environ["SEED_ON_START"] = "false"
os.environ["GENERATE_CARD_IMAGES"] = "false"
os.environ["RUN_MIGRATIONS"] = "false"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["SESSION_SECRET"] = "test-secret-key-with-32-characters-min"
os.environ["ADMIN_EMAIL"] = "admin@example.com"
os.environ["ADMIN_PASSWORD"] = "test-admin-pass"
os.environ["MAX_BOT_TOKEN"] = "test-token"
os.environ["MAX_WEBHOOK_SECRET"] = "hooksecret"
os.environ["PUBLIC_BASE_URL"] = "http://127.0.0.1:5173"
os.environ["MAX_API_DISABLED"] = "true"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, text

from app.db import SessionLocal, engine
from app.models import (
    Base,
    FreeGrantClaim,
    Order,
    Payment,
    PaymentEvent,
    Reading,
    ReadingCandidate,
    ReadingCard,
    Subscription,
    User,
    UserSession,
    WalletTransaction,
)
from app.services.seed import seed_database


@pytest.fixture(scope="session")
def client():
    Base.metadata.drop_all(engine)
    with engine.begin() as connection:
        connection.execute(text("DROP TABLE IF EXISTS alembic_version"))
    Base.metadata.create_all(engine)
    db = SessionLocal()
    seed_database(db)
    db.commit()
    db.close()
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def reset_people(client):
    db = SessionLocal()
    for model in (
        PaymentEvent,
        Payment,
        WalletTransaction,
        Subscription,
        Order,
        ReadingCard,
        ReadingCandidate,
        Reading,
        UserSession,
        FreeGrantClaim,
        User,
    ):
        db.execute(delete(model))
    db.commit()
    db.close()
    client.cookies.clear()
    yield


@pytest.fixture
def api(client):
    class API:
        def request(self, method, url, **kwargs):
            headers = {"X-Requested-With": "XMLHttpRequest"}
            headers.update(kwargs.pop("headers", {}) or {})
            return client.request(method, url, headers=headers, **kwargs)

        def get(self, url, **kwargs):
            return self.request("GET", url, **kwargs)

        def post(self, url, **kwargs):
            return self.request("POST", url, **kwargs)

        def patch(self, url, **kwargs):
            return self.request("PATCH", url, **kwargs)

        def put(self, url, **kwargs):
            return self.request("PUT", url, **kwargs)

        def delete(self, url, **kwargs):
            return self.request("DELETE", url, **kwargs)

    return API()


@pytest.fixture
def user(api):
    response = api.post("/api/v1/auth/dev")
    assert response.status_code == 200, response.text
    return response.json()
