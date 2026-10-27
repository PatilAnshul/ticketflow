from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import not_found
from app.models import Event
from app.schemas.catalog import EventIn


async def save_event(db: AsyncSession, data: EventIn, user_id: UUID, event_id: UUID | None = None):
    async with db.begin():
        event = await db.get(Event, event_id, with_for_update=True) if event_id else Event(created_by=user_id)
        if not event:
            raise not_found("Event")
        for key, value in data.model_dump().items():
            setattr(event, key, str(value) if key == "image_url" else value)
        db.add(event)
        await db.flush()
        return event
