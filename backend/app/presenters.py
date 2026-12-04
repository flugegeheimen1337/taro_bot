from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Deck, Reading, SpreadType, User
from app.services.money import format_rub
from app.services.wallet import balance_payload


def media_url(path: str | None) -> str:
    if not path:
        return ""
    # Версия сбрасывает кэш: старые рисунки были без кириллицы и выглядели пустыми.
    return "/media/" + path.lstrip("/") + "?v=2"


def user_payload(db: Session, user: User) -> dict:
    balance = balance_payload(db, user)
    return {
        "id": user.id,
        "max_user_id": user.max_user_id,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "username": user.username,
        "created_at": user.created_at.isoformat() if user.created_at else None,
        **balance,
    }


def deck_brief(deck: Deck) -> dict:
    return {
        "id": deck.id,
        "slug": deck.slug,
        "title": deck.title,
        "description": deck.description,
        "kind": deck.kind,
        "allow_reversed": deck.allow_reversed,
        "is_demo": deck.is_demo,
        "back_url": media_url(deck.card_back_path),
    }


def spread_brief(spread: SpreadType) -> dict:
    positions = sorted(spread.positions, key=lambda item: item.index)
    return {
        "id": spread.id,
        "slug": spread.slug,
        "title": spread.title,
        "description": spread.description,
        "domain": spread.domain,
        "offered_count": spread.offered_count,
        "pick_count": spread.pick_count,
        "credit_cost": spread.credit_cost,
        "positions": [{"title": item.title, "description": item.description} for item in positions],
    }


def reading_payload(db: Session, reading: Reading) -> dict:
    spread = db.get(SpreadType, reading.spread_type_id)
    deck = db.get(Deck, reading.deck_id)
    payload = {
        "id": reading.id,
        "status": reading.status,
        "offered_count": reading.offered_count,
        "pick_count": reading.pick_count,
        "selected_slots": list(reading.selected_slots or []),
        "credit_cost": reading.credit_cost,
        "created_at": reading.created_at.isoformat() if reading.created_at else None,
        "completed_at": reading.completed_at.isoformat() if reading.completed_at else None,
        "spread": spread_brief(spread) if spread else None,
        "deck": deck_brief(deck) if deck else None,
        "cards": None,
        "summary": "",
        "disclaimer": "",
        "charge_source": "",
    }
    if reading.status == "completed":
        payload["summary"] = reading.summary_text
        payload["disclaimer"] = reading.disclaimer_snapshot
        payload["charge_source"] = reading.charge_source
        payload["cards"] = [
            {
                "position_title": card.position_title,
                "name": card.name_snapshot,
                "image_url": media_url(card.image_snapshot),
                "interpretation": card.interpretation_snapshot,
                "is_reversed": card.is_reversed,
            }
            for card in sorted(reading.cards, key=lambda item: item.pick_order)
        ]
    return payload


def reading_brief(db: Session, reading: Reading) -> dict:
    spread = db.get(SpreadType, reading.spread_type_id)
    deck = db.get(Deck, reading.deck_id)
    return {
        "id": reading.id,
        "status": reading.status,
        "spread_title": spread.title if spread else "",
        "deck_title": deck.title if deck else "",
        "created_at": reading.created_at.isoformat() if reading.created_at else None,
        "completed_at": reading.completed_at.isoformat() if reading.completed_at else None,
        "charge_source": reading.charge_source if reading.status == "completed" else "",
    }


def product_payload(product) -> dict:
    return {
        "id": product.id,
        "slug": product.slug,
        "kind": product.kind,
        "title": product.title,
        "description": product.description,
        "price_kopecks": product.price_kopecks,
        "price_label": format_rub(product.price_kopecks),
        "readings_count": product.readings_count,
        "duration_days": product.duration_days,
        "is_unlimited": product.is_unlimited,
        "is_active": product.is_active,
    }


def order_payload(order) -> dict:
    payment = order.payment
    return {
        "public_id": order.public_id,
        "status": order.status,
        "amount_kopecks": order.amount_kopecks,
        "price_label": format_rub(order.amount_kopecks),
        "currency": order.currency,
        "title": (order.product_snapshot or {}).get("title", ""),
        "created_at": order.created_at.isoformat() if order.created_at else None,
        "paid_at": order.paid_at.isoformat() if order.paid_at else None,
        "confirmation_url": payment.confirmation_url if payment and order.status == "pending" else "",
        "npd_status": payment.npd_status if payment else "",
        "npd_receipt_url": payment.npd_receipt_url if payment else "",
    }


def load_spread_map(db: Session) -> dict[int, SpreadType]:
    return {item.id: item for item in db.scalars(select(SpreadType)).all()}
