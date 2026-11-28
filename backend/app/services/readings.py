import random
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.errors import AppError
from app.models import Card, CardInterpretation, Deck, Reading, ReadingCandidate, ReadingCard, SpreadType, User
from app.services.content import DISCLAIMER
from app.services.interpretation import PlacedCard, interpreter
from app.services.settings_store import get_setting
from app.services.wallet import can_afford, charge


def _active_reading(db: Session, user_id: int) -> Reading | None:
    return db.scalar(
        select(Reading)
        .where(Reading.user_id == user_id, Reading.status == "selecting")
        .options(selectinload(Reading.candidates))
        .order_by(Reading.id.desc())
    )


def create_reading(db: Session, user: User, spread_id: int, deck_id: int) -> Reading:
    existing = _active_reading(db, user.id)
    if existing is not None:
        if existing.spread_type_id == spread_id and existing.deck_id == deck_id:
            return existing
        raise AppError(409, "Сначала завершите или отмените незакрытый расклад")
    spread = db.get(SpreadType, spread_id)
    deck = db.get(Deck, deck_id)
    if spread is None or not spread.is_active:
        raise AppError(404, "Расклад недоступен")
    if deck is None or not deck.is_active:
        raise AppError(404, "Колода недоступна")
    if spread.pick_count > spread.offered_count:
        raise AppError(400, "В раскладе нельзя выбрать больше карт, чем предложено")
    if not can_afford(db, user, spread.credit_cost):
        raise AppError(409, "Недостаточно раскладов. Пополнить баланс можно в магазине.")
    card_ids = list(
        db.scalars(select(Card.id).where(Card.deck_id == deck.id, Card.is_active.is_(True)))
    )
    if len(card_ids) < spread.offered_count:
        raise AppError(400, "В колоде слишком мало активных карт для этого расклада")
    chosen = random.sample(card_ids, spread.offered_count)
    reading = Reading(
        user_id=user.id,
        spread_type_id=spread.id,
        deck_id=deck.id,
        status="selecting",
        offered_count=spread.offered_count,
        pick_count=spread.pick_count,
        credit_cost=spread.credit_cost,
        selected_slots=[],
    )
    db.add(reading)
    db.flush()
    reversed_ids = set()
    if deck.allow_reversed:
        reversed_ready = set(
            db.scalars(
                select(CardInterpretation.card_id).where(
                    CardInterpretation.card_id.in_(chosen),
                    CardInterpretation.orientation == "reversed",
                )
            )
        )
        reversed_ids = {card_id for card_id in chosen if card_id in reversed_ready and random.random() < 0.5}
    for slot, card_id in enumerate(chosen):
        db.add(
            ReadingCandidate(
                reading_id=reading.id,
                slot_index=slot,
                card_id=card_id,
                is_reversed=card_id in reversed_ids,
            )
        )
    db.flush()
    return reading


def select_card(db: Session, user: User, reading_id: int, slot_index: int) -> Reading:
    reading = db.scalar(
        select(Reading).where(Reading.id == reading_id, Reading.user_id == user.id).with_for_update()
    )
    if reading is None:
        raise AppError(404, "Расклад не найден")
    if reading.status != "selecting":
        raise AppError(409, "Карты этого расклада уже открыты")
    if slot_index < 0 or slot_index >= reading.offered_count:
        raise AppError(400, "Такой карты нет в раскладе")
    selected = list(reading.selected_slots or [])
    if slot_index in selected:
        return reading
    if len(selected) >= reading.pick_count:
        raise AppError(400, "Вы уже выбрали нужное число карт")
    selected.append(slot_index)
    reading.selected_slots = selected
    db.flush()
    return reading


def cancel_reading(db: Session, user: User, reading_id: int) -> None:
    reading = db.scalar(select(Reading).where(Reading.id == reading_id, Reading.user_id == user.id))
    if reading is None:
        raise AppError(404, "Расклад не найден")
    if reading.status != "selecting":
        raise AppError(409, "Завершённый расклад нельзя отменить")
    reading.status = "cancelled"


def reveal_reading(db: Session, user: User, reading_id: int) -> Reading:
    reading = db.scalar(
        select(Reading)
        .where(Reading.id == reading_id, Reading.user_id == user.id)
        .with_for_update()
        .execution_options(populate_existing=True)
        .options(selectinload(Reading.cards))
    )
    if reading is None:
        raise AppError(404, "Расклад не найден")
    if reading.status == "completed":
        return reading
    if reading.status != "selecting":
        raise AppError(409, "Этот расклад нельзя открыть")
    selected = list(reading.selected_slots or [])
    if len(selected) != reading.pick_count:
        raise AppError(400, "Сначала выберите все карты")
    if reading.charged:
        raise AppError(409, "Расклад уже списан")
    source = charge(db, user, reading.credit_cost, reading.id)
    spread = db.get(SpreadType, reading.spread_type_id)
    positions = sorted(spread.positions, key=lambda item: item.index) if spread else []
    candidates = {
        item.slot_index: item
        for item in db.scalars(select(ReadingCandidate).where(ReadingCandidate.reading_id == reading.id))
    }
    placed: list[PlacedCard] = []
    domain = spread.domain if spread else "general"
    for order, slot in enumerate(selected):
        candidate = candidates.get(slot)
        if candidate is None:
            raise AppError(500, "Не удалось собрать расклад")
        card = db.get(Card, candidate.card_id)
        if card is None:
            raise AppError(500, "Карта не найдена")
        orientation = "reversed" if candidate.is_reversed else "upright"
        text_row = db.scalar(
            select(CardInterpretation).where(
                CardInterpretation.card_id == card.id,
                CardInterpretation.orientation == orientation,
            )
        )
        if text_row is None:
            text_row = db.scalar(
                select(CardInterpretation).where(
                    CardInterpretation.card_id == card.id,
                    CardInterpretation.orientation == "upright",
                )
            )
        general = text_row.general_text if text_row else ""
        love = text_row.love_text if text_row else ""
        finance = text_row.finance_text if text_row else ""
        career = text_row.career_text if text_row else ""
        advice = text_row.advice_text if text_row else ""
        body = interpreter.domain_text(domain, general, love, finance, career, advice)
        position = positions[order].title if order < len(positions) else f"Карта {order + 1}"
        name = card.name + (" (перевёрнутая)" if candidate.is_reversed else "")
        placed.append(PlacedCard(name=name, position=position, text=body, advice=advice))
        db.add(
            ReadingCard(
                reading_id=reading.id,
                pick_order=order,
                slot_index=slot,
                card_id=card.id,
                position_title=position,
                is_reversed=candidate.is_reversed,
                name_snapshot=name,
                image_snapshot=card.image_path,
                interpretation_snapshot=body,
            )
        )
    summary, _ = interpreter.compose(domain, spread.title if spread else "Расклад", placed)
    disclaimer = get_setting(db, "disclaimer", DISCLAIMER)
    reading.summary_text = summary
    reading.disclaimer_snapshot = disclaimer
    reading.status = "completed"
    reading.charged = True
    reading.charge_source = source
    reading.completed_at = datetime.now(timezone.utc)
    db.flush()
    db.expire(reading, ["cards"])
    return reading
