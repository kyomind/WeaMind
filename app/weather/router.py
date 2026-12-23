"""Public read-only forecast API routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.weather.models import Location
from app.weather.schemas import ForecastPeriod, ForecastsResponse, LocationForecast
from app.weather.service import WeatherService

router = APIRouter(prefix="/weather")

MAX_LOCATIONS = 20
CACHE_CONTROL = "public, max-age=60"


@router.get("/forecasts")
def get_forecasts(
    response: Response,
    session: Annotated[Session, Depends(get_session)],
    county: Annotated[str | None, Query()] = None,
    location: Annotated[list[str] | None, Query(max_length=MAX_LOCATIONS)] = None,
) -> ForecastsResponse:
    """Get the forecasts of a whole county or of the named Locations."""
    if (county is None) == (location is None):
        raise HTTPException(status_code=422, detail="Provide either county or location")

    if location is not None:
        locations = session.query(Location).filter(Location.full_name.in_(location)).all()
        locations.sort(key=lambda item: location.index(item.full_name))
    else:
        locations = (
            session.query(Location).filter(Location.county == county).order_by(Location.id).all()
        )
        if not locations:
            raise HTTPException(status_code=404, detail="County not found")

    forecasts = WeatherService.get_forecasts_by_locations(session, [item.id for item in locations])
    response.headers["Cache-Control"] = CACHE_CONTROL
    return ForecastsResponse(
        locations=[
            LocationForecast(
                county=item.county,
                district=item.district,
                full_name=item.full_name,
                forecast=[ForecastPeriod.model_validate(period) for period in forecasts[item.id]],
            )
            for item in locations
        ]
    )
