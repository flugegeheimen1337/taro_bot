import uuid
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.errors import AppError
from app.models import Order, Payment, PaymentEvent, Product, Subscription, User
from app.services.money import kopecks_to_value, value_to_kopecks
from app.services.wallet import grant_paid
from app.tls import max_ssl_context


class PaymentProvider:
    name = "base"

    def create_payment(self, order: Order) -> tuple[str, str]:
        raise NotImplementedError

    def fetch_payment(self, provider_payment_id: str) -> dict:
        raise NotImplementedError


class MockProvider(PaymentProvider):
    name = "mock"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def create_payment(self, order: Order) -> tuple[str, str]:
        payment_id = f"mock_{order.public_id}"
        url = f"{self.settings.public_base_url.rstrip('/')}/pay/mock/{order.public_id}"
        return payment_id, url

    def fetch_payment(self, provider_payment_id: str) -> dict:
        return {"id": provider_payment_id, "status": "pending", "test": True}


class YooKassaProvider(PaymentProvider):
    name = "yookassa"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.base = "https://api.yookassa.ru/v3"

    def _client(self) -> httpx.Client:
        return httpx.Client(
            timeout=20,
            auth=(self.settings.yookassa_shop_id, self.settings.yookassa_secret_key),
            verify=max_ssl_context(self.settings.russian_ca_path),
        )

    def create_payment(self, order: Order) -> tuple[str, str]:
        return_url = f"{self.settings.public_base_url.rstrip('/')}/shop?order={order.public_id}"
        body = {
            "amount": {"value": kopecks_to_value(order.amount_kopecks), "currency": "RUB"},
            "capture": True,
            "confirmation": {"type": "redirect", "return_url": return_url},
            "description": f"Заказ {order.public_id}"[:128],
            "metadata": {"order_id": order.public_id},
        }
        with self._client() as client:
            response = client.post(
                f"{self.base}/payments",
                json=body,
                headers={"Idempotence-Key": order.public_id},
            )
        if response.status_code >= 400:
            raise AppError(502, "Платёжный сервис не принял заказ")
        data = response.json()
        url = (data.get("confirmation") or {}).get("confirmation_url") or ""
        if not data.get("id") or not url:
            raise AppError(502, "Платёжный сервис не вернул ссылку на оплату")
        return str(data["id"]), url

    def fetch_payment(self, provider_payment_id: str) -> dict:
        with self._client() as client:
            response = client.get(f"{self.base}/payments/{provider_payment_id}")
        if response.status_code >= 400:
            raise AppError(502, "Не удалось проверить статус платежа")
        return response.json()


def get_provider(settings: Settings | None = None) -> PaymentProvider:
    settings = settings or get_settings()
    name = settings.payment_provider.strip().lower()
    if settings.is_production and name == "mock":
        raise AppError(503, "Тестовые платежи отключены")
    if name == "yookassa":
        return YooKassaProvider(settings)
    if name == "mock":
        return MockProvider(settings)
    raise AppError(503, "Платёжный провайдер не настроен")


def create_order(db: Session, user: User, product_id: int) -> tuple[Order, Payment]:
    product = db.get(Product, product_id)
    if product is None or not product.is_active:
        raise AppError(404, "Тариф не найден")
    if product.price_kopecks < 0:
        raise AppError(400, "Некорректная цена")
    pending = db.scalar(
        select(Order).where(
            Order.user_id == user.id,
            Order.product_id == product.id,
            Order.status == "pending",
        )
    )
    if pending and pending.payment and pending.payment.confirmation_url:
        return pending, pending.payment
    order = Order(
        public_id=str(uuid.uuid4()),
        user_id=user.id,
        product_id=product.id,
        amount_kopecks=product.price_kopecks,
        currency="RUB",
        status="pending",
        product_snapshot={
            "slug": product.slug,
            "kind": product.kind,
            "title": product.title,
            "price_kopecks": product.price_kopecks,
            "readings_count": product.readings_count,
            "duration_days": product.duration_days,
            "is_unlimited": product.is_unlimited,
        },
    )
    db.add(order)
    db.flush()
    provider = get_provider()
    provider_id, url = provider.create_payment(order)
    payment = Payment(
        order_id=order.id,
        provider=provider.name,
        provider_payment_id=provider_id,
        status="pending",
        amount_kopecks=order.amount_kopecks,
        currency="RUB",
        confirmation_url=url,
        npd_status="pending_manual",
    )
    db.add(payment)
    db.flush()
    return order, payment


def _snapshot(order: Order) -> dict:
    return dict(order.product_snapshot or {})


def fulfill_order(db: Session, order: Order) -> None:
    if order.status == "paid":
        return
    if order.status not in {"pending", "canceled"}:
        return
    user = db.scalar(
        select(User).where(User.id == order.user_id).with_for_update().execution_options(populate_existing=True)
    )
    if user is None:
        return
    snap = _snapshot(order)
    kind = snap.get("kind")
    if kind == "subscription":
        days = int(snap.get("duration_days") or 0)
        if days <= 0:
            raise AppError(400, "У подписки не задан срок")
        now = datetime.now(timezone.utc)
        db.add(
            Subscription(
                user_id=user.id,
                product_id=order.product_id,
                order_id=order.id,
                title=str(snap.get("title") or "Подписка"),
                starts_at=now,
                ends_at=now + timedelta(days=days),
                readings_total=snap.get("readings_count"),
                readings_remaining=snap.get("readings_count"),
                is_unlimited=bool(snap.get("is_unlimited")),
                status="active",
            )
        )
    else:
        count = int(snap.get("readings_count") or 0)
        grant_paid(db, user, count, order.id, f"Покупка «{snap.get('title', '')}»")
    order.status = "paid"
    order.paid_at = datetime.now(timezone.utc)
    if order.payment:
        order.payment.status = "succeeded"
        order.payment.npd_status = "pending_manual"
    from app.services.subscriptions import notify_purchase

    notify_purchase(db, user, str(snap.get("title") or "покупка"))


def mark_canceled(order: Order) -> None:
    if order.status == "pending":
        order.status = "canceled"
        if order.payment:
            order.payment.status = "canceled"


def apply_refund(db: Session, order: Order, amount_kopecks: int) -> None:
    if order.status == "refunded":
        return
    if order.status != "paid":
        return
    if amount_kopecks != order.amount_kopecks:
        order.status = "refund_review"
        if order.payment:
            order.payment.status = "refund_review"
        return
    user = db.scalar(
        select(User).where(User.id == order.user_id).with_for_update().execution_options(populate_existing=True)
    )
    snap = _snapshot(order)
    note = "Возврат подтверждён провайдером"
    if user and snap.get("kind") != "subscription":
        count = int(snap.get("readings_count") or 0)
        take = min(user.paid_balance, count)
        user.paid_balance -= take
        shortfall = count - take
        if shortfall:
            note += f". Не удалось списать {shortfall}: расклады уже использованы, баланс не ушёл ниже нуля."
        from app.models import WalletTransaction

        db.add(
            WalletTransaction(
                user_id=user.id,
                kind="refund",
                paid_delta=-take,
                order_id=order.id,
                note=note,
                idempotency_key=f"refund-order-{order.id}",
            )
        )
    if snap.get("kind") == "subscription":
        sub = db.scalar(select(Subscription).where(Subscription.order_id == order.id))
        if sub and sub.status == "active":
            sub.status = "cancelled"
    order.status = "refunded"
    if order.payment:
        order.payment.status = "refunded"


def _remember_event(db: Session, provider: str, event_key: str, event_type: str, payload: dict) -> bool:
    try:
        with db.begin_nested():
            db.add(
                PaymentEvent(
                    provider=provider,
                    event_key=event_key,
                    event_type=event_type,
                    payload=payload,
                )
            )
            db.flush()
    except IntegrityError:
        return False
    return True


def process_yookassa_notification(db: Session, body: dict) -> str:
    event = str(body.get("event") or "")
    obj = body.get("object") or {}
    object_id = str(obj.get("id") or "")
    if not event or not object_id:
        raise AppError(400, "Пустое уведомление")
    if not _remember_event(db, "yookassa", f"{event}:{object_id}", event, body):
        return "duplicate"
    provider = YooKassaProvider(get_settings())
    if event.startswith("refund."):
        payment_id = str(obj.get("payment_id") or "")
        remote = provider.fetch_payment(payment_id) if payment_id else {}
        payment = db.scalar(
            select(Payment).where(Payment.provider == "yookassa", Payment.provider_payment_id == payment_id)
        )
        if payment is None:
            return "ignored"
        if event == "refund.succeeded" and remote.get("status") == "succeeded":
            try:
                amount = value_to_kopecks(str((obj.get("amount") or {}).get("value", "0")))
            except ValueError:
                amount = -1
            apply_refund(db, payment.order, amount)
        return "ok"
    remote = provider.fetch_payment(object_id)
    payment = db.scalar(
        select(Payment).where(Payment.provider == "yookassa", Payment.provider_payment_id == object_id)
    )
    if payment is None:
        return "ignored"
    order = payment.order
    metadata = remote.get("metadata") or {}
    try:
        remote_amount = value_to_kopecks(str((remote.get("amount") or {}).get("value", "0")))
    except ValueError:
        remote_amount = -1
    currency = str((remote.get("amount") or {}).get("currency") or "")
    if metadata.get("order_id") != order.public_id or remote_amount != order.amount_kopecks or currency != "RUB":
        raise AppError(400, "Платёж не совпал с заказом")
    status = str(remote.get("status") or "")
    if event == "payment.succeeded" and status == "succeeded":
        fulfill_order(db, order)
    elif event == "payment.canceled" and status == "canceled":
        mark_canceled(order)
    return "ok"


def confirm_mock(db: Session, user: User, public_id: str) -> Order:
    settings = get_settings()
    if settings.is_production or settings.payment_provider.lower() != "mock":
        raise AppError(404, "Тестовая оплата отключена")
    order = db.scalar(
        select(Order)
        .where(Order.public_id == public_id, Order.user_id == user.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if order is None or order.payment is None or order.payment.provider != "mock":
        raise AppError(404, "Заказ не найден")
    event_key = f"payment.succeeded:{order.payment.provider_payment_id}"
    if not _remember_event(
        db,
        "mock",
        event_key,
        "payment.succeeded",
        {"order_id": order.public_id},
    ):
        db.refresh(order)
        return order
    fulfill_order(db, order)
    return order


def sync_order(db: Session, user: User, public_id: str) -> Order:
    order = db.scalar(select(Order).where(Order.public_id == public_id, Order.user_id == user.id))
    if order is None or order.payment is None:
        raise AppError(404, "Заказ не найден")
    if order.status == "paid" or order.payment.provider == "mock":
        return order
    remote = get_provider().fetch_payment(order.payment.provider_payment_id)
    try:
        remote_amount = value_to_kopecks(str((remote.get("amount") or {}).get("value", "0")))
    except ValueError:
        return order
    metadata = remote.get("metadata") or {}
    if (
        remote.get("status") == "succeeded"
        and metadata.get("order_id") == order.public_id
        and remote_amount == order.amount_kopecks
        and (remote.get("amount") or {}).get("currency") == "RUB"
    ):
        event_key = f"payment.succeeded:{order.payment.provider_payment_id}"
        if _remember_event(db, order.payment.provider, event_key, "payment.succeeded", {"source": "sync"}):
            fulfill_order(db, order)
    elif remote.get("status") == "canceled" and order.status == "pending":
        mark_canceled(order)
    return order
