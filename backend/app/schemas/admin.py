from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class OccupancyOut(BaseModel):
    show_id: UUID
    event_title: str
    venue_name: str
    starts_at: datetime
    total: int
    booked: int
    held: int
    available: int


class AnalyticsOut(BaseModel):
    total_events: int
    total_shows: int
    tickets_booked: int
    gross_revenue: int
    refunds: int
    net_revenue: int
    occupancy: list[OccupancyOut]
