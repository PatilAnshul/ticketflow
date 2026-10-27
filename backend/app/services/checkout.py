import secrets
from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, not_found
from app.models import Booking, BookingSeat, Event, Hold, HoldSeat, Payment
from app.repositories.reservations import lock_inventory
from app.services.reservations import bookable_show
from app.services.removals import erase_bookings


def payment_result(payment: Payment, replayed: bool):
    return {
        "id": payment.id,
        "outcome": payment.outcome,
        "booking_id": payment.booking_id,
        "amount": payment.amount,
        "replayed": replayed,
    }


async def confirm(db: AsyncSession, user_id: UUID, hold_id: UUID, key: str, outcome: str):
    async with db.begin():
        # Serialize even the first request, before an idempotency record exists.
        await db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(f"{user_id}:{key}", 0))))
        previous = await db.scalar(
            select(Payment).where(Payment.user_id == user_id, Payment.idempotency_key == key)
        )
        if previous:
            if previous.hold_id != hold_id or previous.outcome != outcome:
                raise AppError(
                    409, "idempotency_mismatch", "This key was used for a different payment request."
                )
            return payment_result(previous, True)
        context = (
            await db.execute(select(Hold.show_id).where(Hold.id == hold_id, Hold.user_id == user_id))
        ).first()
        if not context:
            raise not_found("Reservation")
        show = await bookable_show(db, context.show_id)
        hold = await db.scalar(select(Hold).where(Hold.id == hold_id).with_for_update())
        if not hold or hold.user_id != user_id:
            raise not_found("Reservation")
        now = await db.scalar(select(func.clock_timestamp()))
        if hold.status != "active" or hold.expires_at <= now:
            raise AppError(
                409, "hold_inactive", "This reservation is no longer active. Choose your seats again."
            )
        associations = (await db.scalars(select(HoldSeat).where(HoldSeat.hold_id == hold.id))).all()
        seats = await lock_inventory(db, [seat.inventory_id for seat in associations])
        event_expiry = await db.scalar(select(Event.expires_at).where(Event.id == show.event_id))
        now = await db.scalar(select(func.clock_timestamp()))
        if event_expiry and event_expiry <= now:
            raise AppError(409, "event_expired", "This event has expired. The booking cannot be confirmed.")
        if hold.status != "active" or hold.expires_at <= now:
            raise AppError(
                409, "hold_inactive", "This reservation is no longer active. Choose your seats again."
            )
        if not seats or any(seat.hold_id != hold.id or seat.booking_id for seat in seats):
            raise AppError(409, "hold_lost", "These seats are no longer reserved for this checkout.")
        booking = None
        if outcome == "success":
            booking = Booking(
                user_id=user_id,
                show_id=hold.show_id,
                hold_id=hold.id,
                reference=f"TF-{secrets.token_hex(6).upper()}",
                total_amount=hold.total_amount,
            )
            db.add(booking)
            await db.flush()
            prices = {seat.inventory_id: seat.price for seat in associations}
            for seat in seats:
                seat.hold_id = None
                seat.booking_id = booking.id
                db.add(
                    BookingSeat(
                        booking_id=booking.id,
                        inventory_id=seat.id,
                        show_id=hold.show_id,
                        price=prices[seat.id],
                    )
                )
            hold.status = "confirmed"
        payment = Payment(
            user_id=user_id,
            hold_id=hold.id,
            idempotency_key=key,
            outcome=outcome,
            amount=hold.total_amount,
            booking_id=booking.id if booking else None,
        )
        db.add(payment)
        await db.flush()
        return payment_result(payment, False)


async def cancel(db: AsyncSession, user_id: UUID, booking_id: UUID):
    async with db.begin():
        context = (
            await db.execute(
                select(Booking.show_id, Booking.hold_id).where(
                    Booking.id == booking_id, Booking.user_id == user_id
                )
            )
        ).first()
        if not context:
            raise not_found("Booking")
        show = await bookable_show(db, context.show_id)
        await db.scalar(select(Hold).where(Hold.id == context.hold_id).with_for_update())
        booking = await db.scalar(select(Booking).where(Booking.id == booking_id).with_for_update())
        if not booking or booking.user_id != user_id:
            raise not_found("Booking")
        ids = (
            await db.scalars(select(BookingSeat.inventory_id).where(BookingSeat.booking_id == booking.id))
        ).all()
        await lock_inventory(db, ids)
        now = await db.scalar(select(func.clock_timestamp()))
        if booking.status == "confirmed" and now > show.starts_at - timedelta(hours=2):
            raise AppError(409, "cancellation_closed", "Cancellations close two hours before the show.")
        result = {
            "reference": booking.reference,
            "refund_amount": booking.total_amount,
            "message": "Booking cancelled and permanently removed. Your simulated refund is complete.",
        }
        await erase_bookings(db, [booking])
        return result
