from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import Account, current_user
from app.db.session import get_db
from app.repositories.reservations import hold_details
from app.schemas.booking import HoldIn, HoldOut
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
