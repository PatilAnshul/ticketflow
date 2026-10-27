import asyncio
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update

from app.db.session import SessionLocal
from app.models import Event, GeneratorSettings, Show
from app.services.generator import expire_events, generator_tick
from test_auth_catalog import EVENT, client, register  # noqa: F401
from test_checkout import pay


async def settings(client, **changes):
    response = await client.put(
        "/api/admin/generator",
        json={"enabled": True, "interval_seconds": 30, "lead_minutes": 180, "max_upcoming": 12, **changes},
    )
    assert response.status_code == 200, response.text
    return response.json()


async def generate(client):
    response = await client.post("/api/admin/generator/generate")
    assert response.status_code == 201, response.text
    return response.json()


async def tick():
    async with SessionLocal() as db:
        return await generator_tick(db)


async def test_manual_generation_creates_bookable_inventory(client):
    await register(client, admin=True)
    result = await generate(client)
    event = (await client.get(f"/api/events/{result['event_id']}")).json()
    show = (await client.get(f"/api/shows/{result['show_id']}")).json()
    seats = (await client.get(f"/api/shows/{result['show_id']}/seats")).json()
    assert event["is_generated"] and event["expires_at"] == result["expires_at"]
    assert datetime.fromisoformat(event["expires_at"]) > datetime.fromisoformat(show["starts_at"])
    assert len(seats) == 40 and all(seat["status"] == "available" for seat in seats)
    assert seats[0]["price"] > seats[-1]["price"]


async def test_expiry_hides_listing_then_erases_booking_and_sends_notice(client):
    await register(client, admin=True)
    await settings(client)
    result = await generate(client)
    seats = (await client.get(f"/api/shows/{result['show_id']}/seats")).json()
    hold = await client.post("/api/holds", json={"show_id": result["show_id"], "seat_ids": [seats[0]["id"]]})
    booking = (await pay(client, hold.json()["id"])).json()["booking_id"]
    async with SessionLocal.begin() as db:
        await db.execute(
            update(Event)
            .where(Event.id == uuid.UUID(result["event_id"]))
            .values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
    assert (await client.get("/api/events")).json()["total"] == 0
    assert (await client.get(f"/api/events/{result['event_id']}")).status_code == 404
    assert (
        await client.post("/api/holds", json={"show_id": result["show_id"], "seat_ids": [seats[1]["id"]]})
    ).status_code == 409
    async with SessionLocal() as db:
        assert await expire_events(db) == 1
        assert await expire_events(db) == 0
    assert (await client.get(f"/api/bookings/{booking}")).status_code == 404
    assert (await client.get("/api/admin/events")).json()["total"] == 0
    notices = (await client.get("/api/notifications")).json()
    assert notices["total"] == 1 and notices["items"][0]["kind"] == "event_expired"


async def test_schedule_survives_sessions_and_runs_only_when_due(client):
    await register(client, admin=True)
    await settings(client)
    assert await tick()
    assert await tick() is None
    async with SessionLocal.begin() as db:
        await db.execute(update(GeneratorSettings).values(next_run_at=func.clock_timestamp()))
    assert await tick()
    config = (await client.get("/api/admin/generator")).json()
    assert config["generated_count"] == 2 and config["next_run_at"] > config["last_run_at"]


async def test_two_workers_do_not_generate_twice_for_one_due_run(client):
    await register(client, admin=True)
    await settings(client)
    results = await asyncio.gather(tick(), tick())
    assert sum(result is not None for result in results) == 1
    assert (await client.get("/api/events")).json()["total"] == 1


async def test_capacity_reopens_after_expiry(client):
    await register(client, admin=True)
    await settings(client, max_upcoming=1)
    await generate(client)
    assert (await client.post("/api/admin/generator/generate")).status_code == 409
    assert await tick() is None
    async with SessionLocal.begin() as db:
        await db.execute(update(Event).values(expires_at=func.clock_timestamp()))
    assert await generate(client)
    assert (await client.get("/api/events")).json()["total"] == 1


async def test_generator_respects_permissions_disabled_state_and_validation(client):
    await register(client)
    assert (await client.post("/api/admin/generator/generate")).status_code == 403
    assert (await client.get("/api/admin/generator")).status_code == 403
    assert await tick() is None
    from sqlalchemy import update
    from app.models import User

    async with SessionLocal.begin() as db:
        await db.execute(update(User).values(role="admin"))
    await settings(client, enabled=False)
    assert await tick() is None
    assert (
        await client.put("/api/admin/generator", json={"enabled": True, "interval_seconds": 1})
    ).status_code == 422


async def test_same_pop_up_venue_never_overlaps(client, monkeypatch):
    await register(client, admin=True)
    monkeypatch.setattr("app.services.generator.secrets.choice", lambda items: items[0])
    first, second = await generate(client), await generate(client)
    async with SessionLocal() as db:
        show1 = await db.get(Show, uuid.UUID(first["show_id"]))
        show2 = await db.get(Show, uuid.UUID(second["show_id"]))
        event1 = await db.get(Event, show1.event_id)
        assert show1.venue_id == show2.venue_id
        assert show2.starts_at >= show1.starts_at + timedelta(minutes=event1.duration_minutes + 15)


async def test_manual_event_can_have_optional_expiration(client):
    await register(client, admin=True)
    response = await client.post(
        "/api/events", json={**EVENT, "expires_at": (datetime.now(UTC) - timedelta(minutes=1)).isoformat()}
    )
    assert response.status_code == 201
    assert not response.json()["is_generated"]
    assert (await client.get("/api/events")).json()["total"] == 0


async def test_generated_show_edit_moves_its_expiration(client):
    await register(client, admin=True)
    result = await generate(client)
    show = (await client.get(f"/api/shows/{result['show_id']}")).json()
    event = (await client.get(f"/api/events/{result['event_id']}")).json()
    starts = datetime.now(UTC) + timedelta(days=1)
    data = {
        "event_id": result["event_id"],
        "venue_id": show["venue_id"],
        "starts_at": starts.isoformat(),
        "base_price": 45000,
    }
    assert (await client.put(f"/api/shows/{show['id']}", json=data)).status_code == 200
    edited = (await client.get(f"/api/events/{event['id']}")).json()
    assert datetime.fromisoformat(edited["expires_at"]) == starts + timedelta(
        minutes=event["duration_minutes"]
    )
    assert (await client.post("/api/shows", json=data)).status_code == 409
