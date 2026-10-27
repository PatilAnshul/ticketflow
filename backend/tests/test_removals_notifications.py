import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, text, update
from test_auth_catalog import client, register  # noqa: F401
from test_checkout import make_hold, pay
from test_venues_shows import catalog  # noqa: F401

from app.core.errors import AppError
from app.db.session import SessionLocal
from app.main import app
from app.models import Booking, BookingSeat, Event, Hold, HoldSeat, Inventory, Notification, Payment, Show
from app.services.checkout import cancel, confirm
from app.services.generator import expire_events
from app.services.removals import purge_cancelled_bookings, remove_event


async def reserve_and_pay(client, catalog, indices=(0, 1)):
    hold = await client.post(
        "/api/holds",
        json={"show_id": catalog["show"]["id"], "seat_ids": [catalog["seats"][i]["id"] for i in indices]},
    )
    assert hold.status_code == 201, hold.text
    response = await pay(client, hold.json()["id"], str(uuid.uuid4()))
    assert response.status_code == 200, response.text
    return hold.json()["id"], response.json()["booking_id"]


async def assert_event_graph_empty():
    async with SessionLocal() as db:
        for model in (Event, Show, Inventory, Hold, HoldSeat, Booking, BookingSeat, Payment):
            assert await db.scalar(select(func.count()).select_from(model)) == 0, model.__tablename__


async def test_admin_deletion_removes_graph_and_notifies_each_customer_once(client, catalog):
    async with (
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as customer,
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as holder,
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as outsider,
    ):
        await register(customer, "booked@example.com")
        await register(holder, "holding@example.com")
        await register(outsider, "unaffected@example.com")
        await reserve_and_pay(customer, catalog, (0, 1))
        await reserve_and_pay(customer, catalog, (2, 3))
        held = await holder.post(
            "/api/holds", json={"show_id": catalog["show"]["id"], "seat_ids": [catalog["seats"][4]["id"]]}
        )
        assert held.status_code == 201
        response = await client.delete(f"/api/events/{catalog['event']['id']}")
        assert response.status_code == 200, response.text
        assert response.json()["bookings_removed"] == 2
        assert response.json()["notified_customers"] == 2
        await assert_event_graph_empty()
        customer_notices = (await customer.get("/api/notifications")).json()
        assert customer_notices["total"] == customer_notices["unread_count"] == 1
        notice = customer_notices["items"][0]
        assert notice["kind"] == "event_cancelled"
        assert catalog["event"]["title"] in notice["message"]
        assert "contact the admin for more information" in notice["message"]
        assert "Sorry for the inconvenience" in notice["message"]
        assert (await holder.get("/api/notifications")).json()["total"] == 1
        assert (await outsider.get("/api/notifications")).json()["total"] == 0
        assert (await holder.patch(f"/api/notifications/{notice['id']}/read")).status_code == 404
        assert (await customer.patch(f"/api/notifications/{notice['id']}/read")).status_code == 204
        assert (await customer.get("/api/notifications")).json()["unread_count"] == 0
        assert (await customer.post("/api/notifications/read-all")).status_code == 204


async def test_booking_cancel_erases_its_records_and_keeps_other_customer_seats(client, catalog):
    old_hold, booking = await reserve_and_pay(client, catalog)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as other:
        await register(other, "another-buyer@example.com")
        _, other_booking = await reserve_and_pay(other, catalog, (2, 3))
        cancelled = await client.post(f"/api/bookings/{booking}/cancel")
        assert cancelled.status_code == 200
        assert cancelled.json()["refund_amount"] == 160000
        assert (await client.get(f"/api/bookings/{booking}")).status_code == 404
        assert (await pay(client, old_hold, "retry-after-removal")).status_code == 404
        assert (await other.get(f"/api/bookings/{other_booking}")).status_code == 200
        async with SessionLocal() as db:
            assert await db.get(Hold, uuid.UUID(old_hold)) is None
            assert await db.get(Booking, uuid.UUID(booking)) is None
            assert (
                await db.scalar(
                    select(func.count()).select_from(Payment).where(Payment.hold_id == uuid.UUID(old_hold))
                )
                == 0
            )
            assert (
                await db.scalar(
                    select(func.count()).select_from(HoldSeat).where(HoldSeat.hold_id == uuid.UUID(old_hold))
                )
                == 0
            )
        seats = (await client.get(f"/api/shows/{catalog['show']['id']}/seats")).json()
        assert seats[0]["status"] == seats[1]["status"] == "available"
        assert seats[2]["status"] == seats[3]["status"] == "booked"


async def test_expiry_uses_last_show_end_when_no_explicit_date(client, catalog):
    second_data = {**catalog["show_data"], "starts_at": (datetime.now(UTC) + timedelta(days=5)).isoformat()}
    second = await client.post("/api/shows", json=second_data)
    assert second.status_code == 201
    async with SessionLocal.begin() as db:
        await db.execute(
            update(Show)
            .where(Show.id == uuid.UUID(catalog["show"]["id"]))
            .values(starts_at=datetime.now(UTC) - timedelta(days=2))
        )
    async with SessionLocal() as db:
        assert await expire_events(db) == 0
    assert (await client.get("/api/events")).json()["total"] == 1
    async with SessionLocal.begin() as db:
        await db.execute(
            update(Show)
            .where(Show.id == uuid.UUID(second.json()["id"]))
            .values(starts_at=datetime.now(UTC) - timedelta(days=1))
        )
    assert (await client.get("/api/events")).json()["total"] == 0
    async with SessionLocal() as db:
        assert await expire_events(db) == 1
    await assert_event_graph_empty()


async def test_two_expiry_workers_send_one_notice_and_delete_once(client, catalog):
    await reserve_and_pay(client, catalog)
    async with SessionLocal.begin() as db:
        await db.execute(update(Event).values(expires_at=func.clock_timestamp()))

    async def worker():
        async with SessionLocal() as db:
            return await expire_events(db)

    results = await asyncio.wait_for(asyncio.gather(worker(), worker()), timeout=8)
    assert sum(results) == 1
    await assert_event_graph_empty()
    assert (await client.get("/api/notifications")).json()["total"] == 1


async def test_delete_can_race_with_confirmation_without_deadlock(client, catalog):
    hold = uuid.UUID(await make_hold(client, catalog))
    user_id = uuid.UUID((await client.get("/api/auth/me")).json()["id"])

    async def checkout():
        async with SessionLocal() as db:
            try:
                return await confirm(db, user_id, hold, "confirm-delete-race", "success")
            except AppError as error:
                assert error.status in (404, 409)

    async def removal():
        async with SessionLocal() as db:
            return await remove_event(db, uuid.UUID(catalog["event"]["id"]))

    await asyncio.wait_for(asyncio.gather(checkout(), removal()), timeout=8)
    await assert_event_graph_empty()
    assert (await client.get("/api/notifications")).json()["total"] == 1


async def test_delete_can_race_with_booking_cancellation(client, catalog):
    _, booking = await reserve_and_pay(client, catalog)
    user_id = uuid.UUID((await client.get("/api/auth/me")).json()["id"])

    async def cancellation():
        async with SessionLocal() as db:
            try:
                return await cancel(db, user_id, uuid.UUID(booking))
            except AppError as error:
                assert error.status in (404, 409)

    async def removal():
        async with SessionLocal() as db:
            return await remove_event(db, uuid.UUID(catalog["event"]["id"]))

    await asyncio.wait_for(asyncio.gather(cancellation(), removal()), timeout=8)
    await assert_event_graph_empty()


async def test_failed_deletion_rolls_back_notices_and_inventory(client, catalog, monkeypatch):
    _, booking = await reserve_and_pay(client, catalog)
    async with SessionLocal() as db:
        execute = db.execute

        async def fail_payment_delete(statement, *args, **kwargs):
            if getattr(statement, "is_delete", False) and statement.table.name == "payments":
                raise RuntimeError("simulated deletion failure")
            return await execute(statement, *args, **kwargs)

        monkeypatch.setattr(db, "execute", fail_payment_delete)
        with pytest.raises(RuntimeError, match="simulated deletion failure"):
            await remove_event(db, uuid.UUID(catalog["event"]["id"]))
    async with SessionLocal() as db:
        assert await db.get(Event, uuid.UUID(catalog["event"]["id"]))
        assert await db.get(Booking, uuid.UUID(booking))
        assert await db.scalar(select(func.count()).select_from(Notification)) == 0
        assert (
            await db.scalar(
                select(func.count()).select_from(Inventory).where(Inventory.booking_id == uuid.UUID(booking))
            )
            == 2
        )


async def test_customer_cannot_delete_events_and_csrf_still_applies(client, catalog):
    event_id = catalog["event"]["id"]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as other:
        await register(other, "no-delete@example.com")
        assert (await other.delete(f"/api/events/{event_id}")).status_code == 403
        other.headers.pop("X-CSRF-Token")
        assert (await other.post("/api/notifications/read-all")).status_code == 403
    saved = client.headers.pop("X-CSRF-Token")
    assert (await client.delete(f"/api/events/{event_id}")).status_code == 403
    client.headers["X-CSRF-Token"] = saved
    assert (await client.get(f"/api/events/{event_id}")).status_code == 200


async def test_legacy_cancelled_cleanup_keeps_resold_seats(client, catalog):
    old_hold, old_booking = await reserve_and_pay(client, catalog)
    async with SessionLocal.begin() as db:
        await db.execute(
            update(Booking)
            .where(Booking.id == uuid.UUID(old_booking))
            .values(status="cancelled", refund_amount=160000, cancelled_at=func.clock_timestamp())
        )
        await db.execute(
            update(BookingSeat)
            .where(BookingSeat.booking_id == uuid.UUID(old_booking))
            .values(released_at=func.clock_timestamp())
        )
        await db.execute(
            update(Inventory).where(Inventory.booking_id == uuid.UUID(old_booking)).values(booking_id=None)
        )
    _, current_booking = await reserve_and_pay(client, catalog)
    async with SessionLocal() as db:
        assert await purge_cancelled_bookings(db) == 1
        assert await purge_cancelled_bookings(db) == 0
    async with SessionLocal() as db:
        assert await db.get(Booking, uuid.UUID(old_booking)) is None
        assert await db.get(Hold, uuid.UUID(old_hold)) is None
        assert (
            await db.scalar(
                select(func.count())
                .select_from(Inventory)
                .where(Inventory.booking_id == uuid.UUID(current_booking))
            )
            == 2
        )


async def test_delete_does_not_touch_a_different_event(client, catalog):
    from test_auth_catalog import EVENT

    second = (await client.post("/api/events", json={**EVENT, "title": "A separate event"})).json()
    result = await client.delete(f"/api/events/{catalog['event']['id']}")
    assert result.status_code == 200
    assert (await client.get(f"/api/events/{second['id']}")).status_code == 200
    assert (await client.delete(f"/api/events/{catalog['event']['id']}")).status_code == 404


async def test_event_deadline_is_checked_after_a_seat_lock_wait(client, catalog):
    from test_reservations import contender

    user = uuid.UUID((await client.get("/api/auth/me")).json()["id"])
    seat = uuid.UUID(catalog["seats"][0]["id"])
    event = uuid.UUID(catalog["event"]["id"])
    show = uuid.UUID(catalog["show"]["id"])
    async with SessionLocal.begin() as db:
        await db.execute(
            update(Event)
            .where(Event.id == event)
            .values(expires_at=datetime.now(UTC) + timedelta(minutes=10))
        )
    pending = None
    try:
        async with SessionLocal() as blocker:
            async with blocker.begin():
                await blocker.scalar(select(Inventory).where(Inventory.id == seat).with_for_update())
                pending = asyncio.create_task(contender(user, show, [seat]))
                waiting = False
                for _ in range(40):
                    await blocker.execute(select(func.pg_stat_clear_snapshot()))
                    waiting = bool(
                        await blocker.scalar(
                            text(
                                "SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() "
                                "AND wait_event_type='Lock' AND query LIKE '%show_seats%'"
                            )
                        )
                    )
                    if waiting:
                        break
                    await asyncio.sleep(0.05)
                assert waiting and not pending.done()
                await blocker.execute(
                    update(Event).where(Event.id == event).values(expires_at=func.clock_timestamp())
                )
        assert await asyncio.wait_for(pending, timeout=5) is None
        async with SessionLocal() as db:
            assert await db.scalar(select(func.count()).select_from(Hold)) == 0
    finally:
        if pending is not None:
            if not pending.done():
                pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)


async def test_checkout_rejects_a_hold_after_the_event_expires(client, catalog):
    hold = await make_hold(client, catalog)
    async with SessionLocal.begin() as db:
        await db.execute(update(Event).values(expires_at=func.clock_timestamp()))
    response = await pay(client, hold, "checkout-after-event-expiry")
    assert response.status_code == 409
    async with SessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(Booking)) == 0
        assert await db.scalar(select(func.count()).select_from(Payment)) == 0


async def test_admin_customer_is_notified_when_deleting_own_booked_event(client, catalog):
    account = (await client.get("/api/auth/me")).json()
    assert account["role"] == "admin"
    await reserve_and_pay(client, catalog, (0, 1))
    await reserve_and_pay(client, catalog, (2, 3))
    deleted = await client.delete(f"/api/events/{catalog['event']['id']}")
    assert deleted.status_code == 200
    assert deleted.json()["notified_customers"] == 1
    notices = (await client.get("/api/notifications")).json()
    assert notices["total"] == notices["unread_count"] == 1
    assert notices["items"][0]["kind"] == "event_cancelled"
    assert catalog["event"]["title"] in notices["items"][0]["message"]
    assert (await client.get("/api/auth/me")).json()["role"] == "admin"


async def test_admin_customer_is_notified_when_another_admin_deletes_event(client, catalog):
    await reserve_and_pay(client, catalog)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as operator:
        await register(operator, "second-admin@example.com", admin=True)
        deleted = await operator.delete(f"/api/events/{catalog['event']['id']}")
        assert deleted.status_code == 200
        assert deleted.json()["notified_customers"] == 1
        assert (await operator.get("/api/notifications")).json()["total"] == 0
    notice = (await client.get("/api/notifications")).json()
    assert notice["unread_count"] == 1
    assert "contact the admin" in notice["items"][0]["message"]


async def test_unread_filter_finds_older_notice_when_latest_is_read(client, catalog):
    user = uuid.UUID((await client.get("/api/auth/me")).json()["id"])
    async with SessionLocal.begin() as db:
        older = Notification(
            user_id=user,
            kind="event_cancelled",
            title="Unread cancellation",
            message="A booking was affected.",
            created_at=datetime.now(UTC) - timedelta(minutes=5),
        )
        newer = Notification(
            user_id=user,
            kind="event_expired",
            title="Read expiry",
            message="An event expired.",
            read_at=datetime.now(UTC),
        )
        db.add_all([older, newer])
        await db.flush()
        unread_id = str(older.id)
    filtered = (await client.get("/api/notifications?unread_only=true&page_size=1")).json()
    assert filtered["total"] == filtered["unread_count"] == 1
    assert filtered["items"][0]["id"] == unread_id
    all_notices = (await client.get("/api/notifications?page_size=1")).json()
    assert all_notices["total"] == 2 and all_notices["items"][0]["read_at"] is not None
