import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models import User
from app.services.max_client import MaxClient
from app.services.settings_store import get_setting
from app.services.wallet import expire_subscriptions

log = logging.getLogger(__name__)


def process_expirations(db: Session) -> None:
    items = expire_subscriptions(db)
    notify = get_setting(db, "notify_subscription_end").lower() == "true"
    client = MaxClient()
    now = datetime.now(timezone.utc)
    for item in items:
        if item.expiry_notified_at is not None or not notify or not client.enabled:
            continue
        user = db.get(User, item.user_id)
        if user is None or user.is_deleted or not user.max_user_id:
            item.expiry_notified_at = now
            continue
        sent = client.send_to_user(
            user.max_user_id,
            f"Подписка «{item.title}» закончилась. Новый тариф можно выбрать в мини-приложении.",
        )
        if sent:
            item.expiry_notified_at = now
        else:
            log.info("Subscription expiry notice was not delivered")


def notify_purchase(db: Session, user: User, title: str) -> None:
    if get_setting(db, "notify_purchases").lower() != "true":
        return
    if not user.max_user_id or user.is_deleted:
        return
    MaxClient().send_to_user(
        user.max_user_id,
        f"Оплата получена: {title}. Расклады уже в профиле. "
        "Чек самозанятого продавец формирует в «Мой налог» и пришлёт ссылку, если она появится в заказе.",
    )
