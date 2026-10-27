from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.errors import not_found
from app.schemas.notifications import EventRemovalOut
from app.services.removals import remove_event
from app.core.security import Account, admin_user
from app.db.session import get_db
from app.models import Event, Venue
from app.repositories.catalog import list_events, seat_availability, show_summaries, visible_event
from app.schemas.catalog import (
    EventIn,
    EventOut,
    EventPage,
    LayoutIn,
    SeatOut,
    ShowIn,
    ShowOut,
    VenueIn,
    VenueOut,
    VenueUpdate,
)
from app.services.catalog import cancel_show, create_venue, save_event, save_show, update_venue

router = APIRouter(tags=["Catalog"])
DB = Annotated[AsyncSession, Depends(get_db)]
Admin = Annotated[Account, Depends(admin_user)]


@router.get("/events", response_model=EventPage)
async def events(
    db: DB,
    search: str = Query("", max_length=160),
    category: str | None = None,
    day: date | None = None,
    venue_id: UUID | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=100),
):
    return await list_events(
        db, search=search, category=category, day=day, venue_id=venue_id, page=page, page_size=page_size
    )


@router.get("/events/{event_id}", response_model=EventOut)
async def event(event_id: UUID, db: DB):
    result = await db.scalar(select(Event).where(Event.id == event_id, visible_event()))
    if not result:
        raise not_found("Event")
    return result


@router.get("/admin/events", response_model=EventPage)
async def admin_events(db: DB, account: Admin, page: int = Query(1, ge=1)):
    return await list_events(db, page=page, page_size=100, include_hidden=True)


@router.post("/events", response_model=EventOut, status_code=201)
async def create_event(data: EventIn, db: DB, account: Admin):
    return await save_event(db, data, account.id)


@router.put("/events/{event_id}", response_model=EventOut)
async def update_event(event_id: UUID, data: EventIn, db: DB, account: Admin):
    return await save_event(db, data, account.id, event_id)


@router.get("/venues", response_model=list[VenueOut])
async def venues(db: DB):
    return (await db.scalars(select(Venue).order_by(Venue.name))).all()


@router.post("/venues", response_model=VenueOut, status_code=201)
async def add_venue(data: VenueIn, db: DB, account: Admin):
    return await create_venue(db, data)


@router.put("/venues/{venue_id}", response_model=VenueOut)
async def edit_venue(venue_id: UUID, data: VenueUpdate, db: DB, account: Admin):
    return await update_venue(db, venue_id, data)


@router.put("/venues/{venue_id}/layout", response_model=VenueOut)
async def edit_layout(venue_id: UUID, data: LayoutIn, db: DB, account: Admin):
    return await update_venue(db, venue_id, data)


@router.get("/events/{event_id}/shows", response_model=list[ShowOut])
async def event_shows(event_id: UUID, db: DB):
    return await show_summaries(db, event_id=event_id)


@router.get("/shows/{show_id}", response_model=ShowOut)
async def show(show_id: UUID, db: DB):
    results = await show_summaries(db, show_id=show_id, include_hidden=True)
    if not results:
        raise not_found("Show")
    return results[0]


@router.get("/shows/{show_id}/seats", response_model=list[SeatOut])
async def seats(show_id: UUID, db: DB):
    await show(show_id, db)
    return await seat_availability(db, show_id)


@router.post("/shows", response_model=ShowOut, status_code=201)
async def add_show(data: ShowIn, db: DB, account: Admin):
    show_id = await save_show(db, data)
    return await show(show_id, db)


@router.put("/shows/{show_id}", response_model=ShowOut)
async def edit_show(show_id: UUID, data: ShowIn, db: DB, account: Admin):
    await save_show(db, data, show_id)
    return await show(show_id, db)


@router.post("/shows/{show_id}/cancel", status_code=204)
async def remove_show(show_id: UUID, db: DB, account: Admin):
    await cancel_show(db, show_id)


@router.delete("/events/{event_id}", response_model=EventRemovalOut)
async def delete_event(event_id: UUID, db: DB, account: Admin):
    return await remove_event(db, event_id)
