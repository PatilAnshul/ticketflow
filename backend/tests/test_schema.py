import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.models import User


async def test_migration_created_all_tables(db):
    tables = set((await db.scalars(text("SELECT tablename FROM pg_tables WHERE schemaname='public'"))).all())
    assert {
        "users",
        "sessions",
        "events",
        "venues",
        "seats",
        "shows",
        "show_seats",
        "holds",
        "hold_seats",
        "bookings",
        "booking_seats",
        "payments",
    } <= tables
    index = await db.scalar(
        text("SELECT indexdef FROM pg_indexes WHERE indexname='one_active_booking_per_seat'")
    )
    assert "UNIQUE" in index and "released_at IS NULL" in index


async def test_database_rejects_unknown_role(db):
    db.add(User(email="bad@example.com", name="Bad role", password_hash="unused", role="superuser"))
    with pytest.raises(IntegrityError):
        await db.commit()
