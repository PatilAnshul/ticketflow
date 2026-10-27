from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import Account, admin_user
from app.db.session import get_db
from app.repositories.analytics import analytics
from app.repositories.bookings import booking_page
from app.repositories.catalog import show_summaries
from app.schemas.admin import AnalyticsOut
from app.schemas.booking import BookingPage
from app.schemas.catalog import ShowOut

router = APIRouter(prefix="/admin", tags=["Administration"])
DB = Annotated[AsyncSession, Depends(get_db)]
Admin = Annotated[Account, Depends(admin_user)]


@router.get("/analytics", response_model=AnalyticsOut)
async def dashboard(db: DB, account: Admin):
    return await analytics(db)


@router.get("/bookings", response_model=BookingPage)
async def all_bookings(
    db: DB, account: Admin, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)
):
    return await booking_page(db, user_id=None, page=page, page_size=page_size)


@router.get("/shows", response_model=list[ShowOut])
async def all_shows(db: DB, account: Admin):
    return await show_summaries(db, include_hidden=True)
