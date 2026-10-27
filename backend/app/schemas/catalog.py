from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, HttpUrl, model_validator

Category = Literal["Music", "Cinema", "Comedy", "Theatre", "Sports"]


class EventIn(BaseModel):
    title: str = Field(min_length=1, max_length=160, pattern=r"\S")
    description: str = Field(min_length=10, max_length=10000)
    category: Category
    duration_minutes: int = Field(ge=1, le=1440)
    image_url: HttpUrl | Literal[""] = ""
    published: bool = True
    expires_at: AwareDatetime | None = None


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    title: str
    description: str
    category: str
    duration_minutes: int
    image_url: str
    published: bool
    is_generated: bool = False
    expires_at: datetime | None = None
    next_show: datetime | None = None
    min_price: int | None = None


class EventPage(BaseModel):
    items: list[EventOut]
    total: int
    page: int
    page_size: int


class SeatRowIn(BaseModel):
    label: str = Field(pattern=r"^[A-Z]{1,4}$")
    count: int = Field(ge=1, le=30)
    section: str = Field(default="Standard", min_length=1, max_length=40)


class LayoutIn(BaseModel):
    rows: list[SeatRowIn] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def distinct_rows(self):
        if len({row.label for row in self.rows}) != len(self.rows):
            raise ValueError("Row labels must be unique.")
        return self


class VenueIn(LayoutIn):
    name: str = Field(min_length=1, max_length=120, pattern=r"\S")
    city: str = Field(min_length=1, max_length=80, pattern=r"\S")
    address: str = Field(min_length=1, max_length=300)


class VenueUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=120, pattern=r"\S")
    city: str = Field(min_length=1, max_length=80, pattern=r"\S")
    address: str = Field(min_length=1, max_length=300)


class VenueOut(VenueUpdate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID


class ShowIn(BaseModel):
    event_id: UUID
    venue_id: UUID
    starts_at: AwareDatetime
    base_price: int = Field(ge=0, le=100000000)
    section_prices: dict[str, int] = Field(default_factory=dict)

    @model_validator(mode="after")
    def valid_prices(self):
        if any(price < 0 or price > 100000000 for price in self.section_prices.values()):
            raise ValueError("Section prices must be nonnegative paise.")
        return self


class ShowOut(BaseModel):
    id: UUID
    event_id: UUID
    venue_id: UUID
    starts_at: datetime
    status: str
    event_title: str
    venue_name: str
    city: str
    min_price: int
    total_seats: int
    available_seats: int


class SeatOut(BaseModel):
    id: UUID
    row_label: str
    number: int
    section: str
    price: int
    status: Literal["available", "held", "booked"]
