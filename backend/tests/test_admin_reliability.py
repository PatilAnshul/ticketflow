import asyncio
import uuid
from datetime import UTC, datetime, timedelta

from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.db.session import SessionLocal
from app.main import app
from app.models import Booking, BookingSeat, Hold, Inventory, Payment
from test_auth_catalog import EVENT, client, register  # noqa: F401
from test_checkout import make_hold, pay
from test_reservations import contender, customer_ids
from test_venues_shows import catalog  # noqa: F401


async def test_analytics_counts_refunds_and_failed_attempts_once(client, catalog):
    hold = await make_hold(client, catalog)
    assert (await pay(client, hold, "failed-admin-test", "failed")).status_code == 200
    booked = (await pay(client, hold, "success-admin-test")).json()
    await pay(client, hold, "success-admin-test")
    stats = (await client.get("/api/admin/analytics")).json()
    assert stats["total_events"] == 1 and stats["total_shows"] == 1
    assert stats["tickets_booked"] == 2
    assert stats["gross_revenue"] == stats["net_revenue"] == 160000
    assert stats["occupancy"][0]["booked"] == 2
    assert stats["occupancy"][0]["available"] == 6
    assert (await client.get("/api/admin/bookings")).json()["total"] == 1
    await client.post(f"/api/bookings/{booked['booking_id']}/cancel")
    stats = (await client.get("/api/admin/analytics")).json()
    assert stats["gross_revenue"] == stats["refunds"] == 160000
    assert stats["net_revenue"] == stats["tickets_booked"] == 0
    assert stats["occupancy"][0]["available"] == 8


async def test_customer_cannot_read_admin_data_or_another_booking(client, catalog):
    hold = await make_hold(client, catalog)
    booking = (await pay(client, hold)).json()["booking_id"]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as other:
        await register(other, "another@example.com")
        assert (await other.get("/api/admin/analytics")).status_code == 403
        assert (await other.get("/api/admin/bookings")).status_code == 403
        assert (await other.get("/api/admin/shows")).status_code == 403
        assert (await other.get(f"/api/bookings/{booking}")).status_code == 404
        assert (await other.post(f"/api/bookings/{booking}/cancel")).status_code == 404
        assert (await pay(other, hold, "stolen-checkout-key")).status_code == 404


async def test_active_seat_unique_index_rejects_duplicate_record(client, catalog):
    hold = await make_hold(client, catalog)
    await pay(client, hold)
    async with SessionLocal() as db:
        original = await db.scalar(select(BookingSeat).limit(1))
        owner = await db.get(Booking, original.booking_id)
        second_hold = Hold(
            user_id=owner.user_id,
            show_id=owner.show_id,
            status="confirmed",
            expires_at=datetime.now(UTC) + timedelta(minutes=5),
            total_amount=original.price,
        )
        db.add(second_hold)
        await db.flush()
        second_booking = Booking(
            user_id=owner.user_id,
            show_id=owner.show_id,
            hold_id=second_hold.id,
            reference="TF-DIRECT-CONFLICT",
            total_amount=original.price,
        )
        db.add(second_booking)
        await db.flush()
        # Bypass the service and try to sell the same seat to another booking.
        db.add(
            BookingSeat(
                booking_id=second_booking.id,
                inventory_id=original.inventory_id,
                show_id=original.show_id,
                price=original.price,
            )
        )
        try:
            await db.flush()
            raise AssertionError("PostgreSQL accepted a duplicate active booking seat")
        except IntegrityError as error:
            assert "one_active_booking_per_seat" in str(error)
            await db.rollback()


async def test_expiration_uses_clock_after_waiting_for_seat_lock(catalog):
    first, second = await customer_ids(2)
    show_id = uuid.UUID(catalog["show"]["id"])
    seat_id = uuid.UUID(catalog["seats"][0]["id"])
    old = await contender(first, show_id, [seat_id])
    async with SessionLocal() as blocker:
        async with blocker.begin():
            await blocker.scalar(select(Inventory).where(Inventory.id == seat_id).with_for_update())
            pending = asyncio.create_task(contender(second, show_id, [seat_id]))
            await asyncio.sleep(0.1)
            assert not pending.done()
            await blocker.execute(
                update(Hold).where(Hold.id == old).values(expires_at=func.clock_timestamp())
            )
    assert await pending


async def test_opposite_seat_order_has_one_winner_and_no_deadlock(catalog):
    first, second = await customer_ids(2)
    show = uuid.UUID(catalog["show"]["id"])
    seats = [uuid.UUID(s["id"]) for s in catalog["seats"][:2]]
    result = await asyncio.wait_for(
        asyncio.gather(contender(first, show, seats), contender(second, show, list(reversed(seats)))),
        timeout=5,
    )
    assert sum(bool(hold) for hold in result) == 1


async def test_idempotency_key_cannot_move_between_holds(client, catalog):
    first = await make_hold(client, catalog)
    await pay(client, first, "same-key-other-hold", "failed")
    second = (
        await client.post(
            "/api/holds", json={"show_id": catalog["show"]["id"], "seat_ids": [catalog["seats"][3]["id"]]}
        )
    ).json()["id"]
    assert (await pay(client, second, "same-key-other-hold", "failed")).status_code == 409
    async with SessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(Payment)) == 1


async def test_history_filtering_and_hidden_show_management(client, catalog):
    hold = await make_hold(client, catalog)
    booking = (await pay(client, hold)).json()["booking_id"]
    assert (await client.get("/api/bookings?period=upcoming")).json()["total"] == 1
    await client.post(f"/api/bookings/{booking}/cancel")
    assert (await client.get("/api/bookings?period=upcoming")).json()["total"] == 0
    assert (await client.get("/api/bookings?period=past")).json()["total"] == 1
    await client.put(f"/api/events/{catalog['event']['id']}", json={**EVENT, "published": False})
    assert len((await client.get("/api/admin/shows")).json()) == 1
    assert (await client.get(f"/api/shows/{catalog['show']['id']}")).status_code == 200
