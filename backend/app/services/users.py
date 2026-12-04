from datetime import datetime, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import AppError
from app.models import (
    FreeGrantClaim,
    Reading,
    User,
    UserSession,
    WalletTransaction,
)
from app.security import hash_token, new_token, session_expiry
from app.services.settings_store import get_setting


def _free_count(db: Session) -> int:
    raw = get_setting(db, "free_readings_for_new", str(get_settings().free_readings_default))
    try:
        value = int(raw)
    except ValueError:
        value = 2
    return max(0, value)


def upsert_max_user(db: Session, profile: dict) -> User:
    max_id = int(profile["user_id"])
    user = db.scalar(select(User).where(User.max_user_id == max_id, User.is_deleted.is_(False)))
    if user is None:
        user = User(
            max_user_id=max_id,
            first_name=(profile.get("first_name") or "")[:255],
            last_name=(profile.get("last_name") or "")[:255],
            username=(profile.get("username") or "")[:255],
            language_code=(profile.get("language_code") or "")[:16],
            chat_id=profile.get("chat_id"),
        )
        db.add(user)
        db.flush()
        claim = db.get(FreeGrantClaim, max_id)
        if claim is None:
            count = _free_count(db)
            user.free_balance = count
            db.add(FreeGrantClaim(max_user_id=max_id, user_id=user.id))
            if count:
                db.add(
                    WalletTransaction(
                        user_id=user.id,
                        kind="grant_free",
                        free_delta=count,
                        note="Бесплатные расклады новому пользователю",
                        idempotency_key=f"free-grant-{max_id}",
                    )
                )
        else:
            claim.user_id = user.id
    else:
        user.first_name = (profile.get("first_name") or user.first_name)[:255]
        user.last_name = (profile.get("last_name") or user.last_name)[:255]
        user.username = (profile.get("username") or user.username)[:255]
        user.language_code = (profile.get("language_code") or user.language_code)[:16]
        if profile.get("chat_id"):
            user.chat_id = profile["chat_id"]
    if user.is_blocked:
        raise AppError(403, "Доступ ограничен")
    return user


def dev_user(db: Session) -> User:
    settings = get_settings()
    if settings.is_production or not settings.dev_mode:
        raise AppError(404, "Тестовый вход отключён")
    return upsert_max_user(
        db,
        {
            "user_id": settings.dev_max_user_id,
            "first_name": "Тестовый",
            "last_name": "Гость",
            "username": "dev_guest",
            "language_code": "ru",
            "chat_id": None,
        },
    )


def open_session(db: Session, user: User) -> str:
    token = new_token()
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_token(token),
            expires_at=session_expiry(get_settings().session_ttl_days),
        )
    )
    return token


def user_from_token(db: Session, token: str | None) -> User | None:
    if not token:
        return None
    now = datetime.now(timezone.utc)
    session = db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(token)))
    if session is None or session.expires_at < now:
        return None
    user = db.get(User, session.user_id)
    if user is None or user.is_deleted or user.is_blocked:
        return None
    return user


def delete_account(db: Session, user: User) -> None:
    """Стирает персональные данные. Финансовые записи и факт бесплатного начисления сохраняются."""
    db.execute(delete(Reading).where(Reading.user_id == user.id))
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    user.first_name = ""
    user.last_name = ""
    user.username = ""
    user.language_code = ""
    user.chat_id = None
    user.max_user_id = None
    user.is_deleted = True
    user.deleted_at = datetime.now(timezone.utc)
