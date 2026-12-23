"""Pydantic schemas for the public forecast API."""

from datetime import UTC, datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict

# Database columns hold naive UTC; attaching the zone makes the JSON end with "Z"
UtcDatetime = Annotated[datetime, AfterValidator(lambda value: value.replace(tzinfo=UTC))]


class ForecastPeriod(BaseModel):
    """Schema for one forecast period, read from a Weather record."""

    model_config = ConfigDict(from_attributes=True)

    start_time: UtcDatetime
    end_time: UtcDatetime
    weather_condition: str
    weather_emoji: str | None
    precipitation_probability: int | None
    min_temperature: int | None
    max_temperature: int | None


class LocationForecast(BaseModel):
    """Schema for a Location and its forecast, which is empty without fresh data."""

    county: str
    district: str
    full_name: str
    forecast: list[ForecastPeriod]


class ForecastsResponse(BaseModel):
    """Schema for the forecast API response."""

    locations: list[LocationForecast]
