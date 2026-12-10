import csv
import io
import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, Request, Response, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from PIL import Image

from app.config import WEAK_PASSWORDS, get_settings
from app.db import get_db
from app.deps import client_ip, require_admin
from app.errors import AppError
from app.models import (
    Admin,
    AdminAuditLog,
    AdminSession,
    Card,
    CardInterpretation,
    Deck,
    Order,
    Payment,
    Product,
    Reading,
    SpreadPosition,
    SpreadType,
    Subscription,
    User,
    WalletTransaction,
)
from app.security import hash_password, hash_token, new_token, session_expiry, verify_password
from app.services.content import DEFAULT_SETTINGS
from app.services.money import format_rub as rub
from app.services.settings_store import all_settings, set_setting
from app.services.wallet import admin_grant, balance_payload

router = APIRouter(prefix="/api/v1/admin")


class LoginIn(BaseModel):
    email: str
    password: str


class AccountIn(BaseModel):
    current_password: str
    email: str = ""
    new_password: str = ""


class GrantIn(BaseModel):
    amount: int
    note: str = ""


class BlockIn(BaseModel):
    blocked: bool


class DeckIn(BaseModel):
    slug: str = Field(min_length=2, max_length=64)
    title: str = Field(min_length=1, max_length=255)
    description: str = ""
    kind: str = "custom"
    allow_reversed: bool = False
    is_active: bool = True
    sort_order: int = 0


class CardIn(BaseModel):
    deck_id: int
    slug: str
    name: str
    number: int = 0
    short_description: str = ""
    is_active: bool = True
    general_text: str = ""
    love_text: str = ""
    finance_text: str = ""
    career_text: str = ""
    advice_text: str = ""


class PositionIn(BaseModel):
    title: str
    description: str = ""


class SpreadIn(BaseModel):
    slug: str
    title: str
    description: str = ""
    domain: str = "general"
    offered_count: int = 10
    pick_count: int = 3
    credit_cost: int = 1
    is_active: bool = True
    sort_order: int = 0
    positions: list[PositionIn]


class ProductIn(BaseModel):
    slug: str
    kind: str
    title: str
    description: str = ""
    price_kopecks: int
    readings_count: int | None = None
    duration_days: int | None = None
    is_unlimited: bool = False
    is_active: bool = True
    sort_order: int = 0


class SettingsIn(BaseModel):
    values: dict[str, str]


class ReceiptIn(BaseModel):
    url: str = ""


def audit(db: Session, admin: Admin, request: Request, action: str, entity: str, entity_id: str, details: dict | None = None) -> None:
    db.add(
        AdminAuditLog(
            admin_id=admin.id,
            action=action,
            entity=entity,
            entity_id=str(entity_id),
            details=details or {},
            ip=client_ip(request),
        )
    )


def _store_image(upload: UploadFile, relative: str) -> str:
    raw = upload.file.read(5 * 1024 * 1024 + 1)
    if len(raw) > 5 * 1024 * 1024:
        raise AppError(400, "Изображение больше 5 МБ")
    try:
        probe = Image.open(io.BytesIO(raw))
        probe.verify()
        image = Image.open(io.BytesIO(raw)).convert("RGB")
    except Exception as exc:
        raise AppError(400, "Загрузите JPG, PNG или WebP") from exc
    image.thumbnail((900, 1400))
    path = __import__("pathlib").Path(get_settings().media_root) / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, "WEBP", quality=82, method=4)
    return relative


def _check_spread(data: SpreadIn) -> None:
    if data.domain not in {"general", "love", "career", "finance", "future", "advice", "question"}:
        raise AppError(400, "Неизвестная тема расклада")
    if not 1 <= data.pick_count <= data.offered_count <= 30:
        raise AppError(400, "Проверьте число карт: выбрать можно не больше, чем предложено, и не больше 30")
    if data.credit_cost < 0:
        raise AppError(400, "Стоимость не может быть отрицательной")
    if len(data.positions) != data.pick_count:
        raise AppError(400, "Число позиций должно совпадать с числом выбираемых карт")


def _check_product(data: ProductIn) -> None:
    if data.kind not in {"single", "pack", "subscription"}:
        raise AppError(400, "Тип тарифа: single, pack или subscription")
    if data.price_kopecks < 0:
        raise AppError(400, "Цена не может быть отрицательной")
    if data.kind == "subscription":
        if not data.duration_days or data.duration_days <= 0:
            raise AppError(400, "У подписки укажите срок в днях")
        if not data.is_unlimited and (not data.readings_count or data.readings_count <= 0):
            raise AppError(400, "Укажите число раскладов или включите безлимит")
    elif not data.readings_count or data.readings_count <= 0:
        raise AppError(400, "Укажите, сколько раскладов входит в тариф")


@router.post("/login")
def login(payload: LoginIn, response: Response, request: Request, db: Session = Depends(get_db)) -> dict:
    admin = db.scalar(select(Admin).where(Admin.email == payload.email.strip().lower()))
    if admin is None or not admin.is_active or not verify_password(admin.password_hash, payload.password):
        raise AppError(401, "Неверная почта или пароль")
    token = new_token()
    db.add(AdminSession(admin_id=admin.id, token_hash=hash_token(token), expires_at=session_expiry(get_settings().session_ttl_days)))
    audit(db, admin, request, "login", "admin", admin.id)
    settings = get_settings()
    response.set_cookie(
        "admin_session",
        token,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
        max_age=settings.session_ttl_days * 86400,
        path="/",
    )
    return {"email": admin.email}


@router.post("/logout")
def logout(response: Response, admin: Admin = Depends(require_admin)) -> dict:
    response.delete_cookie("admin_session", path="/")
    return {"ok": True}


@router.get("/me")
def me(admin: Admin = Depends(require_admin)) -> dict:
    return {"email": admin.email}


@router.post("/account")
def update_account(payload: AccountIn, request: Request, admin: Admin = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    if not verify_password(admin.password_hash, payload.current_password):
        raise AppError(401, "Текущий пароль не подошёл")
    email = payload.email.strip().lower()
    new_password = payload.new_password
    changed = False
    if email and email != admin.email:
        if "@" not in email or " " in email or len(email) > 255:
            raise AppError(400, "Проверьте почту: нужна обычная почта без пробелов")
        taken = db.scalar(select(Admin).where(Admin.email == email, Admin.id != admin.id))
        if taken is not None:
            raise AppError(400, "Такая почта уже используется")
        admin.email = email
        changed = True
    if new_password:
        if len(new_password) < 10 or new_password.strip().lower() in WEAK_PASSWORDS:
            raise AppError(400, "Новый пароль нужен длиннее 10 символов и не из простых слов")
        admin.password_hash = hash_password(new_password)
        changed = True
    if not changed:
        raise AppError(400, "Укажите новую почту или новый пароль")
    audit(db, admin, request, "update_login", "admin", admin.id, {"email": admin.email})
    return {"email": admin.email}


@router.get("/dashboard")
def dashboard(admin: Admin = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    week_ago = datetime.now(timezone.utc) - timedelta(days=7)
    users = db.scalar(select(func.count()).select_from(User).where(User.is_deleted.is_(False))) or 0
    new_users = (
        db.scalar(select(func.count()).select_from(User).where(User.is_deleted.is_(False), User.created_at >= week_ago))
        or 0
    )
    readings = db.scalar(select(func.count()).select_from(Reading).where(Reading.status == "completed")) or 0
    free_readings = (
        db.scalar(select(func.count()).select_from(Reading).where(Reading.status == "completed", Reading.charge_source == "free"))
        or 0
    )
    paid_readings = (
        db.scalar(
            select(func.count()).select_from(Reading).where(
                Reading.status == "completed",
                Reading.charge_source.in_(["paid", "subscription", "mixed"]),
            )
        )
        or 0
    )
    purchases = db.scalar(select(func.count()).select_from(Order).where(Order.status == "paid")) or 0
    revenue = db.scalar(select(func.coalesce(func.sum(Order.amount_kopecks), 0)).where(Order.status == "paid")) or 0
    active_subs = db.scalar(select(func.count()).select_from(Subscription).where(Subscription.status == "active")) or 0
    buyers = (
        db.scalar(select(func.count(func.distinct(Order.user_id))).where(Order.status.in_(["paid", "refunded"]))) or 0
    )
    return {
        "users": users,
        "new_users_7d": new_users,
        "readings": readings,
        "free_readings": free_readings,
        "paid_readings": paid_readings,
        "purchases": purchases,
        "revenue_kopecks": int(revenue),
        "revenue_label": rub(int(revenue)),
        "active_subscriptions": active_subs,
        "conversion": round(buyers / users, 4) if users else 0,
    }


@router.get("/users")
def users(q: str = "", offset: int = 0, admin: Admin = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    query = select(User).order_by(User.id.desc())
    if q.strip():
        if q.strip().isdigit():
            query = query.where(User.max_user_id == int(q.strip()))
        else:
            like = f"%{q.strip()}%"
            query = query.where(User.username.ilike(like) | User.first_name.ilike(like))
    rows = db.scalars(query.offset(max(offset, 0)).limit(50)).all()
    return {
        "items": [
            {
                "id": row.id,
                "max_user_id": row.max_user_id,
                "first_name": row.first_name,
                "username": row.username,
                "free_balance": row.free_balance,
                "paid_balance": row.paid_balance,
                "is_blocked": row.is_blocked,
                "is_deleted": row.is_deleted,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in rows
        ]
    }


@router.get("/users/{user_id}")
def user_detail(user_id: int, admin: Admin = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    user = db.get(User, user_id)
    if user is None:
        raise AppError(404, "Пользователь не найден")
    txs = db.scalars(select(WalletTransaction).where(WalletTransaction.user_id == user.id).order_by(WalletTransaction.id.desc()).limit(50)).all()
    orders = db.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.id.desc()).limit(30)).all()
    sub = db.scalar(select(Subscription).where(Subscription.user_id == user.id, Subscription.status == "active"))
    return {
        "id": user.id,
        "max_user_id": user.max_user_id,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "username": user.username,
        "is_blocked": user.is_blocked,
        "is_deleted": user.is_deleted,
        "created_at": user.created_at.isoformat() if user.created_at else None,
        **balance_payload(db, user),
        "subscription": None
        if not sub
        else {"title": sub.title, "ends_at": sub.ends_at.isoformat(), "status": sub.status, "is_unlimited": sub.is_unlimited},
        "transactions": [
            {
                "id": tx.id,
                "kind": tx.kind,
                "free_delta": tx.free_delta,
                "paid_delta": tx.paid_delta,
                "note": tx.note,
                "created_at": tx.created_at.isoformat() if tx.created_at else None,
            }
            for tx in txs
        ],
        "orders": [
            {
                "public_id": order.public_id,
                "status": order.status,
                "amount_label": rub(order.amount_kopecks),
                "title": (order.product_snapshot or {}).get("title", ""),
                "created_at": order.created_at.isoformat() if order.created_at else None,
            }
            for order in orders
        ],
    }


@router.post("/users/{user_id}/grant")
def grant(user_id: int, payload: GrantIn, request: Request, admin: Admin = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    user = db.get(User, user_id)
    if user is None or user.is_deleted:
        raise AppError(404, "Пользователь не найден")
    admin_grant(db, user, payload.amount, payload.note, admin.id)
    audit(db, admin, request, "grant", "user", user.id, {"amount": payload.amount})
    return {"paid_balance": user.paid_balance}


@router.post("/users/{user_id}/block")
def block(user_id: int, payload: BlockIn, request: Request, admin: Admin = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    user = db.get(User, user_id)
    if user is None:
        raise AppError(404, "Пользователь не найден")
    user.is_blocked = payload.blocked
    if payload.blocked:
        from sqlalchemy import delete as sql_delete

        from app.models import UserSession

        db.execute(sql_delete(UserSession).where(UserSession.user_id == user.id))
    audit(db, admin, request, "block" if payload.blocked else "unblock", "user", user.id)
    return {"is_blocked": user.is_blocked}


@router.get("/decks")
def decks(admin: Admin = Depends(require_admin), db: Session = Depends(get_db)) -> list[dict]:
    rows = db.scalars(select(Deck).order_by(Deck.sort_order, Deck.id)).all()
    return [
        {
            "id": row.id,
            "slug": row.slug,
            "title": row.title,
            "description": row.description,
            "kind": row.kind,
            "allow_reversed": row.allow_reversed,
            "is_active": row.is_active,
            "is_demo": row.is_demo,
            "sort_order": row.sort_order,
            "cards": db.scalar(select(func.count()).select_from(Card).where(Card.deck_id == row.id)) or 0,
        }
        for row in rows
    ]


@router.post("/decks")
def create_deck(payload: DeckIn, request: Request, admin: Admin = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    if db.scalar(select(Deck).where(Deck.slug == payload.slug)):
        raise AppError(400, "Колода с таким кодом уже есть")
    deck = Deck(**payload.model_dump(), is_demo=False)
    db.add(deck)
    db.flush()
    audit(db, admin, request, "create", "deck", deck.id)
    return {"id": deck.id}


@router.patch("/decks/{deck_id}")
def update_deck(deck_id: int, payload: DeckIn, request: Request, admin: Admin = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    deck = db.get(Deck, deck_id)
    if deck is None:
        raise AppError(404, "Колода не найдена")
    for key, value in payload.model_dump().items():
        setattr(deck, key, value)
    audit(db, admin, request, "update", "deck", deck.id)
    return {"ok": True}


@router.post("/decks/{deck_id}/back")
def deck_back(deck_id: int, request: Request, file: UploadFile = File(...), admin: Admin = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    deck = db.get(Deck, deck_id)
    if deck is None:
        raise AppError(404, "Колода не найдена")
    deck.card_back_path = _store_image(file, f"backs/{deck.slug}.webp")
    audit(db, admin, request, "upload_back", "deck", deck.id)
    return {"ok": True}


@router.get("/cards")
def cards(deck_id: int, admin: Admin = Depends(require_admin), db: Session = Depends(get_db)) -> list[dict]:
    rows = db.scalars(select(Card).where(Card.deck_id == deck_id).order_by(Card.number, Card.id)).all()
    result = []
    for card in rows:
        text = db.scalar(select(CardInterpretation).where(CardInterpretation.card_id == card.id, CardInterpretation.orientation == "upright"))
        result.append(
            {
                "id": card.id,
                "slug": card.slug,
                "name": card.name,
                "number": card.number,
                "short_description": card.short_description,
                "is_active": card.is_active,
                "image_url": f"/media/{card.image_path}" if card.image_path else "",
                "general_text": text.general_text if text else "",
                "love_text": text.love_text if text else "",
                "finance_text": text.finance_text if text else "",
                "career_text": text.career_text if text else "",
                "advice_text": text.advice_text if text else "",
            }
        )
    return result


def _save_texts(db: Session, card: Card, data: CardIn | dict) -> None:
    values = data if isinstance(data, dict) else data.model_dump()
    row = db.scalar(select(CardInterpretation).where(CardInterpretation.card_id == card.id, CardInterpretation.orientation == "upright"))
    if row is None:
        row = CardInterpretation(card_id=card.id, orientation="upright")
        db.add(row)
    for field in ("general_text", "love_text", "finance_text", "career_text", "advice_text"):
        setattr(row, field, values.get(field) or "")


@router.post("/cards")
def create_card(payload: CardIn, request: Request, admin: Admin = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    if db.get(Deck, payload.deck_id) is None:
        raise AppError(404, "Колода не найдена")
    card = Card(
        deck_id=payload.deck_id,
        slug=payload.slug,
        name=payload.name,
        number=payload.number,
        short_description=payload.short_description,
        is_active=payload.is_active,
    )
    db.add(card)
    db.flush()
    _save_texts(db, card, payload)
    audit(db, admin, request, "create", "card", card.id)
    return {"id": card.id}


@router.patch("/cards/{card_id}")
def update_card(card_id: int, payload: CardIn, request: Request, admin: Admin = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    card = db.get(Card, card_id)
    if card is None:
        raise AppError(404, "Карта не найдена")
    card.deck_id = payload.deck_id
    card.slug = payload.slug
    card.name = payload.name
    card.number = payload.number
    card.short_description = payload.short_description
    card.is_active = payload.is_active
    _save_texts(db, card, payload)
    audit(db, admin, request, "update", "card", card.id)
    return {"ok": True}


@router.post("/cards/{card_id}/image")
def card_image(card_id: int, request: Request, file: UploadFile = File(...), admin: Admin = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    card = db.get(Card, card_id)
    if card is None:
        raise AppError(404, "Карта не найдена")
    deck = db.get(Deck, card.deck_id)
    slug = deck.slug if deck else "custom"
    card.image_path = _store_image(file, f"cards/{slug}/{card.slug}.webp")
    audit(db, admin, request, "upload_image", "card", card.id)
    return {"image_url": f"/media/{card.image_path}"}


@router.post("/cards/import")
async def import_cards(deck_id: int, request: Request, file: UploadFile = File(...), admin: Admin = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    if db.get(Deck, deck_id) is None:
        raise AppError(404, "Колода не найдена")
    raw = await file.read()
    if len(raw) > 2 * 1024 * 1024:
        raise AppError(400, "Файл импорта больше 2 МБ")
    name = (file.filename or "").lower()
    rows: list[dict]
    if name.endswith(".json") or (file.content_type or "").endswith("json"):
        parsed = json.loads(raw.decode("utf-8-sig"))
        if not isinstance(parsed, list):
            raise AppError(400, "JSON должен быть списком карт")
        rows = parsed
    else:
        text = raw.decode("utf-8-sig")
        rows = list(csv.DictReader(io.StringIO(text)))
    updated = 0
    for item in rows:
        slug = str(item.get("slug") or "").strip()
        title = str(item.get("name") or "").strip()
        if not slug or not title:
            continue
        card = db.scalar(select(Card).where(Card.deck_id == deck_id, Card.slug == slug))
        if card is None:
            card = Card(deck_id=deck_id, slug=slug, name=title, number=int(item.get("number") or 0))
            db.add(card)
            db.flush()
        card.name = title
        card.short_description = str(item.get("short_description") or card.short_description or "")
        if str(item.get("is_active") or "").lower() in {"0", "false", "нет"}:
            card.is_active = False
        _save_texts(db, card, item)
        updated += 1
    audit(db, admin, request, "import", "deck", deck_id, {"cards": updated})
    return {"updated": updated}


@router.get("/cards/export")
def export_cards(deck_id: int, admin: Admin = Depends(require_admin), db: Session = Depends(get_db)) -> StreamingResponse:
    rows = db.scalars(select(Card).where(Card.deck_id == deck_id).order_by(Card.number)).all()
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["slug", "name", "number", "short_description", "is_active", "general_text", "love_text", "finance_text", "career_text", "advice_text"])
    for card in rows:
        text = db.scalar(select(CardInterpretation).where(CardInterpretation.card_id == card.id, CardInterpretation.orientation == "upright"))
        writer.writerow(
            [
                card.slug,
                card.name,
                card.number,
                card.short_description,
                "true" if card.is_active else "false",
                text.general_text if text else "",
                text.love_text if text else "",
                text.finance_text if text else "",
                text.career_text if text else "",
                text.advice_text if text else "",
            ]
        )
    buffer.seek(0)
    return StreamingResponse(
        iter([buffer.getvalue().encode("utf-8-sig")]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=cards.csv"},
    )


@router.get("/spreads")
def spreads(admin: Admin = Depends(require_admin), db: Session = Depends(get_db)) -> list[dict]:
    rows = db.scalars(select(SpreadType).order_by(SpreadType.sort_order, SpreadType.id)).all()
    result = []
    for row in rows:
        positions = db.scalars(select(SpreadPosition).where(SpreadPosition.spread_type_id == row.id).order_by(SpreadPosition.index)).all()
        result.append(
            {
                "id": row.id,
                "slug": row.slug,
                "title": row.title,
                "description": row.description,
                "domain": row.domain,
                "offered_count": row.offered_count,
                "pick_count": row.pick_count,
                "credit_cost": row.credit_cost,
                "is_active": row.is_active,
                "sort_order": row.sort_order,
                "positions": [{"title": item.title, "description": item.description} for item in positions],
            }
        )
    return result


@router.post("/spreads")
def create_spread(payload: SpreadIn, request: Request, admin: Admin = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    _check_spread(payload)
    spread = SpreadType(
        slug=payload.slug,
        title=payload.title,
        description=payload.description,
        domain=payload.domain,
        offered_count=payload.offered_count,
        pick_count=payload.pick_count,
        credit_cost=payload.credit_cost,
        is_active=payload.is_active,
        sort_order=payload.sort_order,
    )
    db.add(spread)
    db.flush()
    for index, position in enumerate(payload.positions):
        db.add(SpreadPosition(spread_type_id=spread.id, index=index, title=position.title, description=position.description))
    audit(db, admin, request, "create", "spread", spread.id)
    return {"id": spread.id}


@router.patch("/spreads/{spread_id}")
def update_spread(spread_id: int, payload: SpreadIn, request: Request, admin: Admin = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    _check_spread(payload)
    spread = db.get(SpreadType, spread_id)
    if spread is None:
        raise AppError(404, "Расклад не найден")
    for field in ("slug", "title", "description", "domain", "offered_count", "pick_count", "credit_cost", "is_active", "sort_order"):
        setattr(spread, field, getattr(payload, field))
    db.query(SpreadPosition).filter(SpreadPosition.spread_type_id == spread.id).delete()
    for index, position in enumerate(payload.positions):
        db.add(SpreadPosition(spread_type_id=spread.id, index=index, title=position.title, description=position.description))
    audit(db, admin, request, "update", "spread", spread.id)
    return {"ok": True}


@router.get("/products")
def products(admin: Admin = Depends(require_admin), db: Session = Depends(get_db)) -> list[dict]:
    rows = db.scalars(select(Product).order_by(Product.sort_order, Product.id)).all()
    return [
        {
            "id": row.id,
            "slug": row.slug,
            "kind": row.kind,
            "title": row.title,
            "description": row.description,
            "price_kopecks": row.price_kopecks,
            "price_label": rub(row.price_kopecks),
            "readings_count": row.readings_count,
            "duration_days": row.duration_days,
            "is_unlimited": row.is_unlimited,
            "is_active": row.is_active,
            "sort_order": row.sort_order,
        }
        for row in rows
    ]


@router.post("/products")
def create_product(payload: ProductIn, request: Request, admin: Admin = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    _check_product(payload)
    product = Product(**payload.model_dump())
    db.add(product)
    db.flush()
    audit(db, admin, request, "create", "product", product.id)
    return {"id": product.id}


@router.patch("/products/{product_id}")
def update_product(product_id: int, payload: ProductIn, request: Request, admin: Admin = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    _check_product(payload)
    product = db.get(Product, product_id)
    if product is None:
        raise AppError(404, "Тариф не найден")
    for key, value in payload.model_dump().items():
        setattr(product, key, value)
    audit(db, admin, request, "update", "product", product.id, {"price_kopecks": payload.price_kopecks})
    return {"ok": True}


@router.delete("/products/{product_id}")
def delete_product(product_id: int, request: Request, admin: Admin = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    product = db.get(Product, product_id)
    if product is None:
        raise AppError(404, "Тариф не найден")
    used = db.scalar(select(func.count()).select_from(Order).where(Order.product_id == product.id)) or 0
    if used:
        product.is_active = False
    else:
        db.delete(product)
    audit(db, admin, request, "delete", "product", product_id)
    return {"ok": True}


@router.get("/payments")
def payments(status: str = "", admin: Admin = Depends(require_admin), db: Session = Depends(get_db)) -> list[dict]:
    query = select(Payment, Order, User).join(Order, Payment.order_id == Order.id).join(User, Order.user_id == User.id).order_by(Payment.id.desc())
    if status:
        query = query.where(Payment.status == status)
    rows = db.execute(query.limit(200)).all()
    return [
        {
            "id": payment.id,
            "order_public_id": order.public_id,
            "max_user_id": user.max_user_id,
            "amount_kopecks": payment.amount_kopecks,
            "amount_label": rub(payment.amount_kopecks),
            "currency": payment.currency,
            "status": payment.status,
            "provider": payment.provider,
            "npd_status": payment.npd_status,
            "npd_receipt_url": payment.npd_receipt_url,
            "created_at": payment.created_at.isoformat() if payment.created_at else None,
        }
        for payment, order, user in rows
    ]


@router.get("/payments/export")
def export_payments(admin: Admin = Depends(require_admin), db: Session = Depends(get_db)) -> StreamingResponse:
    rows = db.execute(
        select(Payment, Order, User).join(Order, Payment.order_id == Order.id).join(User, Order.user_id == User.id).order_by(Payment.id)
    ).all()
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["payment_id", "order", "max_user_id", "amount_kopecks", "currency", "status", "provider", "created_at", "npd_receipt_url"])
    for payment, order, user in rows:
        writer.writerow(
            [
                payment.id,
                order.public_id,
                user.max_user_id or "",
                payment.amount_kopecks,
                payment.currency,
                payment.status,
                payment.provider,
                payment.created_at.isoformat() if payment.created_at else "",
                payment.npd_receipt_url,
            ]
        )
    buffer.seek(0)
    return StreamingResponse(
        iter([buffer.getvalue().encode("utf-8-sig")]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=payments.csv"},
    )


@router.patch("/payments/{payment_id}/receipt")
def receipt(payment_id: int, payload: ReceiptIn, request: Request, admin: Admin = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    payment = db.get(Payment, payment_id)
    if payment is None:
        raise AppError(404, "Платёж не найден")
    payment.npd_receipt_url = payload.url.strip()
    payment.npd_status = "issued" if payment.npd_receipt_url else "pending_manual"
    audit(db, admin, request, "receipt", "payment", payment.id)
    return {"ok": True}


@router.get("/settings")
def get_settings_view(admin: Admin = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    return {"values": all_settings(db)}


@router.put("/settings")
def put_settings(payload: SettingsIn, request: Request, admin: Admin = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    for key, value in payload.values.items():
        if key not in DEFAULT_SETTINGS:
            raise AppError(400, f"Неизвестная настройка: {key}")
        set_setting(db, key, value)
    audit(db, admin, request, "settings", "settings", "all", {"keys": list(payload.values)})
    return {"ok": True}


@router.get("/audit")
def audit_log(admin: Admin = Depends(require_admin), db: Session = Depends(get_db)) -> list[dict]:
    rows = db.scalars(select(AdminAuditLog).order_by(AdminAuditLog.id.desc()).limit(100)).all()
    return [
        {
            "id": row.id,
            "action": row.action,
            "entity": row.entity,
            "entity_id": row.entity_id,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in rows
    ]
