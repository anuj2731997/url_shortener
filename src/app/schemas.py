"""Pydantic request/response schemas."""
from datetime import datetime

from pydantic import AnyHttpUrl, BaseModel, Field


class ShortenRequest(BaseModel):
    url: AnyHttpUrl
    custom_alias: str | None = Field(
        default=None, pattern=r"^[A-Za-z0-9_-]{3,20}$"
    )
    expires_in_days: int | None = Field(default=None, ge=1, le=3650)


class ShortenResponse(BaseModel):
    short_code: str
    short_url: str
    long_url: str
    expires_at: datetime | None = None


class StatsResponse(BaseModel):
    short_code: str
    long_url: str
    created_at: datetime | None
    expires_at: datetime | None
    total_clicks: int
    last_clicked_at: datetime | None
    clicks_by_day: dict[str, int]


class TopLink(BaseModel):
    short_code: str
    long_url: str
    clicks: int
