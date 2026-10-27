from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID

from sqlalchemy import and_, case, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Event, Hold, Inventory, Seat, Show, Venue
from app.schemas.catalog import EventOut


def event_expired():
    has_show = select(Show.id).where(Show.event_id == Event.id).correlate(Event).exists()
    running_or_upcoming = (
        select(Show.id)
        .where(
            Show.event_id == Event.id,
            Show.status == "scheduled",
            Show.starts_at + Event.duration_minutes * text("interval '1 minute'") > func.clock_timestamp(),
        )
        .correlate(Event)
        .exists()
    )
    return (Event.expires_at.is_not(None) & (Event.expires_at <= func.clock_timestamp())) | (
        has_show & ~running_or_upcoming
    )


def visible_event():
    return and_(Event.published.is_(True), ~event_expired())


async def list_events(
    db: AsyncSession,
    *,
    search: str = "",
    category: str | None = None,
    day: date | None = None,
    venue_id: UUID | None = None,
    page: int = 1,
    page_size: int = 12,
    include_hidden: bool = False,
):
    query = select(Event).where(~event_expired())
    if not include_hidden:
        query = query.where(visible_event())
    if search:
        query = query.where(Event.title.ilike(f"%{search}%"))
    if category:
        query = query.where(Event.category == category)
    if day or venue_id:
        shows = select(Show.id).where(Show.event_id == Event.id, Show.status == "scheduled")
        if day:
            start = datetime.combine(day, time.min, tzinfo=UTC)
            shows = shows.where(Show.starts_at >= start, Show.starts_at < start + timedelta(days=1))
        if venue_id:
            shows = shows.where(Show.venue_id == venue_id)
        query = query.where(shows.exists())
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    events = (
        await db.scalars(
            query.order_by(Event.created_at.desc(), Event.id).offset((page - 1) * page_size).limit(page_size)
        )
    ).all()
    summary = (
        await db.execute(
            select(Show.event_id, func.min(Show.starts_at), func.min(Inventory.price))
            .join(Inventory, Inventory.show_id == Show.id)
            .where(
                Show.event_id.in_([e.id for e in events]),
                Show.status == "scheduled",
                Show.starts_at > func.clock_timestamp(),
            )
            .group_by(Show.event_id)
        )
    ).all()
    by_event = {row[0]: row[1:] for row in summary}
    items = []
    for event in events:
        item = EventOut.model_validate(event)
        if event.id in by_event:
            item.next_show, item.min_price = by_event[event.id]
        items.append(item)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def seat_state():
    return case(
        (Inventory.booking_id.is_not(None), "booked"),
        (and_(Hold.status == "active", Hold.expires_at > func.clock_timestamp()), "held"),
        else_="available",
    )


async def show_summaries(
    db: AsyncSession,
    *,
    event_id: UUID | None = None,
    show_id: UUID | None = None,
    include_hidden: bool = False,
):
    query = (
        select(
            Show.id,
            Show.event_id,
            Show.venue_id,
            Show.starts_at,
            Show.status,
            Event.title.label("event_title"),
            Venue.name.label("venue_name"),
            Venue.city,
            func.min(Inventory.price).label("min_price"),
            func.count(Inventory.id).label("total_seats"),
            func.count(Inventory.id).filter(seat_state() == "available").label("available_seats"),
        )
        .join(Event, Event.id == Show.event_id)
        .join(Venue, Venue.id == Show.venue_id)
        .join(Inventory, Inventory.show_id == Show.id)
        .outerjoin(Hold, Hold.id == Inventory.hold_id)
        .group_by(Show.id, Event.title, Venue.id)
    )
    if not include_hidden:
        query = query.where(visible_event())
    if event_id:
        query = query.where(Show.event_id == event_id)
    if show_id:
        query = query.where(Show.id == show_id)
    query = (
        query.order_by(Show.starts_at.desc()).limit(100) if include_hidden else query.order_by(Show.starts_at)
    )
    return (await db.execute(query)).mappings().all()


async def seat_availability(db: AsyncSession, show_id: UUID):
    return (
        (
            await db.execute(
                select(
                    Inventory.id,
                    Seat.row_label,
                    Seat.number,
                    Seat.section,
                    Inventory.price,
                    seat_state().label("status"),
                )
                .join(Seat, Seat.id == Inventory.seat_id)
                .outerjoin(Hold, Hold.id == Inventory.hold_id)
                .where(Inventory.show_id == show_id)
                .order_by(Seat.row_label, Seat.number)
            )
        )
        .mappings()
        .all()
    )
