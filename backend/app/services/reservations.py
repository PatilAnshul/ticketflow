from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError, not_found
from app.models import Event, Hold, HoldSeat, Inventory, Show
from app.repositories.reservations import lock_inventory
from app.schemas.booking import HoldIn


async def bookable_show(db: AsyncSession, show_id: UUID):
    show = await db.scalar(select(Show).where(Show.id == show_id).with_for_update(read=True))
    if not show:
        raise not_found("Show")
    now = await db.scalar(select(func.clock_timestamp()))
    if show.status != "scheduled" or show.starts_at <= now:
        raise AppError(409, "show_closed", "Reservations are closed for this show.")
    return show


async def reserve(db: AsyncSession, user_id: UUID, data: HoldIn) -> UUID:
    async with db.begin():
        show = await bookable_show(db, data.show_id)
        event = await db.get(Event, show.event_id)
        if not event.published or (
            event.expires_at and event.expires_at <= await db.scalar(select(func.clock_timestamp()))
        ):
            raise AppError(409, "event_unpublished", "This event is no longer taking reservations.")
        seats = await lock_inventory(db, data.seat_ids)
        if len(seats) != len(data.seat_ids) or any(seat.show_id != show.id for seat in seats):
            raise AppError(422, "invalid_seats", "Choose seats belonging to this show.")
        # Read the wall clock after lock waits, not the transaction's start time.
        now = await db.scalar(select(func.clock_timestamp()))
        if show.starts_at <= now:
            raise AppError(409, "show_closed", "Reservations are closed for this show.")
        event = await db.get(Event, show.event_id, populate_existing=True)
        if not event.published or (event.expires_at and event.expires_at <= now):
            raise AppError(409, "event_expired", "This event is no longer taking reservations.")
        prior_ids = {seat.hold_id for seat in seats if seat.hold_id}
        active = set(
            (
                await db.scalars(
                    select(Hold.id).where(
                        Hold.id.in_(prior_ids), Hold.status == "active", Hold.expires_at > now
                    )
                )
            ).all()
        )
        if any(seat.booking_id or seat.hold_id in active for seat in seats):
            raise AppError(409, "seats_unavailable", "Some seats were just taken. Choose another set.")
        hold = Hold(
            user_id=user_id,
            show_id=show.id,
            expires_at=min(
                now + timedelta(seconds=get_settings().hold_seconds),
                show.starts_at,
                event.expires_at or show.starts_at,
            ),
            total_amount=sum(seat.price for seat in seats),
        )
        db.add(hold)
        await db.flush()
        for seat in seats:
            seat.hold_id = hold.id
            db.add(HoldSeat(hold_id=hold.id, inventory_id=seat.id, show_id=show.id, price=seat.price))
        return hold.id


async def expire_holds(db: AsyncSession, batch_size: int = 100) -> int:
    async with db.begin():
        holds = (
            await db.scalars(
                select(Hold)
                .where(Hold.status == "active", Hold.expires_at <= func.clock_timestamp())
                .order_by(Hold.id)
                .limit(batch_size)
                .with_for_update(skip_locked=True)
            )
        ).all()
        ids = [hold.id for hold in holds]
        inventory = (
            await db.scalars(
                select(Inventory).where(Inventory.hold_id.in_(ids)).order_by(Inventory.id).with_for_update()
            )
        ).all()
        for seat in inventory:
            seat.hold_id = None
        for hold in holds:
            hold.status = "expired"
        return len(holds)
