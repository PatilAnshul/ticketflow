import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import update

from app.db.session import SessionLocal
from app.main import app
from app.models import User


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


async def register(client, email="customer@example.com", admin=False):
    response = await client.post(
        "/api/auth/register", json={"name": "Anshul", "email": email, "password": "a-long-test-password"}
    )
    assert response.status_code == 201, response.text
    client.headers["X-CSRF-Token"] = response.json()["csrf_token"]
    if admin:
        async with SessionLocal.begin() as db:
            await db.execute(update(User).where(User.email == email).values(role="admin"))
    return response.json()


EVENT = {
    "title": "Late night jazz",
    "description": "An evening with the quartet.",
    "category": "Music",
    "duration_minutes": 90,
}


async def test_register_session_profile_and_logout(client):
    await register(client)
    assert (
        "HttpOnly"
        in (
            await client.post(
                "/api/auth/login", json={"email": "customer@example.com", "password": "a-long-test-password"}
            )
        ).headers["set-cookie"]
    )
    me = (await client.get("/api/auth/me")).json()
    client.headers["X-CSRF-Token"] = me["csrf_token"]
    assert me["role"] == "customer"
    assert (await client.patch("/api/auth/me", json={"name": "New name"})).json()["name"] == "New name"
    assert (await client.post("/api/auth/logout")).status_code == 204
    assert (await client.get("/api/auth/me")).status_code == 401


async def test_invalid_login_duplicate_email_and_role_injection(client):
    await register(client)
    assert (
        await client.post(
            "/api/auth/register",
            json={"name": "Other", "email": "customer@example.com", "password": "another-long-password"},
        )
    ).status_code == 409
    assert (
        await client.post("/api/auth/login", json={"email": "customer@example.com", "password": "incorrect"})
    ).status_code == 401
    assert (
        await client.post(
            "/api/auth/register",
            json={
                "name": "Other",
                "email": "new@example.com",
                "password": "another-long-password",
                "role": "admin",
            },
        )
    ).status_code == 422


async def test_permissions_and_csrf(client):
    assert (await client.post("/api/events", json=EVENT)).status_code == 401
    await register(client)
    assert (await client.post("/api/events", json=EVENT)).status_code == 403
    client.headers.pop("X-CSRF-Token")
    assert (await client.patch("/api/auth/me", json={"name": "Oops"})).status_code == 403
    assert (
        await client.post(
            "/api/auth/login",
            headers={"Origin": "https://other.example"},
            json={"email": "customer@example.com", "password": "a-long-test-password"},
        )
    ).status_code == 403


async def test_create_filter_and_hide_event(client):
    await register(client, admin=True)
    event = await client.post("/api/events", json=EVENT)
    assert event.status_code == 201, event.text
    assert (await client.get("/api/events?search=jazz&category=Music")).json()["total"] == 1
    assert (await client.get("/api/events?search=football")).json()["total"] == 0
    assert (await client.get("/api/events?page=0")).status_code == 422
    event_id = event.json()["id"]
    assert (
        await client.put(f"/api/events/{event_id}", json={**EVENT, "published": False})
    ).status_code == 200
    assert (await client.get("/api/events")).json()["total"] == 0
    assert (await client.get(f"/api/events/{event_id}")).status_code == 404
    assert (await client.get("/api/admin/events")).json()["total"] == 1
