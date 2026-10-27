from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, ConfigDict


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    kind: str
    title: str
    message: str
    created_at: datetime
    read_at: datetime | None


class NotificationPage(BaseModel):
    items: list[NotificationOut]
    total: int
    unread_count: int
    page: int
    page_size: int


class CancellationOut(BaseModel):
    reference: str
    refund_amount: int
    message: str


class EventRemovalOut(BaseModel):
    event_id: UUID
    event_title: str
    bookings_removed: int
    holds_removed: int
    notified_customers: int
    message: str
