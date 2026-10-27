from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import not_found
from app.core.security import Account, admin_user
from app.db.session import get_db
from app.models import Event
from app.repositories.catalog import list_events
from app.schemas.catalog import EventIn, EventOut, EventPage
from app.services.catalog import save_event

router = APIRouter(tags=["Catalog"])
DB = Annotated[AsyncSession, Depends(get_db)]
Admin = Annotated[Account, Depends(admin_user)]


@router.get("/events", response_model=EventPage)
async def events(db: DB, search: str = Query("", max_length=160), category: str | None = None,
                 day: date | None = None, venue_id: UUID | None = None,
                 page: int = Query(1, ge=1), page_size: int = Query(12, ge=1, le=100)):
    return await list_events(db, search=search, category=category, day=day, venue_id=venue_id,
                             page=page, page_size=page_size)


@router.get("/events/{event_id}", response_model=EventOut)
async def event(event_id: UUID, db: DB):
    result = await db.get(Event, event_id)
    if not result or not result.published:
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
