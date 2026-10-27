from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class HoldIn(BaseModel):
    show_id: UUID
    seat_ids: list[UUID] = Field(min_length=1, max_length=8)

    @model_validator(mode="after")
    def no_duplicates(self):
        if len(set(self.seat_ids)) != len(self.seat_ids):
            raise ValueError("Choose each seat once.")
        return self


class ReservedSeat(BaseModel):
    id: UUID
    row_label: str
    number: int
    section: str
    price: int


class HoldOut(BaseModel):
    id: UUID
    show_id: UUID
    status: Literal["active", "expired", "confirmed"]
    expires_at: datetime
    server_now: datetime
    total_amount: int
    seats: list[ReservedSeat]


class ConfirmIn(BaseModel):
    outcome: Literal["success", "failed"] = "success"


class PaymentOut(BaseModel):
    id: UUID
    outcome: Literal["success", "failed"]
    booking_id: UUID | None
    amount: int
    replayed: bool


class BookingOut(BaseModel):
    id: UUID
    reference: str
    show_id: UUID
    status: Literal["confirmed", "cancelled"]
    total_amount: int
    refund_amount: int
    created_at: datetime
    cancelled_at: datetime | None
    event_title: str
    venue_name: str
    city: str
    starts_at: datetime
    can_cancel: bool
    seats: list[ReservedSeat]


class BookingPage(BaseModel):
    items: list[BookingOut]
    total: int
    page: int
    page_size: int
