from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import Account, current_user
from app.db.session import get_db
from app.repositories.reservations import hold_details
from app.repositories.bookings import booking_page
from app.schemas.booking import BookingOut, BookingPage, ConfirmIn, HoldIn, HoldOut, PaymentOut
from app.schemas.notifications import CancellationOut
from app.services.checkout import cancel, confirm
from app.services.reservations import reserve

router = APIRouter(tags=["Reservations and bookings"])
DB = Annotated[AsyncSession, Depends(get_db)]
Customer = Annotated[Account, Depends(current_user)]


@router.post("/holds", response_model=HoldOut, status_code=201)
async def create_hold(data: HoldIn, db: DB, account: Customer):
    hold_id = await reserve(db, account.id, data)
    return await hold_details(db, hold_id, account.id)


@router.get("/holds/{hold_id}", response_model=HoldOut)
async def get_hold(hold_id: UUID, db: DB, account: Customer):
    return await hold_details(db, hold_id, account.id)


@router.post("/holds/{hold_id}/confirm", response_model=PaymentOut)
async def checkout(
    hold_id: UUID,
    data: ConfirmIn,
    db: DB,
    account: Customer,
    idempotency_key: Annotated[str, Header(min_length=8, max_length=100)],
):
    return await confirm(db, account.id, hold_id, idempotency_key, data.outcome)


@router.get("/bookings", response_model=BookingPage)
async def bookings(
    db: DB,
    account: Customer,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    period: Literal["all", "upcoming", "past"] = "all",
):
    return await booking_page(db, user_id=account.id, page=page, page_size=page_size, period=period)


@router.get("/bookings/{booking_id}", response_model=BookingOut)
async def booking(booking_id: UUID, db: DB, account: Customer):
    return (await booking_page(db, user_id=account.id, booking_id=booking_id))["items"][0]


@router.post("/bookings/{booking_id}/cancel", response_model=CancellationOut)
async def cancel_booking(booking_id: UUID, db: DB, account: Customer):
    return await cancel(db, account.id, booking_id)
