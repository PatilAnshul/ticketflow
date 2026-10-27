import asyncio
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update

from app.db.session import SessionLocal
from app.models import Booking, BookingSeat, Hold, Inventory, Payment, Show, User
from app.services.checkout import confirm
from test_auth_catalog import client  # noqa: F401
from test_venues_shows import catalog  # noqa: F401


async def make_hold(client, catalog):
    response = await client.post(
        "/api/holds",
        json={"show_id": catalog["show"]["id"], "seat_ids": [seat["id"] for seat in catalog["seats"][:2]]},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def pay(client, hold, key="payment-test-key", outcome="success"):
    return await client.post(
        f"/api/holds/{hold}/confirm", json={"outcome": outcome}, headers={"Idempotency-Key": key}
    )


async def test_success_replay_and_cancellation(client, catalog):
    hold = await make_hold(client, catalog)
    first = await pay(client, hold)
    assert first.status_code == 200, first.text
    payment = first.json()
    assert payment["outcome"] == "success" and not payment["replayed"]
    again = (await pay(client, hold)).json()
    assert again["id"] == payment["id"] and again["replayed"]
    booking_id = payment["booking_id"]
    details = (await client.get(f"/api/bookings/{booking_id}")).json()
    assert details["reference"].startswith("TF-") and len(details["seats"]) == 2
    assert details["total_amount"] == 160000
    assert (await client.get("/api/bookings")).json()["total"] == 1
    cancelled = await client.post(f"/api/bookings/{booking_id}/cancel")
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["refund_amount"] == 160000
    assert (await client.post(f"/api/bookings/{booking_id}/cancel")).status_code == 404
    assert (await client.get(f"/api/bookings/{booking_id}")).status_code == 404
    assert (await client.get("/api/bookings")).json()["total"] == 0
    async with SessionLocal() as db:
        for model in (Booking, BookingSeat, Hold, Payment):
            assert await db.scalar(select(func.count()).select_from(model)) == 0
    assert (await client.get(f"/api/shows/{catalog['show']['id']}/seats")).json()[0]["status"] == "available"
    new_hold = await make_hold(client, catalog)
    assert (await pay(client, new_hold, "new-payment-key")).status_code == 200
    async with SessionLocal() as db:
        assert (
            await db.scalar(
                select(func.count()).select_from(BookingSeat).where(BookingSeat.released_at.is_(None))
            )
            == 2
        )
        assert await db.scalar(select(func.count()).select_from(BookingSeat)) == 2


async def test_failed_payment_is_recorded_and_can_retry(client, catalog):
    hold = await make_hold(client, catalog)
    failure = (await pay(client, hold, outcome="failed")).json()
    assert failure["outcome"] == "failed" and failure["booking_id"] is None
    assert (await pay(client, hold, outcome="failed")).json()["replayed"]
    assert (await pay(client, hold, outcome="success")).status_code == 409
    async with SessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(Booking)) == 0
        assert await db.scalar(select(func.count()).select_from(Payment)) == 1
    assert (await pay(client, hold, "second-payment-key")).json()["outcome"] == "success"


async def test_concurrent_confirmation_key_creates_one_payment(client, catalog):
    hold = uuid.UUID(await make_hold(client, catalog))
    async with SessionLocal() as db:
        user = await db.scalar(select(User.id).where(User.email == "admin@example.com"))

    async def attempt():
        async with SessionLocal() as db:
            return await confirm(db, user, hold, "shared-checkout-key", "success")

    results = await asyncio.gather(*(attempt() for _ in range(6)))
    assert len({result["id"] for result in results}) == 1
    assert sum(not result["replayed"] for result in results) == 1
    async with SessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(Booking)) == 1
        assert await db.scalar(select(func.count()).select_from(Payment)) == 1
        assert (
            await db.scalar(
                select(func.count()).select_from(Inventory).where(Inventory.booking_id.is_not(None))
            )
            == 2
        )


async def test_expired_hold_cannot_confirm(client, catalog):
    hold = await make_hold(client, catalog)
    async with SessionLocal.begin() as db:
        await db.execute(
            update(Hold)
            .where(Hold.id == uuid.UUID(hold))
            .values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
    assert (await pay(client, hold)).status_code == 409
    async with SessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(Payment)) == 0


async def test_cancellation_cutoff(client, catalog):
    hold = await make_hold(client, catalog)
    booking_id = (await pay(client, hold)).json()["booking_id"]
    async with SessionLocal.begin() as db:
        await db.execute(
            update(Show)
            .where(Show.id == uuid.UUID(catalog["show"]["id"]))
            .values(starts_at=datetime.now(UTC) + timedelta(hours=1))
        )
    assert (await client.post(f"/api/bookings/{booking_id}/cancel")).status_code == 409
    assert not (await client.get(f"/api/bookings/{booking_id}")).json()["can_cancel"]
