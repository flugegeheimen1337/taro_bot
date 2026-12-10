from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import func, select

from app.db import SessionLocal
from app.errors import AppError
from app.models import Card, Deck, Order, Payment, Reading, ReadingCandidate, SpreadType, User
from app.services.payments import process_yookassa_notification
from app.services.readings import reveal_reading
from app.services.wallet import expire_subscriptions


def _spread_and_deck():
    db = SessionLocal()
    spread = db.scalar(select(SpreadType).where(SpreadType.slug == "love"))
    deck = db.scalar(select(Deck).where(Deck.slug == "tarot"))
    ids = (spread.id, deck.id)
    db.close()
    return ids


def test_session_works_without_cookie(client):
    headers = {"X-Requested-With": "XMLHttpRequest"}
    response = client.post("/api/v1/auth/dev", headers=headers)
    assert response.status_code == 200, response.text
    token = response.json()["session_token"]
    client.cookies.clear()
    denied = client.get("/api/v1/me", headers=headers)
    assert denied.status_code == 401
    opened = client.get("/api/v1/me", headers={**headers, "Authorization": f"Bearer {token}"})
    assert opened.status_code == 200, opened.text
    assert opened.json()["id"] == response.json()["id"]


def test_requisites_are_visible_without_login(client):
    response = client.get("/legal/requisites")
    assert response.status_code == 200
    assert "ИНН" in response.text
    assert "Укажите ИНН" in response.text
    assert "text/html" in response.headers["content-type"]


def test_new_user_gets_two_free_readings_once(api, user):
    assert user["free_balance"] == 2
    assert user["available"] == 2
    assert user["subscription"] is None
    again = api.post("/api/v1/auth/dev")
    assert again.json()["id"] == user["id"]
    assert again.json()["free_balance"] == 2


def test_deleted_account_does_not_receive_free_readings_again(api, user):
    removed = api.delete("/api/v1/me")
    assert removed.status_code == 200
    again = api.post("/api/v1/auth/dev")
    assert again.status_code == 200
    assert again.json()["id"] != user["id"]
    assert again.json()["free_balance"] == 0


def test_reading_uses_unique_hidden_cards_and_can_be_resumed(api, user):
    db = SessionLocal()
    spread_ids = list(db.scalars(select(SpreadType.id).order_by(SpreadType.id).limit(2)))
    deck_id = db.scalar(select(Deck.id).where(Deck.slug == "tarot"))
    db.close()
    spread_id = spread_ids[0]
    created = api.post("/api/v1/readings", json={"spread_id": spread_id, "deck_id": deck_id})
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["status"] == "selecting"
    assert body["cards"] is None
    assert "candidates" not in created.text
    db = SessionLocal()
    names = list(
        db.scalars(
            select(Card.name)
            .join(ReadingCandidate, ReadingCandidate.card_id == Card.id)
            .where(ReadingCandidate.reading_id == body["id"])
        )
    )
    ids = list(
        db.scalars(select(ReadingCandidate.card_id).where(ReadingCandidate.reading_id == body["id"]))
    )
    db.close()
    assert len(ids) == 10
    assert len(set(ids)) == 10
    for name in names:
        assert name not in created.text
    active = api.get("/api/v1/readings/active")
    assert active.json()["reading"]["id"] == body["id"]
    same = api.post("/api/v1/readings", json={"spread_id": spread_id, "deck_id": deck_id})
    assert same.json()["id"] == body["id"]
    other = api.post("/api/v1/readings", json={"spread_id": spread_ids[1], "deck_id": deck_id})
    assert other.status_code == 409


def test_complete_reading_charges_once_and_hides_nothing_after(api, user):
    spread_id, deck_id = _spread_and_deck()
    reading = api.post("/api/v1/readings", json={"spread_id": spread_id, "deck_id": deck_id}).json()
    for slot in (1, 4, 8):
        chosen = api.post(f"/api/v1/readings/{reading['id']}/select", json={"slot_index": slot})
        assert chosen.status_code == 200, chosen.text
    assert chosen.json()["selected_slots"] == [1, 4, 8]
    again = api.post(f"/api/v1/readings/{reading['id']}/select", json={"slot_index": 1})
    assert again.json()["selected_slots"] == [1, 4, 8]
    revealed = api.post(f"/api/v1/readings/{reading['id']}/reveal")
    assert revealed.status_code == 200, revealed.text
    result = revealed.json()
    assert result["status"] == "completed"
    assert len(result["cards"]) == 3
    assert "развлечения" in result["disclaimer"]
    assert result["charge_source"] == "free"
    assert all(card["name"] and card["interpretation"] for card in result["cards"])
    me = api.get("/api/v1/me").json()
    assert me["free_balance"] == 1
    repeat = api.post(f"/api/v1/readings/{reading['id']}/reveal")
    assert repeat.status_code == 200
    assert api.get("/api/v1/me").json()["free_balance"] == 1
    history = api.get("/api/v1/readings").json()
    assert history[0]["id"] == reading["id"]


def test_insufficient_balance(api, user):
    spread_id, deck_id = _spread_and_deck()
    db = SessionLocal()
    row = db.get(User, user["id"])
    row.free_balance = 0
    row.paid_balance = 0
    db.commit()
    db.close()
    response = api.post("/api/v1/readings", json={"spread_id": spread_id, "deck_id": deck_id})
    assert response.status_code == 409


def test_purchase_pack_is_idempotent(api, user):
    products = api.get("/api/v1/products").json()
    pack = next(item for item in products if item["slug"] == "pack-5")
    order = api.post("/api/v1/orders", json={"product_id": pack["id"]})
    assert order.status_code == 200, order.text
    public_id = order.json()["public_id"]
    assert order.json()["status"] == "pending"
    assert "/pay/mock/" in order.json()["confirmation_url"]
    paid = api.post("/api/v1/payments/mock/confirm", json={"public_id": public_id})
    assert paid.status_code == 200, paid.text
    assert paid.json()["status"] == "paid"
    assert paid.json()["npd_status"] == "pending_manual"
    again = api.post("/api/v1/payments/mock/confirm", json={"public_id": public_id})
    assert again.status_code == 200
    me = api.get("/api/v1/me").json()
    assert me["paid_balance"] == 5
    assert me["free_balance"] == 2


def test_duplicate_provider_webhook(api, user, monkeypatch):
    products = api.get("/api/v1/products").json()
    single = next(item for item in products if item["slug"] == "single")
    created = api.post("/api/v1/orders", json={"product_id": single["id"]}).json()
    db = SessionLocal()
    order = db.scalar(select(Order).where(Order.public_id == created["public_id"]))
    order.payment.provider = "yookassa"
    order.payment.provider_payment_id = "yk_test_1"
    public_id = order.public_id
    amount = order.amount_kopecks
    db.commit()
    db.close()

    def fake_fetch(self, provider_payment_id):
        return {
            "id": provider_payment_id,
            "status": "succeeded",
            "amount": {"value": f"{amount // 100}.{amount % 100:02d}", "currency": "RUB"},
            "metadata": {"order_id": public_id},
        }

    monkeypatch.setattr("app.services.payments.YooKassaProvider.fetch_payment", fake_fetch)
    body = {"type": "notification", "event": "payment.succeeded", "object": {"id": "yk_test_1"}}
    db = SessionLocal()
    assert process_yookassa_notification(db, body) == "ok"
    db.commit()
    assert process_yookassa_notification(db, body) == "duplicate"
    db.commit()
    row = db.get(User, user["id"])
    assert row.paid_balance == 1
    assert db.scalar(select(func.count()).select_from(Payment).where(Payment.status == "succeeded")) == 1
    db.close()


def test_subscription_activates_and_expires(api, user):
    products = api.get("/api/v1/products").json()
    product = next(item for item in products if item["slug"] == "sub-7")
    order = api.post("/api/v1/orders", json={"product_id": product["id"]}).json()
    paid = api.post("/api/v1/payments/mock/confirm", json={"public_id": order["public_id"]})
    assert paid.status_code == 200, paid.text
    me = api.get("/api/v1/me").json()
    assert me["subscription"]["title"] == "7 дней"
    assert me["subscription"]["readings_remaining"] == 10
    assert me["unlimited"] is False
    db = SessionLocal()
    from datetime import datetime, timedelta, timezone

    from app.models import Subscription

    sub = db.scalar(select(Subscription).where(Subscription.user_id == user["id"]))
    sub.ends_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.commit()
    expire_subscriptions(db, user["id"])
    db.commit()
    db.close()
    later = api.get("/api/v1/me").json()
    assert later["subscription"] is None
    assert later["free_balance"] == 2


def test_parallel_reveals_charge_once():
    db = SessionLocal()
    user = User(max_user_id=505, first_name="Гонка", free_balance=1, paid_balance=0)
    db.add(user)
    db.flush()
    spread = db.scalar(select(SpreadType).where(SpreadType.slug == "general"))
    deck = db.scalar(select(Deck).where(Deck.slug == "tarot"))
    card_ids = list(db.scalars(select(Card.id).where(Card.deck_id == deck.id).order_by(Card.id).limit(20)))
    reading_ids = []
    for offset in (0, 10):
        reading = Reading(
            user_id=user.id,
            spread_type_id=spread.id,
            deck_id=deck.id,
            status="selecting",
            offered_count=10,
            pick_count=3,
            credit_cost=1,
            selected_slots=[0, 1, 2],
        )
        db.add(reading)
        db.flush()
        for slot, card_id in enumerate(card_ids[offset : offset + 10]):
            db.add(ReadingCandidate(reading_id=reading.id, slot_index=slot, card_id=card_id, is_reversed=False))
        reading_ids.append(reading.id)
    db.commit()
    user_id = user.id
    db.close()

    def worker(reading_id: int) -> str:
        session = SessionLocal()
        try:
            person = session.get(User, user_id)
            reveal_reading(session, person, reading_id)
            session.commit()
            return "ok"
        except AppError:
            session.rollback()
            return "denied"
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(worker, reading_ids))
    assert sorted(results) == ["denied", "ok"]
    db = SessionLocal()
    person = db.get(User, user_id)
    assert person.free_balance == 0
    assert person.paid_balance == 0
    completed = db.scalar(select(func.count()).select_from(Reading).where(Reading.user_id == user_id, Reading.status == "completed"))
    assert completed == 1
    db.close()


def test_foreign_reading_is_hidden(api, client, user):
    spread_id, deck_id = _spread_and_deck()
    reading_id = api.post("/api/v1/readings", json={"spread_id": spread_id, "deck_id": deck_id}).json()["id"]
    from app.models import UserSession
    from app.security import hash_token, new_token, session_expiry

    token = new_token()
    db = SessionLocal()
    other = User(max_user_id=910, first_name="Другой", free_balance=2)
    db.add(other)
    db.flush()
    db.add(UserSession(user_id=other.id, token_hash=hash_token(token), expires_at=session_expiry(1)))
    db.commit()
    db.close()
    client.cookies.set("session", token)
    hidden = client.get(f"/api/v1/readings/{reading_id}")
    assert hidden.status_code == 404


def test_admin_changes_email_and_password(api):
    denied = api.post(
        "/api/v1/admin/account",
        json={"current_password": "wrong-password", "email": "owner@example.com", "new_password": "new-owner-pass"},
    )
    assert denied.status_code == 401
    logged = api.post("/api/v1/admin/login", json={"email": "admin@example.com", "password": "test-admin-pass"})
    assert logged.status_code == 200, logged.text
    changed = api.post(
        "/api/v1/admin/account",
        json={"current_password": "test-admin-pass", "email": "owner@example.com", "new_password": "new-owner-pass"},
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["email"] == "owner@example.com"
    assert api.post("/api/v1/admin/login", json={"email": "admin@example.com", "password": "test-admin-pass"}).status_code == 401
    assert api.post("/api/v1/admin/login", json={"email": "owner@example.com", "password": "new-owner-pass"}).status_code == 200
    restored = api.post(
        "/api/v1/admin/account",
        json={"current_password": "new-owner-pass", "email": "admin@example.com", "new_password": "test-admin-pass"},
    )
    assert restored.status_code == 200, restored.text


def test_admin_can_change_price_and_guest_cannot(api, client):
    guest = client.get("/api/v1/admin/dashboard")
    assert guest.status_code == 401
    logged = api.post("/api/v1/admin/login", json={"email": "admin@example.com", "password": "test-admin-pass"})
    assert logged.status_code == 200, logged.text
    dashboard = api.get("/api/v1/admin/dashboard")
    assert dashboard.status_code == 200
    assert "users" in dashboard.json()
    products = api.get("/api/v1/admin/products").json()
    product = next(item for item in products if item["slug"] == "single")
    payload = {
        "slug": product["slug"],
        "kind": product["kind"],
        "title": product["title"],
        "description": product["description"],
        "price_kopecks": 15000,
        "readings_count": product["readings_count"],
        "duration_days": product["duration_days"],
        "is_unlimited": product["is_unlimited"],
        "is_active": product["is_active"],
        "sort_order": product["sort_order"],
    }
    updated = api.patch(f"/api/v1/admin/products/{product['id']}", json=payload)
    assert updated.status_code == 200, updated.text
    api.post("/api/v1/auth/dev")
    order = api.post("/api/v1/orders", json={"product_id": product["id"]})
    assert order.status_code == 200, order.text
    assert order.json()["amount_kopecks"] == 15000
    # Вернём цену, чтобы другие тесты видели исходный пример.
    payload["price_kopecks"] = 9900
    assert api.patch(f"/api/v1/admin/products/{product['id']}", json=payload).status_code == 200
