from datetime import timedelta
from uuid import UUID

from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, not_found
from app.models import Booking, Event, Hold, Inventory, Seat, Show, Venue
from app.schemas.catalog import EventIn, LayoutIn, ShowIn, VenueIn, VenueUpdate


async def save_event(db: AsyncSession, data: EventIn, user_id: UUID, event_id: UUID | None = None):
    async with db.begin():
        event = await db.get(Event, event_id, with_for_update=True) if event_id else Event(created_by=user_id)
        if not event:
            raise not_found("Event")
        if event_id and event.duration_minutes != data.duration_minutes:
            if await db.scalar(select(Show.id).where(Show.event_id == event_id).limit(1)):
                raise AppError(409, "scheduled_duration", "Duration cannot change after shows are scheduled.")
        for key, value in data.model_dump().items():
            if key == "expires_at" and event.is_generated:
                continue
            setattr(event, key, str(value) if key == "image_url" else value)
        db.add(event)
        await db.flush()
        return event


def layout_seats(venue_id, layout):
    return [
        Seat(venue_id=venue_id, row_label=row.label, number=number, section=row.section)
        for row in layout.rows
        for number in range(1, row.count + 1)
    ]


async def create_venue(db: AsyncSession, data: VenueIn):
    async with db.begin():
        venue = Venue(**data.model_dump(exclude={"rows"}))
        db.add(venue)
        await db.flush()
        db.add_all(layout_seats(venue.id, data))
        return venue


async def update_venue(db: AsyncSession, venue_id: UUID, data: VenueUpdate | LayoutIn):
    async with db.begin():
        venue = await db.get(Venue, venue_id, with_for_update=True)
        if not venue:
            raise not_found("Venue")
        if isinstance(data, LayoutIn):
            if await db.scalar(select(Show.id).where(Show.venue_id == venue_id).limit(1)):
                raise AppError(409, "layout_in_use", "Create a new venue layout once shows use these seats.")
            await db.execute(delete(Seat).where(Seat.venue_id == venue_id))
            db.add_all(layout_seats(venue_id, data))
        else:
            for key, value in data.model_dump().items():
                setattr(venue, key, value)
        return venue


async def save_show(db: AsyncSession, data: ShowIn, show_id: UUID | None = None):
    async with db.begin():
        venue = await db.get(Venue, data.venue_id, with_for_update=True)
        event = await db.get(Event, data.event_id, with_for_update=True)
        if not venue or not event:
            raise not_found("Event or venue")
        if event.is_generated and not show_id:
            if await db.scalar(select(Show.id).where(Show.event_id == event.id).limit(1)):
                raise AppError(
                    409, "generated_show_exists", "A generated event has one show. Edit that show instead."
                )
        now = await db.scalar(select(func.clock_timestamp()))
        if data.starts_at <= now:
            raise AppError(422, "past_show", "Schedule the show in the future.")
        show = await db.get(Show, show_id, with_for_update=True) if show_id else None
        if show_id:
            if not show:
                raise not_found("Show")
            if show.event_id != data.event_id or show.venue_id != data.venue_id:
                raise AppError(409, "fixed_show", "An existing show's event and venue cannot change.")
            if await db.scalar(select(Hold.id).where(Hold.show_id == show_id).limit(1)):
                raise AppError(
                    409, "show_in_use", "Scheduling and prices are fixed after the first reservation."
                )
        overlap = await db.scalar(
            select(Show.id)
            .join(Event, Event.id == Show.event_id)
            .where(
                Show.venue_id == venue.id,
                Show.status == "scheduled",
                Show.id != show_id if show_id else text("true"),
                Show.starts_at < data.starts_at + timedelta(minutes=event.duration_minutes),
                Show.starts_at + Event.duration_minutes * text("interval '1 minute'") > data.starts_at,
            )
            .limit(1)
        )
        if overlap:
            raise AppError(409, "schedule_overlap", "This venue already has a show at that time.")
        if not show:
            show = Show(event_id=event.id, venue_id=venue.id, starts_at=data.starts_at)
            db.add(show)
            await db.flush()
            seats = (await db.scalars(select(Seat).where(Seat.venue_id == venue.id))).all()
            if not seats:
                raise AppError(422, "empty_layout", "Add seats to the venue first.")
            if set(data.section_prices) - {seat.section for seat in seats}:
                raise AppError(422, "unknown_section", "A price refers to an unknown seating section.")
            db.add_all(
                [
                    Inventory(
                        show_id=show.id,
                        venue_id=venue.id,
                        seat_id=seat.id,
                        price=data.section_prices.get(seat.section, data.base_price),
                    )
                    for seat in seats
                ]
            )
        else:
            show.starts_at = data.starts_at
            show.status = "scheduled"
            if event.is_generated:
                event.expires_at = data.starts_at + timedelta(minutes=event.duration_minutes)
            rows = (
                await db.execute(
                    select(Inventory, Seat.section)
                    .join(Seat, Seat.id == Inventory.seat_id)
                    .where(Inventory.show_id == show.id)
                )
            ).all()
            for inventory, section in rows:
                inventory.price = data.section_prices.get(section, data.base_price)
        return show.id


async def cancel_show(db: AsyncSession, show_id: UUID):
    async with db.begin():
        show = await db.get(Show, show_id, with_for_update=True)
        if not show:
            raise not_found("Show")
        booked = await db.scalar(
            select(Booking.id).where(Booking.show_id == show_id, Booking.status == "confirmed").limit(1)
        )
        held = await db.scalar(
            select(Hold.id)
            .where(Hold.show_id == show_id, Hold.status == "active", Hold.expires_at > func.clock_timestamp())
            .limit(1)
        )
        if booked or held:
            raise AppError(
                409, "show_in_use", "This show has active holds or bookings and cannot be cancelled."
            )
        show.status = "cancelled"
