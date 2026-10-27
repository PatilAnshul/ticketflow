import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class Identity:
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class User(Identity, Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('customer', 'admin')", name="user_role"),)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16), default="customer", server_default="customer")


class Session(Identity, Base):
    __tablename__ = "sessions"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    csrf_token: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class Venue(Identity, Base):
    __tablename__ = "venues"
    name: Mapped[str] = mapped_column(String(120))
    city: Mapped[str] = mapped_column(String(80), index=True)
    address: Mapped[str] = mapped_column(String(300))
    is_generated: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))


class Seat(Identity, Base):
    __tablename__ = "seats"
    __table_args__ = (
        UniqueConstraint("venue_id", "row_label", "number", name="seat_position"),
        UniqueConstraint("id", "venue_id", name="seat_venue"),
        CheckConstraint("number > 0", name="seat_positive_number"),
    )
    venue_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("venues.id"), index=True)
    row_label: Mapped[str] = mapped_column(String(4))
    number: Mapped[int] = mapped_column(Integer)
    section: Mapped[str] = mapped_column(String(40), default="Standard")


class Event(Identity, Base):
    __tablename__ = "events"
    __table_args__ = (CheckConstraint("duration_minutes > 0", name="event_duration"),)
    title: Mapped[str] = mapped_column(String(160), index=True)
    description: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(30), index=True)
    duration_minutes: Mapped[int] = mapped_column(Integer)
    image_url: Mapped[str] = mapped_column(String(500), default="")
    published: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    is_generated: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), index=True
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)


class GeneratorSettings(Base):
    __tablename__ = "generator_settings"
    __table_args__ = (
        CheckConstraint("id = 1", name="generator_singleton"),
        CheckConstraint("interval_seconds BETWEEN 30 AND 86400", name="generator_interval"),
        CheckConstraint("lead_minutes BETWEEN 1 AND 10080", name="generator_lead"),
        CheckConstraint("max_upcoming BETWEEN 1 AND 50", name="generator_capacity"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    interval_seconds: Mapped[int] = mapped_column(Integer, default=300, server_default="300")
    lead_minutes: Mapped[int] = mapped_column(Integer, default=60, server_default="60")
    max_upcoming: Mapped[int] = mapped_column(Integer, default=12, server_default="12")
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    generated_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))


class Show(Identity, Base):
    __tablename__ = "shows"
    __table_args__ = (
        UniqueConstraint("id", "venue_id", name="show_venue"),
        UniqueConstraint("venue_id", "starts_at", name="show_venue_start"),
        CheckConstraint("status IN ('scheduled', 'cancelled')", name="show_status"),
    )
    event_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("events.id"), index=True)
    venue_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("venues.id"), index=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    status: Mapped[str] = mapped_column(String(16), default="scheduled", server_default="scheduled")


class Hold(Identity, Base):
    __tablename__ = "holds"
    __table_args__ = (
        UniqueConstraint("id", "show_id", name="hold_show"),
        CheckConstraint("status IN ('active', 'expired', 'confirmed')", name="hold_status"),
        CheckConstraint("total_amount >= 0", name="hold_amount"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    show_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("shows.id"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    status: Mapped[str] = mapped_column(String(16), default="active", server_default="active")
    total_amount: Mapped[int] = mapped_column(Integer)


class Booking(Identity, Base):
    __tablename__ = "bookings"
    __table_args__ = (
        UniqueConstraint("id", "show_id", name="booking_show"),
        CheckConstraint("status IN ('confirmed', 'cancelled')", name="booking_status"),
        CheckConstraint("total_amount >= 0 AND refund_amount >= 0", name="booking_amounts"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    show_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("shows.id"), index=True)
    hold_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("holds.id"), unique=True)
    reference: Mapped[str] = mapped_column(String(24), unique=True)
    status: Mapped[str] = mapped_column(String(16), default="confirmed", server_default="confirmed")
    total_amount: Mapped[int] = mapped_column(Integer)
    refund_amount: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Inventory(Identity, Base):
    __tablename__ = "show_seats"
    __table_args__ = (
        UniqueConstraint("show_id", "seat_id", name="inventory_seat"),
        UniqueConstraint("id", "show_id", name="inventory_show"),
        ForeignKeyConstraint(["show_id", "venue_id"], ["shows.id", "shows.venue_id"]),
        ForeignKeyConstraint(["seat_id", "venue_id"], ["seats.id", "seats.venue_id"]),
        ForeignKeyConstraint(["hold_id", "show_id"], ["holds.id", "holds.show_id"]),
        ForeignKeyConstraint(["booking_id", "show_id"], ["bookings.id", "bookings.show_id"]),
        CheckConstraint("price >= 0", name="inventory_price"),
        CheckConstraint("hold_id IS NULL OR booking_id IS NULL", name="inventory_single_owner"),
    )
    show_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("shows.id"), index=True)
    seat_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("seats.id"))
    venue_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("venues.id"))
    price: Mapped[int] = mapped_column(Integer)
    hold_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    booking_id: Mapped[uuid.UUID | None] = mapped_column(index=True)


class HoldSeat(Base):
    __tablename__ = "hold_seats"
    __table_args__ = (
        ForeignKeyConstraint(["hold_id", "show_id"], ["holds.id", "holds.show_id"]),
        ForeignKeyConstraint(["inventory_id", "show_id"], ["show_seats.id", "show_seats.show_id"]),
    )
    hold_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    inventory_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    show_id: Mapped[uuid.UUID]
    price: Mapped[int] = mapped_column(Integer)


class BookingSeat(Identity, Base):
    __tablename__ = "booking_seats"
    __table_args__ = (
        ForeignKeyConstraint(["booking_id", "show_id"], ["bookings.id", "bookings.show_id"]),
        ForeignKeyConstraint(["inventory_id", "show_id"], ["show_seats.id", "show_seats.show_id"]),
        UniqueConstraint("booking_id", "inventory_id", name="booking_seat_once"),
        Index(
            "one_active_booking_per_seat",
            "inventory_id",
            unique=True,
            postgresql_where=text("released_at IS NULL"),
        ),
    )
    booking_id: Mapped[uuid.UUID] = mapped_column(index=True)
    inventory_id: Mapped[uuid.UUID] = mapped_column(index=True)
    show_id: Mapped[uuid.UUID]
    price: Mapped[int] = mapped_column(Integer)
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Payment(Identity, Base):
    __tablename__ = "payments"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="payment_idempotency"),
        CheckConstraint("outcome IN ('success', 'failed')", name="payment_outcome"),
        CheckConstraint("amount >= 0", name="payment_amount"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    hold_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("holds.id"), index=True)
    booking_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("bookings.id"))
    idempotency_key: Mapped[str] = mapped_column(String(100))
    outcome: Mapped[str] = mapped_column(String(10))
    amount: Mapped[int] = mapped_column(Integer)


class Notification(Identity, Base):
    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint("kind IN ('event_cancelled', 'event_expired')", name="notification_kind"),
        Index("notification_inbox", "user_id", "created_at"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(24))
    title: Mapped[str] = mapped_column(String(180))
    message: Mapped[str] = mapped_column(Text)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
