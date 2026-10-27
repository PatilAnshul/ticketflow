import secrets
from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models import Event, GeneratorSettings, Inventory, Seat, Show, Venue
from app.schemas.generator import GeneratorIn

TEMPLATES = [
    (
        "Music",
        60,
        45000,
        ["The Midnight Set", "Small Room Sessions", "Jazz in the City"],
        "A local pop-up set with warm acoustics, new songs and a little room for improvisation.",
    ),
    (
        "Comedy",
        45,
        35000,
        ["Off the Cuff", "The Laugh Break", "One More Punchline"],
        "An intimate stand-up evening with local comics trying fresh material and sharing good stories.",
    ),
    (
        "Cinema",
        90,
        30000,
        ["Short Film Social", "The Late Screening", "Stories on Screen"],
        "Independent short films followed by a relaxed conversation about the stories behind the screen.",
    ),
    (
        "Theatre",
        60,
        55000,
        ["Stories After Dark", "The Little Stage", "Curtain Call"],
        "A small-stage performance bringing together new writing, live storytelling and local performers.",
    ),
    (
        "Sports",
        60,
        25000,
        ["Courtside Social", "The Weekend Match", "Game Night Live"],
        "A community sporting showcase with friendly competition and plenty of room to cheer.",
    ),
]
CITIES = ["Pune", "Mumbai", "Bengaluru", "Hyderabad", "Delhi", "Chennai"]


async def lock_settings(db: AsyncSession, *, skip_locked=False):
    await db.execute(insert(GeneratorSettings).values(id=1).on_conflict_do_nothing(index_elements=["id"]))
    return await db.scalar(
        select(GeneratorSettings).where(GeneratorSettings.id == 1).with_for_update(skip_locked=skip_locked)
    )


async def get_generator(db: AsyncSession):
    async with db.begin():
        return await lock_settings(db)


async def configure(db: AsyncSession, user_id: UUID, data: GeneratorIn):
    async with db.begin():
        settings = await lock_settings(db)
        now = await db.scalar(select(func.clock_timestamp()))
        for key, value in data.model_dump().items():
            setattr(settings, key, value)
        settings.updated_by = user_id
        settings.next_run_at = now if data.enabled else None
        return settings


async def create_random_event(db: AsyncSession, user_id: UUID, settings: GeneratorSettings, now):
    count = await db.scalar(
        select(func.count())
        .select_from(Event)
        .where(Event.is_generated.is_(True), Event.published.is_(True), Event.expires_at > now)
    )
    if count >= settings.max_upcoming:
        return None
    city = secrets.choice(CITIES)
    category, duration, price, titles, description = secrets.choice(TEMPLATES)
    venue = await db.scalar(
        select(Venue)
        .where(Venue.is_generated.is_(True), Venue.city == city)
        .order_by(Venue.id)
        .limit(1)
        .with_for_update()
    )
    if not venue:
        venue = Venue(
            name=f"Pop-up Studio · {city}", city=city, address="TicketFlow demo venue", is_generated=True
        )
        db.add(venue)
        await db.flush()
        db.add_all(
            [
                Seat(
                    venue_id=venue.id,
                    row_label=row,
                    number=number,
                    section="Premium" if row == "A" else "Standard",
                )
                for row in "ABCDE"
                for number in range(1, 9)
            ]
        )
        await db.flush()
    latest_end = await db.scalar(
        select(func.max(Show.starts_at + Event.duration_minutes * text("interval '1 minute'")))
        .select_from(Show)
        .join(Event, Event.id == Show.event_id)
        .where(Show.venue_id == venue.id, Show.status == "scheduled")
    )
    starts_at = now + timedelta(minutes=settings.lead_minutes)
    if latest_end:
        starts_at = max(starts_at, latest_end + timedelta(minutes=15))
    expires_at = starts_at + timedelta(minutes=duration)
    event = Event(
        title=f"{secrets.choice(titles)} · {city}",
        description=description,
        category=category,
        duration_minutes=duration,
        created_by=user_id,
        is_generated=True,
        expires_at=expires_at,
    )
    db.add(event)
    await db.flush()
    show = Show(event_id=event.id, venue_id=venue.id, starts_at=starts_at)
    db.add(show)
    await db.flush()
    seats = (await db.scalars(select(Seat).where(Seat.venue_id == venue.id))).all()
    db.add_all(
        [
            Inventory(
                show_id=show.id,
                venue_id=venue.id,
                seat_id=seat.id,
                price=price + 20000 if seat.section == "Premium" else price,
            )
            for seat in seats
        ]
    )
    settings.generated_count += 1
    settings.last_run_at = now
    return {"event_id": event.id, "show_id": show.id, "expires_at": expires_at}


async def generate_now(db: AsyncSession, user_id: UUID):
    async with db.begin():
        settings = await lock_settings(db)
        now = await db.scalar(select(func.clock_timestamp()))
        result = await create_random_event(db, user_id, settings, now)
        if not result:
            raise AppError(
                409,
                "generator_full",
                "The live event limit is reached. Let events expire or raise the limit.",
            )
        return result


async def generator_tick(db: AsyncSession):
    async with db.begin():
        settings = await lock_settings(db, skip_locked=True)
        if not settings or not settings.enabled or not settings.updated_by:
            return None
        now = await db.scalar(select(func.clock_timestamp()))
        if settings.next_run_at and settings.next_run_at > now:
            return None
        result = await create_random_event(db, settings.updated_by, settings, now)
        settings.next_run_at = now + timedelta(seconds=settings.interval_seconds)
        return result


async def expire_events(db: AsyncSession):
    async with db.begin():
        result = await db.execute(
            update(Event)
            .where(Event.published.is_(True), Event.expires_at <= func.clock_timestamp())
            .values(published=False)
        )
        return result.rowcount
