import hashlib
import hmac
import json
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl, unquote

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.errors import AppError

_hasher = PasswordHasher()  # Argon2id по умолчанию


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _decode_pairs(init_data: str) -> list[tuple[str, str]]:
    raw = init_data.strip()
    if "#WebAppData=" in raw or raw.startswith("http"):
        fragment = raw.split("#", 1)[-1]
        fragment_pairs = list(parse_qsl(fragment, keep_blank_values=True, strict_parsing=False))
        web_app_values = [value for key, value in fragment_pairs if key == "WebAppData"]
        if len(web_app_values) != 1:
            raise AppError(401, "Некорректные данные запуска MAX")
        raw = web_app_values[0]
    parts = raw.split("&") if raw else []
    pairs: list[tuple[str, str]] = []
    seen: set[str] = set()
    for part in parts:
        if not part or "=" not in part:
            raise AppError(401, "Некорректные данные запуска MAX")
        key, value = part.split("=", 1)
        if key in seen:
            raise AppError(401, "Некорректные данные запуска MAX")
        seen.add(key)
        pairs.append((key, unquote(value)))
    return pairs


def validate_init_data(init_data: str, bot_token: str, ttl_seconds: int) -> dict:
    """Проверка подписи WebAppData по документации MAX.

    secret_key = HMAC_SHA256(key="WebAppData", msg=bot_token)
    hash = hex(HMAC_SHA256(key=secret_key, msg=launch_params))
    """
    if not bot_token:
        raise AppError(503, "Бот MAX ещё не настроен")
    pairs = _decode_pairs(init_data)
    hash_values = [value for key, value in pairs if key == "hash"]
    if len(hash_values) != 1 or not hash_values[0]:
        raise AppError(401, "Подпись данных MAX не прошла проверку")
    original_hash = hash_values[0]
    signed = sorted((key, value) for key, value in pairs if key != "hash")
    launch_params = "\n".join(f"{key}={value}" for key, value in signed)
    secret_key = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    calculated = hmac.new(secret_key, launch_params.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calculated, original_hash):
        raise AppError(401, "Подпись данных MAX не прошла проверку")
    payload = dict(signed)
    try:
        auth_date = int(payload.get("auth_date", "0"))
    except ValueError as exc:
        raise AppError(401, "Срок действия данных MAX истёк") from exc
    now = int(datetime.now(timezone.utc).timestamp())
    if auth_date <= 0 or now - auth_date > ttl_seconds or auth_date > now + 60:
        raise AppError(401, "Срок действия данных MAX истёк")
    user_raw = payload.get("user")
    if not user_raw:
        raise AppError(401, "В данных MAX нет пользователя")
    try:
        user = json.loads(user_raw)
    except json.JSONDecodeError as exc:
        raise AppError(401, "Некорректные данные запуска MAX") from exc
    user_id = user.get("id")
    if user_id is None:
        raise AppError(401, "Некорректные данные запуска MAX")
    chat = None
    if payload.get("chat"):
        try:
            chat = json.loads(payload["chat"])
        except json.JSONDecodeError:
            chat = None
    return {
        "user_id": int(user_id),
        "first_name": user.get("first_name") or "",
        "last_name": user.get("last_name") or "",
        "username": user.get("username") or "",
        "language_code": user.get("language_code") or "",
        "chat_id": int(chat["id"]) if chat and chat.get("id") is not None else None,
        "start_param": payload.get("start_param") or "",
        "auth_date": auth_date,
    }


def session_expiry(days: int) -> datetime:
    return datetime.now(timezone.utc) + timedelta(days=days)
