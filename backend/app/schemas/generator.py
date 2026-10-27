from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class GeneratorIn(BaseModel):
    enabled: bool
    interval_seconds: int = Field(default=300, ge=30, le=86400)
    lead_minutes: int = Field(default=60, ge=1, le=10080)
    max_upcoming: int = Field(default=12, ge=1, le=50)


class GeneratorOut(GeneratorIn):
    model_config = ConfigDict(from_attributes=True)
    next_run_at: datetime | None
    last_run_at: datetime | None
    generated_count: int


class GeneratedOut(BaseModel):
    event_id: UUID
    show_id: UUID
    expires_at: datetime
