from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import not_found
from app.models import Hold, HoldSeat, Inventory, Seat


async def lock_inventory(db: AsyncSession, seat_ids: list[UUID]):
    # All seat-changing workflows acquire these locks in the same order.
    return (
        await db.scalars(
            select(Inventory).where(Inventory.id.in_(seat_ids)).order_by(Inventory.id).with_for_update()
        )
    ).all()


async def hold_details(db: AsyncSession, hold_id: UUID, user_id: UUID):
    hold = await db.get(Hold, hold_id)
    if not hold or hold.user_id != user_id:
        raise not_found("Reservation")
    now = await db.scalar(select(func.clock_timestamp()))
    seats = (
        (
            await db.execute(
                select(Inventory.id, Seat.row_label, Seat.number, Seat.section, HoldSeat.price)
                .select_from(HoldSeat)
                .join(Inventory, Inventory.id == HoldSeat.inventory_id)
                .join(Seat, Seat.id == Inventory.seat_id)
                .where(HoldSeat.hold_id == hold.id)
                .order_by(Seat.row_label, Seat.number)
            )
        )
        .mappings()
        .all()
    )
    return {
        "id": hold.id,
        "show_id": hold.show_id,
        "status": "expired" if (hold.status == "active" and hold.expires_at <= now) else hold.status,
        "expires_at": hold.expires_at,
        "server_now": now,
        "total_amount": hold.total_amount,
        "seats": seats,
    }
