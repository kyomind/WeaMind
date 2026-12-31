"""Provide forecast retrieval operations."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, func
from sqlalchemy.orm import Session

from app.weather.models import Weather

# 3-hour periods that make up a 24-hour forecast
MAX_FORECAST_PERIODS = 8


class WeatherService:
    """Service for handling weather queries with different location sources."""

    @staticmethod
    def get_forecasts_by_locations(
        session: Session, location_ids: Sequence[int]
    ) -> dict[int, list[Weather]]:
        """
        Get the sliding-window forecast of several locations with a single query.

        This is the only place that defines which batch is fresh and which periods are shown.
        Database errors propagate, so callers can tell a failure from a missing forecast.

        Args:
            session: Database session owned by the caller
            location_ids: IDs of the locations to query weather for

        Returns:
            Up to 8 Weather objects ordered by start_time for every requested ID. The list is
            empty when a location has no fresh data.
        """
        # The columns hold UTC without a time zone. PostgreSQL would read them in the time zone of
        # the connection if they were compared with an aware datetime.
        utc_now = datetime.now(UTC).replace(tzinfo=None)
        freshness_threshold = utc_now - timedelta(hours=6.5)

        # Each location has its own latest batch, because the ETL updates them separately
        latest_batch = (
            session.query(
                Weather.location_id.label("location_id"),
                func.max(Weather.fetched_at).label("fetched_at"),
            )
            .filter(
                Weather.location_id.in_(location_ids), Weather.fetched_at >= freshness_threshold
            )
            .group_by(Weather.location_id)
            .subquery()
        )
        weather_data = (
            session.query(Weather)
            .join(
                latest_batch,
                and_(
                    Weather.location_id == latest_batch.c.location_id,
                    Weather.fetched_at == latest_batch.c.fetched_at,
                ),
            )
            # Filter out expired time periods (sliding window key) - use same UTC time
            .filter(Weather.end_time > utc_now)
            .order_by(Weather.start_time)
            .all()
        )

        # A batch holds only about 9 periods per location, so cap it here instead of in SQL
        forecasts: dict[int, list[Weather]] = {location_id: [] for location_id in location_ids}
        for weather in weather_data:
            forecast = forecasts[weather.location_id]
            if len(forecast) < MAX_FORECAST_PERIODS:
                forecast.append(weather)
        return forecasts
