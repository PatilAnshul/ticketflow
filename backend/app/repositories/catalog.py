from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Event, Inventory, Show
from app.schemas.catalog import EventOut


async def list_events(db: AsyncSession, *, search: str = "", category: str | None = None,
                      day: date | None = None, venue_id: UUID | None = None, page: int = 1,
                      page_size: int = 12, include_hidden: bool = False):
    query = select(Event)
    if not include_hidden:
        query = query.where(Event.published.is_(True))
    if search:
        query = query.where(Event.title.ilike(f"%{search}%"))
    if category:
        query = query.where(Event.category == category)
    if day or venue_id:
        shows = select(Show.id).where(Show.event_id == Event.id, Show.status == "scheduled")
        if day:
            start = datetime.combine(day, time.min, tzinfo=UTC)
            shows = shows.where(Show.starts_at >= start, Show.starts_at < start + timedelta(days=1))
        if venue_id:
            shows = shows.where(Show.venue_id == venue_id)
        query = query.where(shows.exists())
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    events = (await db.scalars(query.order_by(Event.created_at.desc(), Event.id)
                              .offset((page - 1) * page_size).limit(page_size))).all()
    summary = (await db.execute(
        select(Show.event_id, func.min(Show.starts_at), func.min(Inventory.price))
        .join(Inventory, Inventory.show_id == Show.id)
        .where(Show.event_id.in_([e.id for e in events]), Show.status == "scheduled",
               Show.starts_at > func.clock_timestamp()).group_by(Show.event_id)
    )).all()
    by_event = {row[0]: row[1:] for row in summary}
    items = []
    for event in events:
        item = EventOut.model_validate(event)
        if event.id in by_event:
            item.next_show, item.min_price = by_event[event.id]
        items.append(item)
    return {"items": items, "total": total, "page": page, "page_size": page_size}
