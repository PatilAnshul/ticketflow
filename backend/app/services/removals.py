from uuid import UUID

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import not_found
from app.models import Booking, BookingSeat, Event, Hold, HoldSeat, Inventory, Notification, Payment, Show
from app.repositories.catalog import event_expired
from app.repositories.reservations import lock_inventory


async def erase_bookings(db: AsyncSession, bookings: list[Booking]):
    booking_ids = [booking.id for booking in bookings]
    hold_ids = [booking.hold_id for booking in bookings]
    seats = (
        await db.scalars(select(BookingSeat.inventory_id).where(BookingSeat.booking_id.in_(booking_ids)))
    ).all()
    await lock_inventory(db, seats)
    # A released historical seat may now belong to a different booking.
    await db.execute(
        update(Inventory)
        .where(or_(Inventory.booking_id.in_(booking_ids), Inventory.hold_id.in_(hold_ids)))
        .values(booking_id=None, hold_id=None)
    )
    await db.execute(delete(BookingSeat).where(BookingSeat.booking_id.in_(booking_ids)))
    await db.execute(
        delete(Payment).where(or_(Payment.booking_id.in_(booking_ids), Payment.hold_id.in_(hold_ids)))
    )
    await db.execute(delete(Booking).where(Booking.id.in_(booking_ids)))
    await db.execute(delete(HoldSeat).where(HoldSeat.hold_id.in_(hold_ids)))
    await db.execute(delete(Hold).where(Hold.id.in_(hold_ids)))


async def erase_event(db: AsyncSession, event: Event, reason: str):
    shows = (
        await db.scalars(select(Show).where(Show.event_id == event.id).order_by(Show.id).with_for_update())
    ).all()
    show_ids = [show.id for show in shows]
    holds = (
        await db.scalars(select(Hold).where(Hold.show_id.in_(show_ids)).order_by(Hold.id).with_for_update())
    ).all()
    bookings = (
        await db.scalars(
            select(Booking).where(Booking.show_id.in_(show_ids)).order_by(Booking.id).with_for_update()
        )
    ).all()
    inventory = (
        await db.scalars(
            select(Inventory).where(Inventory.show_id.in_(show_ids)).order_by(Inventory.id).with_for_update()
        )
    ).all()
    now = await db.scalar(select(func.clock_timestamp()))
    recipients = {b.user_id for b in bookings if b.status == "confirmed"}
    recipients.update(h.user_id for h in holds if h.status == "active" and h.expires_at > now)
    if reason == "event_cancelled":
        title = "Event cancelled"
        message = (
            f"Your event, {event.title}, has been cancelled. "
            "Please contact the admin for more information. Sorry for the inconvenience."
        )
    else:
        title = "Event expired"
        message = (
            f"{event.title} has expired and has been removed. "
            "Any remaining bookings for this event have been cancelled. "
            "Please contact the admin for more information. Sorry for the inconvenience."
        )
    db.add_all([Notification(user_id=user, kind=reason, title=title, message=message) for user in recipients])
    await db.flush()
    hold_ids = [hold.id for hold in holds]
    result = {
        "event_id": event.id,
        "event_title": event.title,
        "bookings_removed": len(bookings),
        "holds_removed": len(holds),
        "notified_customers": len(recipients),
        "message": "Event and related booking records deleted. Affected customers have been notified.",
    }
    for seat in inventory:
        seat.hold_id = None
        seat.booking_id = None
    await db.flush()
    await db.execute(delete(HoldSeat).where(HoldSeat.show_id.in_(show_ids)))
    await db.execute(delete(BookingSeat).where(BookingSeat.show_id.in_(show_ids)))
    await db.execute(delete(Payment).where(Payment.hold_id.in_(hold_ids)))
    await db.execute(delete(Booking).where(Booking.show_id.in_(show_ids)))
    await db.execute(delete(Hold).where(Hold.show_id.in_(show_ids)))
    await db.execute(delete(Inventory).where(Inventory.show_id.in_(show_ids)))
    await db.execute(delete(Show).where(Show.event_id == event.id))
    await db.execute(delete(Event).where(Event.id == event.id))
    return result


async def remove_event(db: AsyncSession, event_id: UUID):
    async with db.begin():
        event = await db.scalar(select(Event).where(Event.id == event_id).with_for_update())
        if not event:
            raise not_found("Event")
        return await erase_event(db, event, "event_cancelled")


async def purge_expired_events(db: AsyncSession, batch_size: int = 25):
    async with db.begin():
        events = (
            await db.scalars(
                select(Event)
                .where(event_expired())
                .order_by(Event.id)
                .limit(batch_size)
                .with_for_update(skip_locked=True)
            )
        ).all()
        removed = 0
        for event in events:
            if await db.scalar(select(Event.id).where(Event.id == event.id, event_expired())):
                await erase_event(db, event, "event_expired")
                removed += 1
        return removed


async def purge_cancelled_bookings(db: AsyncSession, batch_size: int = 50):
    async with db.begin():
        candidates = (
            await db.execute(
                select(Booking.id, Booking.show_id, Booking.hold_id)
                .where(Booking.status == "cancelled")
                .order_by(Booking.id)
                .limit(batch_size)
            )
        ).all()
        await db.scalars(
            select(Show)
            .where(Show.id.in_([b.show_id for b in candidates]))
            .order_by(Show.id)
            .with_for_update(read=True)
        )
        await db.scalars(
            select(Hold)
            .where(Hold.id.in_([b.hold_id for b in candidates]))
            .order_by(Hold.id)
            .with_for_update()
        )
        bookings = (
            await db.scalars(
                select(Booking)
                .where(Booking.id.in_([b.id for b in candidates]), Booking.status == "cancelled")
                .order_by(Booking.id)
                .with_for_update()
            )
        ).all()
        await erase_bookings(db, bookings)
        return len(bookings)
