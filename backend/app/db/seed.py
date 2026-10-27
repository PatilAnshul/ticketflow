import argparse
import asyncio
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.core.security import passwords
from app.db.session import SessionLocal, engine
from app.models import Event, Inventory, Seat, User
from app.schemas.booking import HoldIn
from app.schemas.catalog import EventIn, SeatRowIn, ShowIn, VenueIn
from app.services.catalog import create_venue, save_event, save_show
from app.services.checkout import confirm
from app.services.reservations import reserve
from app.services.generator import configure, generator_tick
from app.schemas.generator import GeneratorIn

DEMO_PASSWORD = "TicketFlow-demo-2026"
EVENTS = [
    (
        "After Hours Jazz Club",
        "Music",
        120,
        "Low lights. Warm brass. A quartet that knows when to leave a little space. Join us for an evening of jazz standards and unexpected detours. Doors open thirty minutes before the set.",
    ),
    (
        "The Sunday Laugh",
        "Comedy",
        90,
        "Four comics, one small stage and absolutely no Monday talk. Bring your friends for an easygoing evening of stand-up, fresh material and the occasional audience detour.",
    ),
    (
        "Frames of Tomorrow",
        "Cinema",
        140,
        "A one-night screening of independent short films about the worlds we might build. Stay after the credits for an open conversation with the local filmmaking community.",
    ),
    (
        "A Streetcar Named Desire",
        "Theatre",
        150,
        "An intimate staging of Tennessee Williams' classic. Expect a stripped-back set, close-up performances and an evening that stays with you. Includes a fifteen-minute interval.",
    ),
    (
        "Rooftop Sessions",
        "Music",
        110,
        "A city skyline, a soft evening breeze and three independent artists sharing songs and stories. An acoustic night for anyone who likes their music a little closer to home.",
    ),
    (
        "Courtside Saturday",
        "Sports",
        120,
        "Local teams. Loud supporters. A proper Saturday game. Grab a courtside seat for the community basketball showcase, with a skills contest during the break.",
    ),
]


async def seed():
    async with SessionLocal.begin() as db:
        if await db.scalar(select(User.id).where(User.email == "admin@ticketflow.dev")):
            print("Demo account already exists; seed skipped to preserve existing data.")
            return
        admin = User(
            email="admin@ticketflow.dev",
            name="Anshul",
            role="admin",
            password_hash=passwords.hash(DEMO_PASSWORD),
        )
        customer = User(email="demo@ticketflow.dev", name="Sam", password_hash=passwords.hash(DEMO_PASSWORD))
        db.add_all([admin, customer])
        await db.flush()
        admin_id, customer_id = admin.id, customer.id
    venues = []
    for name, city, address in [
        ("The Blue Room", "Pune", "12 Park Road, Koregaon Park"),
        ("Studio Eight", "Bengaluru", "8 Residency Road"),
        ("The Foundry", "Mumbai", "24 Mill Lane, Lower Parel"),
    ]:
        async with SessionLocal() as db:
            venue = await create_venue(
                db,
                VenueIn(
                    name=name,
                    city=city,
                    address=address,
                    rows=[
                        SeatRowIn(label=label, count=10, section="Premium" if label in "AB" else "Standard")
                        for label in "ABCDEF"
                    ],
                ),
            )
            venues.append(venue.id)
    first_show = None
    start = (datetime.now(UTC) + timedelta(days=3)).replace(hour=13, minute=30, second=0, microsecond=0)
    for index, (title, category, duration, description) in enumerate(EVENTS):
        async with SessionLocal() as db:
            event = await save_event(
                db,
                EventIn(title=title, category=category, duration_minutes=duration, description=description),
                admin_id,
            )
        async with SessionLocal() as db:
            show_id = await save_show(
                db,
                ShowIn(
                    event_id=event.id,
                    venue_id=venues[index % len(venues)],
                    starts_at=start + timedelta(days=index),
                    base_price=[45000, 59900, 35000, 80000, 69900, 25000][index],
                    section_prices={"Premium": [75000, 89900, 55000, 120000, 99900, 45000][index]},
                ),
            )
            if index == 0:
                first_show = show_id
    async with SessionLocal() as db:
        seat_ids = (
            await db.scalars(
                select(Inventory.id)
                .join(Seat, Seat.id == Inventory.seat_id)
                .where(Inventory.show_id == first_show, Seat.row_label == "A", Seat.number <= 2)
            )
        ).all()
    async with SessionLocal() as db:
        hold = await reserve(db, customer_id, HoldIn(show_id=first_show, seat_ids=seat_ids))
    async with SessionLocal() as db:
        await confirm(db, customer_id, hold, "demo-initial-booking", "success")
    print("Demo ready. Accounts: admin@ticketflow.dev and demo@ticketflow.dev")
    print("Demo password for both: TicketFlow-demo-2026")
    async with SessionLocal() as db:
        await configure(db, admin_id, GeneratorIn(enabled=True))
    async with SessionLocal() as db:
        await generator_tick(db)
    print("The random event schedule is on. Manage it from Dashboard > Generator.")


async def main():
    try:
        await seed()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Load local demonstration accounts and events.")
    parser.add_argument(
        "--demo", action="store_true", required=True, help="Acknowledge the use of public demo credentials."
    )
    parser.parse_args()
    asyncio.run(main())
