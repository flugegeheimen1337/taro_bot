from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def _now() -> datetime:
    return func.now()  # type: ignore[return-value]


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("free_balance >= 0", name="free_balance_nonneg"),
        CheckConstraint("paid_balance >= 0", name="paid_balance_nonneg"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    max_user_id: Mapped[int | None] = mapped_column(BigInteger, unique=True, index=True)
    first_name: Mapped[str] = mapped_column(String(255), default="")
    last_name: Mapped[str] = mapped_column(String(255), default="")
    username: Mapped[str] = mapped_column(String(255), default="")
    language_code: Mapped[str] = mapped_column(String(16), default="")
    chat_id: Mapped[int | None] = mapped_column(BigInteger)
    free_balance: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    paid_balance: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    is_dev: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    subscriptions: Mapped[list["Subscription"]] = relationship(back_populates="user")


class FreeGrantClaim(Base):
    """Фиксирует, что бесплатные расклады по MAX ID уже выданы. Переживает удаление аккаунта."""

    __tablename__ = "free_grant_claims"

    max_user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Admin(Base):
    __tablename__ = "admins"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(512))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class UserSession(Base):
    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AdminSession(Base):
    __tablename__ = "admin_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    admin_id: Mapped[int] = mapped_column(ForeignKey("admins.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Deck(Base):
    __tablename__ = "decks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True)
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text, default="")
    kind: Mapped[str] = mapped_column(String(32), default="custom")
    card_back_path: Mapped[str] = mapped_column(String(512), default="")
    allow_reversed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    cards: Mapped[list["Card"]] = relationship(back_populates="deck")


class Card(Base):
    __tablename__ = "cards"
    __table_args__ = (UniqueConstraint("deck_id", "slug", name="uq_cards_deck_slug"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    deck_id: Mapped[int] = mapped_column(ForeignKey("decks.id", ondelete="CASCADE"), index=True)
    slug: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(255))
    number: Mapped[int] = mapped_column(Integer, default=0)
    image_path: Mapped[str] = mapped_column(String(512), default="")
    short_description: Mapped[str] = mapped_column(Text, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    deck: Mapped[Deck] = relationship(back_populates="cards")
    interpretations: Mapped[list["CardInterpretation"]] = relationship(
        back_populates="card", cascade="all, delete-orphan"
    )


class CardInterpretation(Base):
    __tablename__ = "card_interpretations"
    __table_args__ = (UniqueConstraint("card_id", "orientation", name="uq_card_orientation"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    card_id: Mapped[int] = mapped_column(ForeignKey("cards.id", ondelete="CASCADE"), index=True)
    orientation: Mapped[str] = mapped_column(String(16), default="upright")
    general_text: Mapped[str] = mapped_column(Text, default="")
    love_text: Mapped[str] = mapped_column(Text, default="")
    finance_text: Mapped[str] = mapped_column(Text, default="")
    career_text: Mapped[str] = mapped_column(Text, default="")
    advice_text: Mapped[str] = mapped_column(Text, default="")

    card: Mapped[Card] = relationship(back_populates="interpretations")


class SpreadType(Base):
    __tablename__ = "spread_types"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True)
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text, default="")
    image_path: Mapped[str] = mapped_column(String(512), default="")
    domain: Mapped[str] = mapped_column(String(32), default="general")
    offered_count: Mapped[int] = mapped_column(Integer, default=10, server_default="10")
    pick_count: Mapped[int] = mapped_column(Integer, default=3, server_default="3")
    credit_cost: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    positions: Mapped[list["SpreadPosition"]] = relationship(
        back_populates="spread", cascade="all, delete-orphan", order_by="SpreadPosition.index"
    )


class SpreadPosition(Base):
    __tablename__ = "spread_positions"
    __table_args__ = (UniqueConstraint("spread_type_id", "index", name="uq_spread_position_index"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    spread_type_id: Mapped[int] = mapped_column(ForeignKey("spread_types.id", ondelete="CASCADE"), index=True)
    index: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text, default="")

    spread: Mapped[SpreadType] = relationship(back_populates="positions")


class Reading(Base):
    __tablename__ = "readings"
    __table_args__ = (
        CheckConstraint("credit_cost >= 0", name="credit_cost_nonneg"),
        Index("ix_readings_user_status", "user_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    spread_type_id: Mapped[int] = mapped_column(ForeignKey("spread_types.id"), index=True)
    deck_id: Mapped[int] = mapped_column(ForeignKey("decks.id"), index=True)
    status: Mapped[str] = mapped_column(String(32), default="selecting")
    offered_count: Mapped[int] = mapped_column(Integer)
    pick_count: Mapped[int] = mapped_column(Integer)
    credit_cost: Mapped[int] = mapped_column(Integer, default=1)
    selected_slots: Mapped[list[int]] = mapped_column(JSON, default=list)
    summary_text: Mapped[str] = mapped_column(Text, default="")
    disclaimer_snapshot: Mapped[str] = mapped_column(Text, default="")
    charged: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    charge_source: Mapped[str] = mapped_column(String(32), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    candidates: Mapped[list["ReadingCandidate"]] = relationship(
        back_populates="reading", cascade="all, delete-orphan"
    )
    cards: Mapped[list["ReadingCard"]] = relationship(
        back_populates="reading", cascade="all, delete-orphan", order_by="ReadingCard.pick_order"
    )


class ReadingCandidate(Base):
    __tablename__ = "reading_candidates"
    __table_args__ = (
        UniqueConstraint("reading_id", "slot_index", name="uq_candidate_slot"),
        UniqueConstraint("reading_id", "card_id", name="uq_candidate_card"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reading_id: Mapped[int] = mapped_column(ForeignKey("readings.id", ondelete="CASCADE"), index=True)
    slot_index: Mapped[int] = mapped_column(Integer)
    card_id: Mapped[int] = mapped_column(ForeignKey("cards.id"))
    is_reversed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    reading: Mapped[Reading] = relationship(back_populates="candidates")
    card: Mapped[Card] = relationship()


class ReadingCard(Base):
    __tablename__ = "reading_cards"
    __table_args__ = (UniqueConstraint("reading_id", "pick_order", name="uq_reading_pick"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reading_id: Mapped[int] = mapped_column(ForeignKey("readings.id", ondelete="CASCADE"), index=True)
    pick_order: Mapped[int] = mapped_column(Integer)
    slot_index: Mapped[int] = mapped_column(Integer)
    card_id: Mapped[int] = mapped_column(ForeignKey("cards.id"))
    position_title: Mapped[str] = mapped_column(String(255), default="")
    is_reversed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    name_snapshot: Mapped[str] = mapped_column(String(255), default="")
    image_snapshot: Mapped[str] = mapped_column(String(512), default="")
    interpretation_snapshot: Mapped[str] = mapped_column(Text, default="")

    reading: Mapped[Reading] = relationship(back_populates="cards")


class WalletTransaction(Base):
    __tablename__ = "wallet_transactions"
    __table_args__ = (UniqueConstraint("idempotency_key", name="uq_wallet_idempotency"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(32))
    free_delta: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    paid_delta: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    subscription_id: Mapped[int | None] = mapped_column(ForeignKey("subscriptions.id"))
    reading_id: Mapped[int | None] = mapped_column(ForeignKey("readings.id", ondelete="SET NULL"))
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"))
    note: Mapped[str] = mapped_column(Text, default="")
    idempotency_key: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (CheckConstraint("price_kopecks >= 0", name="price_nonneg"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True)
    kind: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text, default="")
    price_kopecks: Mapped[int] = mapped_column(Integer)
    readings_count: Mapped[int | None] = mapped_column(Integer)
    duration_days: Mapped[int | None] = mapped_column(Integer)
    is_unlimited: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id"))
    amount_kopecks: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="RUB")
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    product_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    payment: Mapped["Payment | None"] = relationship(back_populates="order")


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (UniqueConstraint("provider", "provider_payment_id", name="uq_provider_payment"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), unique=True)
    provider: Mapped[str] = mapped_column(String(32))
    provider_payment_id: Mapped[str] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(String(32), default="pending")
    amount_kopecks: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="RUB")
    confirmation_url: Mapped[str] = mapped_column(Text, default="")
    npd_status: Mapped[str] = mapped_column(String(32), default="pending_manual")
    npd_receipt_url: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    order: Mapped[Order] = relationship(back_populates="payment")


class PaymentEvent(Base):
    __tablename__ = "payment_events"
    __table_args__ = (UniqueConstraint("provider", "event_key", name="uq_payment_event"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    provider: Mapped[str] = mapped_column(String(32))
    event_key: Mapped[str] = mapped_column(String(160))
    event_type: Mapped[str] = mapped_column(String(64))
    payment_id: Mapped[int | None] = mapped_column(ForeignKey("payments.id"))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Subscription(Base):
    __tablename__ = "subscriptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id"))
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"), unique=True)
    title: Mapped[str] = mapped_column(String(255), default="")
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    readings_total: Mapped[int | None] = mapped_column(Integer)
    readings_remaining: Mapped[int | None] = mapped_column(Integer)
    is_unlimited: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    status: Mapped[str] = mapped_column(String(32), default="active", index=True)
    expiry_notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="subscriptions")


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class AdminAuditLog(Base):
    __tablename__ = "admin_audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    admin_id: Mapped[int | None] = mapped_column(ForeignKey("admins.id"))
    action: Mapped[str] = mapped_column(String(64))
    entity: Mapped[str] = mapped_column(String(64), default="")
    entity_id: Mapped[str] = mapped_column(String(64), default="")
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    ip: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
