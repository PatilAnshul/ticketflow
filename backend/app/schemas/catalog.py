from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

Category = Literal["Music", "Cinema", "Comedy", "Theatre", "Sports"]


class EventIn(BaseModel):
    title: str = Field(min_length=1, max_length=160, pattern=r"\S")
    description: str = Field(min_length=10, max_length=10000)
    category: Category
    duration_minutes: int = Field(ge=1, le=1440)
    image_url: HttpUrl | Literal[""] = ""
    published: bool = True


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    title: str
    description: str
    category: str
    duration_minutes: int
    image_url: str
    published: bool
    next_show: datetime | None = None
    min_price: int | None = None


class EventPage(BaseModel):
    items: list[EventOut]
    total: int
    page: int
    page_size: int
