from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import not_found
from app.models import Booking, BookingSeat, Event, Inventory, Seat, Show, Venue


async def booking_page(
    db: AsyncSession,
    *,
    user_id: UUID | None,
    booking_id: UUID | None = None,
    page: int = 1,
    page_size: int = 20,
    period: str = "all",
):
    filters = []
    if user_id:
        filters.append(Booking.user_id == user_id)
    if booking_id:
        filters.append(Booking.id == booking_id)
    if period == "upcoming":
        filters.extend([Show.starts_at >= func.clock_timestamp(), Booking.status == "confirmed"])
    elif period == "past":
        filters.append((Show.starts_at < func.clock_timestamp()) | (Booking.status == "cancelled"))
    total = await db.scalar(
        select(func.count()).select_from(Booking).join(Show, Show.id == Booking.show_id).where(*filters)
    )
    rows = (
        await db.execute(
            select(Booking, Event.title, Venue.name, Venue.city, Show.starts_at)
            .join(Show, Show.id == Booking.show_id)
            .join(Event, Event.id == Show.event_id)
            .join(Venue, Venue.id == Show.venue_id)
            .where(*filters)
            .order_by(Booking.created_at.desc(), Booking.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    seats = (
        (
            await db.execute(
                select(
                    BookingSeat.booking_id,
                    Inventory.id,
                    Seat.row_label,
                    Seat.number,
                    Seat.section,
                    BookingSeat.price,
                )
                .join(Inventory, Inventory.id == BookingSeat.inventory_id)
                .join(Seat, Seat.id == Inventory.seat_id)
                .where(BookingSeat.booking_id.in_([row[0].id for row in rows]))
                .order_by(Seat.row_label, Seat.number)
            )
        )
        .mappings()
        .all()
    )
    by_booking = {}
    for seat in seats:
        by_booking.setdefault(seat["booking_id"], []).append(seat)
    now = await db.scalar(select(func.clock_timestamp()))
    items = [
        {
            "id": b.id,
            "reference": b.reference,
            "show_id": b.show_id,
            "status": b.status,
            "total_amount": b.total_amount,
            "refund_amount": b.refund_amount,
            "created_at": b.created_at,
            "cancelled_at": b.cancelled_at,
            "event_title": title,
            "venue_name": venue,
            "city": city,
            "starts_at": starts_at,
            "can_cancel": b.status == "confirmed" and now <= starts_at - timedelta(hours=2),
            "seats": by_booking.get(b.id, []),
        }
        for b, title, venue, city, starts_at in rows
    ]
    if booking_id and not items:
        raise not_found("Booking")
    return {"items": items, "total": total, "page": page, "page_size": page_size}
