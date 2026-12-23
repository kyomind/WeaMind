"""Test the public forecast API over HTTP."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import ORMExecuteState, Session
from sqlalchemy.sql.expression import ClauseElement

from app.core.database import engine
from app.main import app
from app.weather.models import Location, Weather

FORECASTS_URL = "/weather/forecasts"


@contextmanager
def _watch_statements(on_statement: Callable[[str], None]) -> Iterator[None]:
    """Call on_statement with every SQL statement just before it is executed."""

    def _listener(_conn: object, _cursor: object, statement: str, *_args: object) -> None:
        on_statement(statement)

    event.listen(engine, "before_cursor_execute", _listener)
    try:
        yield
    finally:
        event.remove(engine, "before_cursor_execute", _listener)


class TestGetForecasts:
    """Test cases for GET /weather/forecasts."""

    def test_get_forecasts_county(
        self,
        client: TestClient,
        create_location: Callable[..., Location],
        create_weather: Callable[..., Weather],
    ) -> None:
        """Return every Location of the county, and only that county, in the contract format."""
        yonghe = create_location("yonghe", "新北市", "永和區", "新北市永和區")
        create_location("banqiao", "新北市", "板橋區", "新北市板橋區")
        create_location("daan", "臺北市", "大安區", "臺北市大安區")
        create_weather(
            yonghe.id,
            start_time=datetime(2099, 12, 23, 6, tzinfo=UTC),
            end_time=datetime(2099, 12, 23, 9, tzinfo=UTC),
            fetched_at=datetime.now(UTC) - timedelta(hours=1),
            weather_condition="多雲",
            weather_emoji="☁️",
            precipitation_probability=30,
            min_temperature=18,
            max_temperature=21,
        )

        response = client.get(FORECASTS_URL, params={"county": "新北市"})

        assert response.status_code == 200
        assert response.json() == {
            "locations": [
                {
                    "county": "新北市",
                    "district": "永和區",
                    "full_name": "新北市永和區",
                    "forecast": [
                        {
                            "start_time": "2099-12-23T06:00:00Z",
                            "end_time": "2099-12-23T09:00:00Z",
                            "weather_condition": "多雲",
                            "weather_emoji": "☁️",
                            "precipitation_probability": 30,
                            "min_temperature": 18,
                            "max_temperature": 21,
                        }
                    ],
                },
                {
                    "county": "新北市",
                    "district": "板橋區",
                    "full_name": "新北市板橋區",
                    "forecast": [],
                },
            ]
        }

    def test_get_forecasts_location_names(
        self, client: TestClient, create_location: Callable[..., Location]
    ) -> None:
        """Return named Locations once each in request order, and skip unknown names."""
        create_location("daan", "臺北市", "大安區", "臺北市大安區")
        create_location("yonghe", "新北市", "永和區", "新北市永和區")
        create_location("banqiao", "新北市", "板橋區", "新北市板橋區")

        response = client.get(
            FORECASTS_URL,
            params={"location": ["新北市永和區", "不存在", "臺北市大安區", "新北市永和區"]},
        )

        assert response.status_code == 200
        full_names = [location["full_name"] for location in response.json()["locations"]]
        assert full_names == ["新北市永和區", "臺北市大安區"]

    def test_get_forecasts_only_unknown_locations(self, client: TestClient) -> None:
        """Skip unknown Locations even when nothing remains."""
        response = client.get(FORECASTS_URL, params={"location": "不存在"})

        assert response.status_code == 200
        assert response.json() == {"locations": []}

    def test_get_forecasts_unknown_county(self, client: TestClient) -> None:
        """Report an unknown county as not found."""
        response = client.get(FORECASTS_URL, params={"county": "不存在"})

        assert response.status_code == 404

    @pytest.mark.parametrize(
        ("params", "expected_status"),
        [
            ({}, 422),
            ({"county": "臺北市", "location": "臺北市大安區"}, 422),
            ({"location": ["臺北市大安區"] * 21}, 422),
            ({"location": ["臺北市大安區"] * 20}, 200),
        ],
        ids=["missing", "both", "over_limit", "at_limit"],
    )
    def test_get_forecasts_parameter_rules(
        self, client: TestClient, params: dict[str, str | list[str]], expected_status: int
    ) -> None:
        """Require exactly one kind of parameter and at most 20 Locations."""
        response = client.get(FORECASTS_URL, params=params)

        assert response.status_code == expected_status

    def test_get_forecasts_latest_batch_per_location(
        self,
        client: TestClient,
        session: Session,
        create_location: Callable[..., Location],
    ) -> None:
        """Pick each Location's own latest batch, drop ended periods, sort, and cap at 8."""
        now = datetime.now(UTC)
        first = create_location("first", "臺北市", "大安區", "臺北市大安區")
        second = create_location("second", "臺北市", "信義區", "臺北市信義區")
        stale = create_location("stale", "臺北市", "中正區", "臺北市中正區")

        def _build_batch(location_id: int, condition: str, age_hours: float) -> list[Weather]:
            # Period -1 has already ended; inserting backwards proves that the API sorts
            fetched_at = now - timedelta(hours=age_hours)
            return [
                Weather(
                    location_id=location_id,
                    start_time=now + timedelta(hours=3 * index - 1),
                    end_time=now + timedelta(hours=3 * index + 2),
                    fetched_at=fetched_at,
                    weather_condition=condition,
                    weather_emoji="⛅",
                    precipitation_probability=20,
                    min_temperature=25,
                    max_temperature=index,
                    raw_description="Test weather data",
                )
                for index in range(9, -2, -1)
            ]

        session.add_all(
            [
                *_build_batch(first.id, "舊批次", age_hours=5),
                *_build_batch(first.id, "新批次", age_hours=1),
                *_build_batch(second.id, "較早的最新批次", age_hours=6.4),
                *_build_batch(stale.id, "過期批次", age_hours=6.6),
            ]
        )
        session.commit()

        response = client.get(FORECASTS_URL, params={"county": "臺北市"})

        assert response.status_code == 200
        periods = {
            location["full_name"]: [
                (period["weather_condition"], period["max_temperature"])
                for period in location["forecast"]
            ]
            for location in response.json()["locations"]
        }
        assert periods == {
            "臺北市大安區": [("新批次", index) for index in range(8)],
            "臺北市信義區": [("較早的最新批次", index) for index in range(8)],
            "臺北市中正區": [],
        }

    def test_get_forecasts_ignores_older_batch(
        self,
        client: TestClient,
        create_location: Callable[..., Location],
        create_weather: Callable[..., Weather],
    ) -> None:
        """Return no forecast when the latest batch has ended, even if an older one has not."""
        now = datetime.now(UTC)
        location = create_location("daan", "臺北市", "大安區", "臺北市大安區")
        for age_hours, end_time in [(5, now + timedelta(hours=2)), (1, now - timedelta(minutes=1))]:
            create_weather(
                location.id,
                start_time=end_time - timedelta(hours=3),
                end_time=end_time,
                fetched_at=now - timedelta(hours=age_hours),
            )

        response = client.get(FORECASTS_URL, params={"location": "臺北市大安區"})

        assert response.status_code == 200
        assert response.json()["locations"][0]["forecast"] == []

    def test_get_forecasts_compares_naive_utc(
        self, client: TestClient, create_location: Callable[..., Location]
    ) -> None:
        """Send times without a time zone, which SQLite ignores but PostgreSQL converts."""
        create_location("daan", "臺北市", "大安區", "臺北市大安區")
        times: list[datetime] = []

        def _collect_times(state: ORMExecuteState) -> None:
            assert isinstance(state.statement, ClauseElement)
            values = (state.statement.compile().params or {}).values()
            times.extend(value for value in values if isinstance(value, datetime))

        event.listen(Session, "do_orm_execute", _collect_times)
        try:
            response = client.get(FORECASTS_URL, params={"location": "臺北市大安區"})
        finally:
            event.remove(Session, "do_orm_execute", _collect_times)

        assert response.status_code == 200
        assert len(times) == 2
        assert all(time.tzinfo is None for time in times)

    def test_get_forecasts_null_fields(
        self,
        client: TestClient,
        create_location: Callable[..., Location],
        create_weather: Callable[..., Weather],
    ) -> None:
        """Keep missing values as null instead of inventing defaults."""
        location = create_location("daan", "臺北市", "大安區", "臺北市大安區")
        create_weather(
            location.id,
            start_time=datetime(2099, 1, 1, 0, tzinfo=UTC),
            end_time=datetime(2099, 1, 1, 3, tzinfo=UTC),
            weather_condition="晴",
            weather_emoji=None,
            precipitation_probability=None,
            min_temperature=None,
            max_temperature=None,
        )

        response = client.get(FORECASTS_URL, params={"location": "臺北市大安區"})

        assert response.status_code == 200
        assert response.json()["locations"][0]["forecast"] == [
            {
                "start_time": "2099-01-01T00:00:00Z",
                "end_time": "2099-01-01T03:00:00Z",
                "weather_condition": "晴",
                "weather_emoji": None,
                "precipitation_probability": None,
                "min_temperature": None,
                "max_temperature": None,
            }
        ]

    def test_get_forecasts_county_uses_two_read_queries(
        self,
        client: TestClient,
        session: Session,
    ) -> None:
        """Read a large county with one Location and one forecast query, and write nothing."""
        now = datetime.now(UTC)
        locations_to_add = [
            Location(
                geocode=f"k-{index}",
                county="高雄市",
                district=f"{index}區",
                full_name=f"高雄市{index}區",
            )
            for index in range(38)
        ]
        session.add_all(locations_to_add)
        session.flush()
        session.add_all(
            [
                Weather(
                    location_id=location.id,
                    start_time=now,
                    end_time=now + timedelta(hours=3),
                    fetched_at=now,
                    weather_condition="晴時多雲",
                    weather_emoji="⛅",
                    precipitation_probability=20,
                    min_temperature=25,
                    max_temperature=28,
                    raw_description="Test weather data",
                )
                for location in locations_to_add
            ]
        )
        session.commit()
        statements: list[str] = []

        with _watch_statements(statements.append):
            response = client.get(FORECASTS_URL, params={"county": "高雄市"})

        assert response.status_code == 200
        locations = response.json()["locations"]
        assert len(locations) == 38
        assert all(len(location["forecast"]) == 1 for location in locations)
        assert len(statements) == 2
        assert all(statement.startswith("SELECT") for statement in statements)

    def test_get_forecasts_cache_header(
        self, client: TestClient, create_location: Callable[..., Location]
    ) -> None:
        """Let clients reuse a successful response briefly, but not an error."""
        create_location("daan", "臺北市", "大安區", "臺北市大安區")

        response = client.get(FORECASTS_URL, params={"county": "臺北市"})
        not_found_response = client.get(FORECASTS_URL, params={"county": "不存在"})

        assert response.status_code == 200
        assert response.headers["Cache-Control"] == "public, max-age=60"
        assert not_found_response.status_code == 404
        assert "Cache-Control" not in not_found_response.headers

    def test_get_forecasts_database_error(self, create_location: Callable[..., Location]) -> None:
        """Report a failed forecast query as a server error, not as an empty forecast."""
        create_location("daan", "臺北市", "大安區", "臺北市大安區")

        def _fail_on_weather(statement: str) -> None:
            if "FROM weather" in statement:
                raise OperationalError(statement, {}, Exception("connection lost"))

        client = TestClient(app, raise_server_exceptions=False)
        with _watch_statements(_fail_on_weather):
            response = client.get(FORECASTS_URL, params={"county": "臺北市"})

        assert response.status_code == 500
        assert "Cache-Control" not in response.headers
