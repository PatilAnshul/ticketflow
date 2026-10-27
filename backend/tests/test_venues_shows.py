from datetime import UTC, datetime, timedelta

import pytest

from test_auth_catalog import EVENT, client, register  # noqa: F401


@pytest.fixture
async def catalog(client):
    await register(client, "admin@example.com", admin=True)
    event = (await client.post("/api/events", json=EVENT)).json()
    venue = await client.post(
        "/api/venues",
        json={
            "name": "The Blue Room",
            "city": "Pune",
            "address": "12 Park Road",
            "rows": [{"label": "A", "count": 4, "section": "Premium"}, {"label": "B", "count": 4}],
        },
    )
    assert venue.status_code == 201, venue.text
    data = {
        "event_id": event["id"],
        "venue_id": venue.json()["id"],
        "starts_at": (datetime.now(UTC) + timedelta(days=3)).isoformat(),
        "base_price": 50000,
        "section_prices": {"Premium": 80000},
    }
    response = await client.post("/api/shows", json=data)
    assert response.status_code == 201, response.text
    show = response.json()
    seats = (await client.get(f"/api/shows/{show['id']}/seats")).json()
    return {"event": event, "venue": venue.json(), "show": show, "seats": seats, "show_data": data}


async def test_seats_prices_and_discovery(client, catalog):
    seats = catalog["seats"]
    assert len(seats) == 8
    assert all(seat["status"] == "available" for seat in seats)
    assert seats[0]["price"] == 80000 and seats[-1]["price"] == 50000
    assert catalog["show"]["available_seats"] == 8
    page = (await client.get(f"/api/events?venue_id={catalog['venue']['id']}")).json()
    assert page["total"] == 1 and page["items"][0]["min_price"] == 50000
    day = catalog["show_data"]["starts_at"][:10]
    assert (await client.get(f"/api/events?day={day}")).json()["total"] == 1
    assert (await client.get("/api/events?day=2000-01-01")).json()["total"] == 0


async def test_schedule_conflict_layout_protection_and_updates(client, catalog):
    assert (await client.post("/api/shows", json=catalog["show_data"])).status_code == 409
    assert (
        await client.put(
            f"/api/venues/{catalog['venue']['id']}/layout", json={"rows": [{"label": "C", "count": 2}]}
        )
    ).status_code == 409
    show_id = catalog["show"]["id"]
    assert (
        await client.put(
            f"/api/shows/{show_id}",
            json={**catalog["show_data"], "starts_at": (datetime.now(UTC) + timedelta(days=4)).isoformat()},
        )
    ).status_code == 200
    assert (await client.post(f"/api/shows/{show_id}/cancel")).status_code == 204
    assert (await client.get(f"/api/shows/{show_id}")).json()["status"] == "cancelled"


async def test_show_seats_are_independent(client, catalog):
    second = await client.post(
        "/api/shows",
        json={
            **catalog["show_data"],
            "starts_at": (datetime.now(UTC) + timedelta(days=5)).isoformat(),
            "base_price": 10000,
            "section_prices": {},
        },
    )
    assert second.status_code == 201, second.text
    seats = (await client.get(f"/api/shows/{second.json()['id']}/seats")).json()
    assert {seat["id"] for seat in seats}.isdisjoint({seat["id"] for seat in catalog["seats"]})
    assert seats[0]["price"] == 10000
