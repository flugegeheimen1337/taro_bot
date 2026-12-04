from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.deps import dev_allowed, ensure_open, require_user
from app.errors import AppError
from app.models import Card, Deck, Order, Product, Reading, SpreadType, User
from app.presenters import deck_brief, order_payload, product_payload, reading_brief, reading_payload, spread_brief, user_payload, media_url
from app.security import validate_init_data
from app.services.payments import confirm_mock, create_order, sync_order
from app.services.readings import cancel_reading, create_reading, reveal_reading, select_card
from app.services.settings_store import public_copy
from app.services.users import delete_account, dev_user, open_session, upsert_max_user

router = APIRouter(prefix="/api/v1")


class InitPayload(BaseModel):
    init_data: str = Field(min_length=1, max_length=8000)


class ReadingCreate(BaseModel):
    spread_id: int
    deck_id: int


class SelectPayload(BaseModel):
    slot_index: int


class OrderCreate(BaseModel):
    product_id: int


class MockConfirm(BaseModel):
    public_id: str


def _cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        "session",
        token,
        httponly=True,
        secure=settings.is_production,
        samesite="none" if settings.is_production else "lax",
        max_age=settings.session_ttl_days * 86400,
        path="/",
    )


def _with_token(db: Session, user: User, token: str) -> dict:
    payload = user_payload(db, user)
    payload["session_token"] = token
    return payload


@router.get("/config")
def config(db: Session = Depends(get_db)) -> dict:
    data = public_copy(db)
    settings = get_settings()
    username = settings.max_bot_username.strip().lstrip("@")
    data["dev_mode"] = dev_allowed()
    data["bot_url"] = f"https://max.ru/{username}" if username else ""
    return data


@router.post("/auth/max")
def auth_max(payload: InitPayload, response: Response, db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    profile = validate_init_data(payload.init_data, settings.max_bot_token, settings.auth_data_ttl_seconds)
    user = upsert_max_user(db, profile)
    token = open_session(db, user)
    _cookie(response, token)
    return _with_token(db, user, token)


@router.post("/auth/dev")
def auth_dev(response: Response, db: Session = Depends(get_db)) -> dict:
    user = dev_user(db)
    user.is_dev = True
    token = open_session(db, user)
    _cookie(response, token)
    return _with_token(db, user, token)


@router.post("/auth/logout")
def logout(response: Response) -> dict:
    response.delete_cookie("session", path="/")
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(require_user), db: Session = Depends(get_db)) -> dict:
    return user_payload(db, user)


@router.delete("/me")
def remove_me(response: Response, user: User = Depends(require_user), db: Session = Depends(get_db)) -> dict:
    delete_account(db, user)
    response.delete_cookie("session", path="/")
    return {"ok": True}


@router.get("/decks")
def decks(user: User = Depends(require_user), db: Session = Depends(get_db)) -> list[dict]:
    ensure_open(db)
    rows = db.scalars(select(Deck).where(Deck.is_active.is_(True)).order_by(Deck.sort_order, Deck.id)).all()
    return [deck_brief(row) for row in rows]


@router.get("/decks/{slug}")
def deck_detail(slug: str, user: User = Depends(require_user), db: Session = Depends(get_db)) -> dict:
    ensure_open(db)
    deck = db.scalar(select(Deck).where(Deck.slug == slug, Deck.is_active.is_(True)))
    if deck is None:
        raise AppError(404, "Колода не найдена")
    cards = db.scalars(select(Card).where(Card.deck_id == deck.id, Card.is_active.is_(True)).order_by(Card.number)).all()
    payload = deck_brief(deck)
    payload["cards"] = [
        {
            "id": card.id,
            "name": card.name,
            "short_description": card.short_description,
            "image_url": media_url(card.image_path),
        }
        for card in cards
    ]
    return payload


@router.get("/spreads")
def spreads(user: User = Depends(require_user), db: Session = Depends(get_db)) -> list[dict]:
    ensure_open(db)
    rows = db.scalars(
        select(SpreadType).where(SpreadType.is_active.is_(True)).order_by(SpreadType.sort_order, SpreadType.id)
    ).all()
    return [spread_brief(row) for row in rows]


@router.post("/readings")
def start_reading(payload: ReadingCreate, user: User = Depends(require_user), db: Session = Depends(get_db)) -> dict:
    ensure_open(db)
    reading = create_reading(db, user, payload.spread_id, payload.deck_id)
    return reading_payload(db, reading)


@router.get("/readings/active")
def active_reading(user: User = Depends(require_user), db: Session = Depends(get_db)) -> dict:
    ensure_open(db)
    reading = db.scalar(
        select(Reading).where(Reading.user_id == user.id, Reading.status == "selecting").order_by(Reading.id.desc())
    )
    return {"reading": reading_payload(db, reading) if reading else None}


@router.get("/readings")
def history(user: User = Depends(require_user), db: Session = Depends(get_db)) -> list[dict]:
    ensure_open(db)
    rows = db.scalars(
        select(Reading)
        .where(Reading.user_id == user.id, Reading.status == "completed")
        .order_by(Reading.completed_at.desc())
        .limit(100)
    ).all()
    return [reading_brief(db, row) for row in rows]


@router.get("/readings/{reading_id}")
def one_reading(reading_id: int, user: User = Depends(require_user), db: Session = Depends(get_db)) -> dict:
    ensure_open(db)
    reading = db.scalar(select(Reading).where(Reading.id == reading_id, Reading.user_id == user.id))
    if reading is None:
        raise AppError(404, "Расклад не найден")
    return reading_payload(db, reading)


@router.post("/readings/{reading_id}/select")
def choose(reading_id: int, payload: SelectPayload, user: User = Depends(require_user), db: Session = Depends(get_db)) -> dict:
    ensure_open(db)
    reading = select_card(db, user, reading_id, payload.slot_index)
    return reading_payload(db, reading)


@router.post("/readings/{reading_id}/reveal")
def reveal(reading_id: int, user: User = Depends(require_user), db: Session = Depends(get_db)) -> dict:
    ensure_open(db)
    reading = reveal_reading(db, user, reading_id)
    return reading_payload(db, reading)


@router.post("/readings/{reading_id}/cancel")
def cancel(reading_id: int, user: User = Depends(require_user), db: Session = Depends(get_db)) -> dict:
    ensure_open(db)
    cancel_reading(db, user, reading_id)
    return {"ok": True}


@router.get("/products")
def products(user: User = Depends(require_user), db: Session = Depends(get_db)) -> list[dict]:
    ensure_open(db)
    rows = db.scalars(select(Product).where(Product.is_active.is_(True)).order_by(Product.sort_order, Product.id)).all()
    return [product_payload(row) for row in rows]


@router.post("/orders")
def make_order(payload: OrderCreate, user: User = Depends(require_user), db: Session = Depends(get_db)) -> dict:
    ensure_open(db)
    order, _payment = create_order(db, user, payload.product_id)
    return order_payload(order)


@router.get("/orders")
def orders(user: User = Depends(require_user), db: Session = Depends(get_db)) -> list[dict]:
    rows = db.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.id.desc()).limit(50)).all()
    return [order_payload(row) for row in rows]


@router.get("/orders/{public_id}")
def one_order(public_id: str, user: User = Depends(require_user), db: Session = Depends(get_db)) -> dict:
    order = db.scalar(select(Order).where(Order.public_id == public_id, Order.user_id == user.id))
    if order is None:
        raise AppError(404, "Заказ не найден")
    return order_payload(order)


@router.post("/orders/{public_id}/sync")
def refresh_order(public_id: str, user: User = Depends(require_user), db: Session = Depends(get_db)) -> dict:
    return order_payload(sync_order(db, user, public_id))


@router.post("/payments/mock/confirm")
def mock_confirm(payload: MockConfirm, user: User = Depends(require_user), db: Session = Depends(get_db)) -> dict:
    order = confirm_mock(db, user, payload.public_id)
    return order_payload(order)
