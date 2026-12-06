from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import AppError, InsufficientBalance
from app.models import Subscription, User, WalletTransaction


def expire_subscriptions(db: Session, user_id: int | None = None) -> list[Subscription]:
    now = datetime.now(timezone.utc)
    query = select(Subscription).where(Subscription.status == "active", Subscription.ends_at <= now)
    if user_id is not None:
        query = query.where(Subscription.user_id == user_id)
    expired = list(db.scalars(query))
    for item in expired:
        item.status = "expired"
    return expired


def active_subscription(db: Session, user: User) -> Subscription | None:
    expire_subscriptions(db, user.id)
    now = datetime.now(timezone.utc)
    rows = list(
        db.scalars(
            select(Subscription)
            .where(
                Subscription.user_id == user.id,
                Subscription.status == "active",
                Subscription.ends_at > now,
            )
            .order_by(Subscription.ends_at.desc())
        ).all()
    )
    usable = [row for row in rows if row.is_unlimited or (row.readings_remaining or 0) > 0]
    if not usable:
        return rows[0] if rows else None
    unlimited = [row for row in usable if row.is_unlimited]
    return (unlimited or usable)[0]


def balance_payload(db: Session, user: User) -> dict:
    sub = active_subscription(db, user)
    unlimited = bool(sub and sub.is_unlimited)
    sub_left = None if not sub or sub.is_unlimited else int(sub.readings_remaining or 0)
    available = None if unlimited else user.free_balance + user.paid_balance + int(sub_left or 0)
    return {
        "free_balance": user.free_balance,
        "paid_balance": user.paid_balance,
        "unlimited": unlimited,
        "available": available,
        "subscription": None
        if not sub
        else {
            "id": sub.id,
            "title": sub.title,
            "ends_at": sub.ends_at.isoformat(),
            "is_unlimited": sub.is_unlimited,
            "readings_remaining": sub.readings_remaining,
            "status": sub.status,
        },
    }


def can_afford(db: Session, user: User, cost: int) -> bool:
    if cost <= 0:
        return True
    payload = balance_payload(db, user)
    if payload["unlimited"]:
        return True
    return (payload["available"] or 0) >= cost


def charge(db: Session, user: User, cost: int, reading_id: int) -> str:
    """Списание: бесплатные, затем подписка, затем купленные. Баланс не уходит ниже нуля."""
    if cost < 0:
        raise AppError(400, "Некорректная стоимость расклада")
    locked = db.scalar(
        select(User)
        .where(User.id == user.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if locked is None:
        raise AppError(404, "Пользователь не найден")
    if cost == 0:
        return "free"
    remaining = cost
    free_used = min(locked.free_balance, remaining)
    locked.free_balance -= free_used
    remaining -= free_used
    sub = active_subscription(db, locked)
    if sub is not None:
        sub = db.scalar(
            select(Subscription)
            .where(Subscription.id == sub.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    sub_used = 0
    if remaining and sub is not None and sub.status == "active":
        if sub.is_unlimited:
            sub_used = remaining
            remaining = 0
        else:
            sub_used = min(int(sub.readings_remaining or 0), remaining)
            sub.readings_remaining = int(sub.readings_remaining or 0) - sub_used
            remaining -= sub_used
    paid_used = 0
    if remaining:
        if locked.paid_balance < remaining:
            raise InsufficientBalance()
        paid_used = remaining
        locked.paid_balance -= paid_used
        remaining = 0
    sources = []
    if free_used:
        sources.append("free")
    if sub_used:
        sources.append("subscription")
    if paid_used:
        sources.append("paid")
    source = sources[0] if len(sources) == 1 else "mixed"
    db.add(
        WalletTransaction(
            user_id=locked.id,
            kind="spend",
            free_delta=-free_used,
            paid_delta=-paid_used,
            subscription_id=sub.id if sub_used and sub else None,
            reading_id=reading_id,
            note=f"Списание за расклад #{reading_id}",
            idempotency_key=f"spend-reading-{reading_id}",
        )
    )
    db.flush()
    user.free_balance = locked.free_balance
    user.paid_balance = locked.paid_balance
    return source


def grant_paid(db: Session, user: User, count: int, order_id: int, note: str) -> None:
    if count <= 0:
        return
    key = f"order-grant-{order_id}"
    exists = db.scalar(select(WalletTransaction).where(WalletTransaction.idempotency_key == key))
    if exists:
        return
    locked = db.scalar(
        select(User).where(User.id == user.id).with_for_update().execution_options(populate_existing=True)
    )
    assert locked is not None
    locked.paid_balance += count
    db.add(
        WalletTransaction(
            user_id=locked.id,
            kind="purchase",
            paid_delta=count,
            order_id=order_id,
            note=note,
            idempotency_key=key,
        )
    )
    user.paid_balance = locked.paid_balance


def admin_grant(db: Session, user: User, count: int, note: str, admin_id: int) -> None:
    if count == 0:
        raise AppError(400, "Укажите число раскладов")
    locked = db.scalar(
        select(User).where(User.id == user.id).with_for_update().execution_options(populate_existing=True)
    )
    assert locked is not None
    if count < 0 and locked.paid_balance + count < 0:
        raise AppError(400, "Нельзя сделать платный баланс отрицательным")
    locked.paid_balance += count
    db.add(
        WalletTransaction(
            user_id=locked.id,
            kind="admin_grant",
            paid_delta=count,
            note=note or f"Ручное начисление администратором #{admin_id}",
        )
    )
    user.paid_balance = locked.paid_balance
