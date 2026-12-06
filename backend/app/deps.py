from fastapi import Cookie, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.errors import AppError
from app.models import Admin, AdminSession, User
from app.security import hash_token
from app.services.settings_store import get_setting
from app.services.users import user_from_token
from datetime import datetime, timezone


def client_ip(request: Request) -> str:
    real = request.headers.get("x-real-ip")
    if real:
        return real.strip()
    if request.client:
        return request.client.host
    return ""


def bearer_token(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    scheme, _, value = header.partition(" ")
    if scheme.lower() == "bearer" and value.strip():
        return value.strip()
    return None


def require_user(
    request: Request,
    db: Session = Depends(get_db),
    session: str | None = Cookie(default=None),
) -> User:
    # В окне MAX сайт открыт внутри другого сайта, и браузер не сохраняет куку.
    # Сессия поэтому принимается и из заголовка Authorization.
    user = user_from_token(db, bearer_token(request) or session)
    if user is None:
        raise AppError(401, "Нужно открыть мини-приложение в MAX")
    request.state.user = user
    return user


def ensure_open(db: Session) -> None:
    if get_setting(db, "maintenance_mode").lower() == "true":
        raise AppError(503, get_setting(db, "maintenance_message") or "Сервис на обслуживании")


def require_admin(
    db: Session = Depends(get_db),
    admin_session: str | None = Cookie(default=None),
) -> Admin:
    if not admin_session:
        raise AppError(401, "Войдите в панель управления")
    now = datetime.now(timezone.utc)
    row = db.scalar(select(AdminSession).where(AdminSession.token_hash == hash_token(admin_session)))
    if row is None or row.expires_at < now:
        raise AppError(401, "Войдите в панель управления")
    admin = db.get(Admin, row.admin_id)
    if admin is None or not admin.is_active:
        raise AppError(403, "Недостаточно прав")
    return admin


def dev_allowed() -> bool:
    settings = get_settings()
    return settings.dev_mode and not settings.is_production
