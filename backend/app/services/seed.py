from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog import SPREADS, demo_decks
from app.config import get_settings
from app.models import (
    Admin,
    Card,
    CardInterpretation,
    Deck,
    Product,
    Setting,
    SpreadPosition,
    SpreadType,
)
from app.security import hash_password
from app.services.content import DEFAULT_SETTINGS
from app.services.images import render_back, render_card


def _media(relative: str) -> Path:
    path = Path(get_settings().media_root) / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


RENDER_VERSION = "cyrillic-2"


def seed_database(db: Session) -> None:
    settings = get_settings()
    for key, value in DEFAULT_SETTINGS.items():
        if db.get(Setting, key) is None:
            db.add(Setting(key=key, value=value))
    if db.scalar(select(Admin).where(Admin.email == settings.admin_email)) is None:
        db.add(
            Admin(
                email=settings.admin_email.strip().lower(),
                password_hash=hash_password(settings.admin_password),
            )
        )
    if db.scalar(select(Deck.id)) is None:
        _seed_decks(db, settings.generate_card_images)
    if db.scalar(select(SpreadType.id)) is None:
        _seed_spreads(db)
    if db.scalar(select(Product.id)) is None:
        _seed_products(db)
    if settings.generate_card_images:
        _refresh_demo_images(db)
    db.flush()


def _seed_decks(db: Session, with_images: bool) -> None:
    for deck_data in demo_decks():
        back_rel = f"backs/{deck_data['slug']}.webp"
        if with_images:
            render_back(_media(back_rel), deck_data["title"])
        deck = Deck(
            slug=deck_data["slug"],
            title=deck_data["title"],
            description=deck_data["description"],
            kind=deck_data["kind"],
            card_back_path=back_rel,
            allow_reversed=False,
            is_active=True,
            sort_order=deck_data["sort_order"],
            is_demo=True,
        )
        db.add(deck)
        db.flush()
        for index, card_data in enumerate(deck_data["cards"]):
            image_rel = f"cards/{deck.slug}/{card_data['slug']}.webp"
            if with_images:
                render_card(
                    _media(image_rel),
                    card_data["name"],
                    "тестовая карта",
                    hue=(index * 17) % 180,
                )
            card = Card(
                deck_id=deck.id,
                slug=card_data["slug"],
                name=card_data["name"],
                number=card_data["number"],
                image_path=image_rel,
                short_description=card_data["texts"]["short_description"],
                is_active=True,
            )
            db.add(card)
            db.flush()
            texts = card_data["texts"]
            db.add(
                CardInterpretation(
                    card_id=card.id,
                    orientation="upright",
                    general_text=texts["general_text"],
                    love_text=texts["love_text"],
                    finance_text=texts["finance_text"],
                    career_text=texts["career_text"],
                    advice_text=texts["advice_text"],
                )
            )


def _refresh_demo_images(db: Session) -> None:
    """Перерисовывает тестовые карты один раз, когда появляется шрифт с кириллицей."""
    marker = Path(get_settings().media_root) / ".render-version"
    if marker.is_file() and marker.read_text(encoding="utf-8").strip() == RENDER_VERSION:
        return
    decks = db.scalars(select(Deck).where(Deck.is_demo.is_(True))).all()
    for deck in decks:
        if deck.card_back_path:
            render_back(_media(deck.card_back_path), deck.title)
        cards = db.scalars(select(Card).where(Card.deck_id == deck.id).order_by(Card.number, Card.id)).all()
        for index, card in enumerate(cards):
            if not card.image_path:
                continue
            render_card(_media(card.image_path), card.name, "тестовая карта", hue=(index * 17) % 180)
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(RENDER_VERSION, encoding="utf-8")


def _seed_spreads(db: Session) -> None:
    for order, (slug, title, domain, description, positions) in enumerate(SPREADS):
        spread = SpreadType(
            slug=slug,
            title=title,
            description=description,
            domain=domain,
            offered_count=10,
            pick_count=3,
            credit_cost=1,
            is_active=True,
            sort_order=order,
        )
        db.add(spread)
        db.flush()
        hints = [
            "То, что уже можно заметить.",
            "Обстоятельство, которое усиливает тему.",
            "Спокойный следующий акцент, не предсказание.",
        ]
        for index, position in enumerate(positions):
            db.add(
                SpreadPosition(
                    spread_type_id=spread.id,
                    index=index,
                    title=position,
                    description=hints[index] if index < len(hints) else "",
                )
            )


def _seed_products(db: Session) -> None:
    products = [
        ("single", "single", "1 расклад", "Один расклад, когда бесплатные уже использованы.", 9900, 1, None, False, 1),
        ("pack-5", "pack", "5 раскладов", "Небольшой запас.", 39900, 5, None, False, 2),
        ("pack-10", "pack", "10 раскладов", "Запас на несколько тем.", 69900, 10, None, False, 3),
        ("pack-20", "pack", "20 раскладов", "Большой пакет. Цену можно изменить.", 119900, 20, None, False, 4),
        ("sub-7", "subscription", "7 дней", "Подписка на неделю, 10 раскладов. Пример тарифа.", 29900, 10, 7, False, 5),
        ("sub-30", "subscription", "30 дней", "Подписка на месяц, 40 раскладов. Пример тарифа.", 79900, 40, 30, False, 6),
        ("sub-unlimited", "subscription", "30 дней безлимит", "Без ограничения числа раскладов в срок подписки.", 149900, None, 30, True, 7),
    ]
    for slug, kind, title, description, price, readings, days, unlimited, order in products:
        db.add(
            Product(
                slug=slug,
                kind=kind,
                title=title,
                description=description,
                price_kopecks=price,
                readings_count=readings,
                duration_days=days,
                is_unlimited=unlimited,
                is_active=True,
                sort_order=order,
            )
        )
