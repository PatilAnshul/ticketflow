import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, update

from app.core.errors import AppError
from app.db.session import SessionLocal
from app.models import Hold, HoldSeat, Inventory, User
from app.schemas.booking import HoldIn
from app.services.reservations import expire_holds, reserve
from test_auth_catalog import client  # noqa: F401
from test_venues_shows import catalog  # noqa: F401


async def contender(user_id, show_id, seat_ids):
    async with SessionLocal() as session:
        try:
            return await reserve(session, user_id, HoldIn(show_id=show_id, seat_ids=seat_ids))
        except AppError as error:
            assert error.status == 409
            return None


async def customer_ids(count):
    async with SessionLocal.begin() as session:
        users = [
            User(email=f"racer{i}@example.com", name=f"Racer {i}", password_hash="unused")
            for i in range(count)
        ]
        session.add_all(users)
        await session.flush()
        return [user.id for user in users]


async def test_twelve_customers_race_for_one_seat(catalog):
    users = await customer_ids(12)
    show_id = uuid.UUID(catalog["show"]["id"])
    seat_id = uuid.UUID(catalog["seats"][0]["id"])
    ready = asyncio.Event()

    async def attempt(user):
        await ready.wait()
        return await contender(user, show_id, [seat_id])

    tasks = [asyncio.create_task(attempt(user)) for user in users]
    ready.set()
    results = await asyncio.gather(*tasks)
    winners = [result for result in results if result]
    assert len(winners) == 1
    async with SessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(Hold)) == 1
        assert (await db.get(Inventory, seat_id)).hold_id == winners[0]
        assert await db.scalar(select(func.count()).select_from(HoldSeat)) == 1


async def test_multi_seat_request_is_all_or_nothing(catalog):
    first, second = await customer_ids(2)
    show_id = uuid.UUID(catalog["show"]["id"])
    seats = [uuid.UUID(seat["id"]) for seat in catalog["seats"][:2]]
    assert await contender(first, show_id, [seats[0]])
    assert await contender(second, show_id, seats) is None
    async with SessionLocal() as db:
        assert (await db.get(Inventory, seats[1])).hold_id is None


async def test_expiry_allows_reuse_before_cleanup(catalog):
    first, second = await customer_ids(2)
    show_id = uuid.UUID(catalog["show"]["id"])
    seat_id = uuid.UUID(catalog["seats"][0]["id"])
    old = await contender(first, show_id, [seat_id])
    async with SessionLocal.begin() as db:
        await db.execute(
            update(Hold).where(Hold.id == old).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
    new = await contender(second, show_id, [seat_id])
    assert new and new != old
    async with SessionLocal() as db:
        assert await expire_holds(db) == 1
        assert await expire_holds(db) == 0
        assert (await db.get(Inventory, seat_id)).hold_id == new


async def test_hold_api_ownership_validation_and_availability(client, catalog):
    show_id, seat_id = catalog["show"]["id"], catalog["seats"][0]["id"]
    duplicate = await client.post("/api/holds", json={"show_id": show_id, "seat_ids": [seat_id, seat_id]})
    assert duplicate.status_code == 422
    response = await client.post("/api/holds", json={"show_id": show_id, "seat_ids": [seat_id]})
    assert response.status_code == 201, response.text
    assert response.json()["total_amount"] == 80000
    assert (await client.get(f"/api/shows/{show_id}/seats")).json()[0]["status"] == "held"
    assert (await client.post(f"/api/shows/{show_id}/cancel")).status_code == 409
    async with SessionLocal.begin() as db:
        await db.execute(update(Hold).values(user_id=(await customer_ids(1))[0]))
    assert (await client.get(f"/api/holds/{response.json()['id']}")).status_code == 404


async def test_wrong_show_seat_leaves_no_hold(client, catalog):
    response = await client.post(
        "/api/holds", json={"show_id": catalog["show"]["id"], "seat_ids": [str(uuid.uuid4())]}
    )
    assert response.status_code == 422
    async with SessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(Hold)) == 0
