from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Booking, BookingSeat, Event, Hold, Inventory, Payment, Show, Venue
from app.repositories.catalog import seat_state


async def analytics(db: AsyncSession):
    counts = (
        (
            await db.execute(
                select(
                    select(func.count()).select_from(Event).scalar_subquery().label("total_events"),
                    select(func.count()).select_from(Show).scalar_subquery().label("total_shows"),
                    select(func.count())
                    .select_from(BookingSeat)
                    .where(BookingSeat.released_at.is_(None))
                    .scalar_subquery()
                    .label("tickets_booked"),
                    select(func.coalesce(func.sum(Payment.amount), 0))
                    .where(Payment.outcome == "success")
                    .scalar_subquery()
                    .label("gross_revenue"),
                    select(func.coalesce(func.sum(Booking.refund_amount), 0))
                    .scalar_subquery()
                    .label("refunds"),
                )
            )
        )
        .mappings()
        .one()
    )
    occupancy = (
        (
            await db.execute(
                select(
                    Show.id.label("show_id"),
                    Event.title.label("event_title"),
                    Venue.name.label("venue_name"),
                    Show.starts_at,
                    func.count(Inventory.id).label("total"),
                    func.count(Inventory.id).filter(seat_state() == "booked").label("booked"),
                    func.count(Inventory.id).filter(seat_state() == "held").label("held"),
                    func.count(Inventory.id).filter(seat_state() == "available").label("available"),
                )
                .join(Event, Event.id == Show.event_id)
                .join(Venue, Venue.id == Show.venue_id)
                .join(Inventory, Inventory.show_id == Show.id)
                .outerjoin(Hold, Hold.id == Inventory.hold_id)
                .group_by(Show.id, Event.title, Venue.name)
                .order_by(Show.starts_at.desc())
                .limit(100)
            )
        )
        .mappings()
        .all()
    )
    return {**counts, "net_revenue": counts["gross_revenue"] - counts["refunds"], "occupancy": occupancy}
