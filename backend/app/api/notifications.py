from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import not_found
from app.core.security import Account, current_user
from app.db.session import get_db
from app.models import Notification
from app.schemas.notifications import NotificationPage

router = APIRouter(prefix="/notifications", tags=["Notifications"])
DB = Annotated[AsyncSession, Depends(get_db)]
Customer = Annotated[Account, Depends(current_user)]


@router.get("", response_model=NotificationPage)
async def inbox(
    db: DB,
    account: Customer,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    unread_only: bool = False,
):
    total, unread = (
        await db.execute(
            select(
                func.count(Notification.id),
                func.count(Notification.id).filter(Notification.read_at.is_(None)),
            ).where(Notification.user_id == account.id)
        )
    ).one()
    filters = [Notification.user_id == account.id]
    if unread_only:
        filters.append(Notification.read_at.is_(None))
    items = (
        await db.scalars(
            select(Notification)
            .where(*filters)
            .order_by(Notification.created_at.desc(), Notification.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return {
        "items": items,
        "total": unread if unread_only else total,
        "unread_count": unread,
        "page": page,
        "page_size": page_size,
    }


@router.post("/read-all", status_code=204)
async def read_all(db: DB, account: Customer):
    async with db.begin():
        await db.execute(
            update(Notification)
            .where(Notification.user_id == account.id, Notification.read_at.is_(None))
            .values(read_at=func.clock_timestamp())
        )


@router.patch("/{notification_id}/read", status_code=204)
async def mark_read(notification_id: UUID, db: DB, account: Customer):
    async with db.begin():
        notification = await db.scalar(
            select(Notification)
            .where(Notification.id == notification_id, Notification.user_id == account.id)
            .with_for_update()
        )
        if not notification:
            raise not_found("Notification")
        if notification.read_at is None:
            notification.read_at = await db.scalar(select(func.clock_timestamp()))
