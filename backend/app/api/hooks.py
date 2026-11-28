import hmac
import logging

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.errors import AppError
from app.services.max_client import MaxClient
from app.services.payments import process_yookassa_notification
from app.services.settings_store import get_setting
from app.services.users import upsert_max_user

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1")


def _equal(left: str, right: str) -> bool:
    if len(left) != len(right):
        return False
    return hmac.compare_digest(left, right)


def _user_from_update(update: dict) -> tuple[int | None, int | None, dict, str]:
    kind = str(update.get("update_type") or "")
    if kind in {"bot_started", "bot_stopped"}:
        user = update.get("user") or {}
        return user.get("user_id"), update.get("chat_id"), user, ""
    if kind == "message_callback":
        callback = update.get("callback") or {}
        user = callback.get("user") or {}
        recipient = (update.get("message") or {}).get("recipient") or {}
        return user.get("user_id"), recipient.get("user_id") or recipient.get("chat_id"), user, str(callback.get("payload") or "")
    if kind == "message_created":
        message = update.get("message") or {}
        sender = message.get("sender") or {}
        if sender.get("is_bot"):
            return None, None, {}, ""
        recipient = message.get("recipient") or {}
        text = ((message.get("body") or {}).get("text")) or message.get("text") or ""
        return sender.get("user_id"), recipient.get("user_id") or recipient.get("chat_id"), sender, str(text)
    return None, None, {}, ""


@router.post("/max/webhook")
async def max_webhook(request: Request, db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    secret = settings.max_webhook_secret
    header = request.headers.get("x-max-bot-api-secret", "")
    if not secret or not _equal(header, secret):
        raise AppError(401, "Неверная подпись вебхука")
    try:
        update = await request.json()
    except Exception as exc:
        raise AppError(400, "Некорректное событие") from exc
    if not isinstance(update, dict):
        raise AppError(400, "Некорректное событие")
    user_id, chat_id, raw_user, text = _user_from_update(update)
    kind = str(update.get("update_type") or "")
    if user_id:
        profile = {
            "user_id": int(user_id),
            "first_name": raw_user.get("first_name") or raw_user.get("name") or "",
            "last_name": raw_user.get("last_name") or "",
            "username": raw_user.get("username") or "",
            "language_code": update.get("user_locale") or "",
            "chat_id": int(chat_id) if chat_id else None,
        }
        try:
            upsert_max_user(db, profile)
        except AppError:
            return {"ok": True}
    client = MaxClient()
    lowered = text.strip().lower()
    if kind == "bot_started" and user_id:
        client.send_to_user(int(user_id), get_setting(db, "welcome_text"))
    elif kind == "message_callback" and user_id:
        callback = update.get("callback") or {}
        callback_id = str(callback.get("callback_id") or "")
        if callback_id and lowered in {"help", "помощь"}:
            client.answer_callback(callback_id, get_setting(db, "help_text"))
        elif callback_id:
            client.answer_callback(callback_id, get_setting(db, "welcome_text"))
    elif kind == "message_created" and user_id and lowered in {"/start", "start", "начать", "привет", "помощь", "help", "/help"}:
        body = get_setting(db, "help_text") if lowered in {"помощь", "help", "/help"} else get_setting(db, "welcome_text")
        client.send_to_user(int(user_id), body)
    return {"ok": True}


@router.post("/payments/yookassa/webhook")
async def yookassa_webhook(request: Request, db: Session = Depends(get_db)) -> dict:
    try:
        body = await request.json()
    except Exception as exc:
        raise AppError(400, "Некорректное уведомление") from exc
    if not isinstance(body, dict):
        raise AppError(400, "Некорректное уведомление")
    result = process_yookassa_notification(db, body)
    log.info("YooKassa notification processed: %s", result)
    return {"ok": True}
