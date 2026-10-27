"""Exercise the seeded demo through the actual HTTP server."""
import argparse
import uuid
from urllib.parse import urlparse

import httpx


def run(base_url):
    if urlparse(base_url).hostname not in {"localhost", "127.0.0.1"}:
        raise SystemExit("The demo smoke test only runs against localhost.")
    with httpx.Client(base_url=base_url, timeout=15) as client:
        assert client.get("/api/health").json() == {"status": "ok"}
        login = client.post("/api/auth/login", json={"email": "demo@ticketflow.dev", "password": "TicketFlow-demo-2026"})
        login.raise_for_status()
        client.headers["X-CSRF-Token"] = login.json()["csrf_token"]
        event = client.get("/api/events", params={"search": "After Hours Jazz Club"}).json()["items"][0]
        show = client.get(f'/api/events/{event["id"]}/shows').json()[0]
        seats = client.get(f'/api/shows/{show["id"]}/seats').json()
        available = [seat["id"] for seat in seats if seat["status"] == "available"][:2]
        assert len(available) == 2
        hold = client.post("/api/holds", json={"show_id": show["id"], "seat_ids": available})
        hold.raise_for_status()
        path = f'/api/holds/{hold.json()["id"]}/confirm'
        headers = {"Idempotency-Key": str(uuid.uuid4())}
        payment = client.post(path, json={"outcome": "success"}, headers=headers)
        payment.raise_for_status()
        again = client.post(path, json={"outcome": "success"}, headers=headers).json()
        assert again["id"] == payment.json()["id"] and again["replayed"]
        booking = payment.json()["booking_id"]
        cancellation = client.post(f"/api/bookings/{booking}/cancel")
        cancellation.raise_for_status()
        assert "removed" in cancellation.json()["message"]
        assert client.get(f"/api/bookings/{booking}").status_code == 404
        assert cancellation.json()["refund_amount"] == hold.json()["total_amount"]
        assert client.post("/api/auth/logout").status_code == 204
    print("HTTP smoke passed: login, discovery, seats, hold, confirmation, replay, cancellation, logout.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8080")
    run(parser.parse_args().base_url)
