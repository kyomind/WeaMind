"""User service logic."""

from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.user.models import User, UserQuery
from app.weather.models import Location


def get_user_by_line_id(session: Session, line_user_id: str) -> User | None:
    """Get a user by LINE user ID."""
    return session.query(User).filter(User.line_user_id == line_user_id).first()


def create_user_if_not_exists(session: Session, line_user_id: str) -> User:
    """
    Create a user if not exists, or reactivate if exists but inactive.

    Args:
        session: database Session object
        line_user_id: LINE user ID

    Returns:
        The user model (either created or reactivated)
    """
    existing_user = get_user_by_line_id(session, line_user_id)

    if existing_user:
        # Reactivate if the user exists but is inactive
        if not existing_user.is_active:
            existing_user.is_active = True
            session.commit()
            session.refresh(existing_user)
        return existing_user
    else:
        # Create new user
        user = User(line_user_id=line_user_id, is_active=True)
        session.add(user)
        session.commit()
        session.refresh(user)
        return user


def deactivate_user(session: Session, line_user_id: str) -> User | None:
    """
    Soft delete (deactivate) a user by LINE user ID.

    Args:
        session: database Session object
        line_user_id: LINE user ID

    Returns:
        The deactivated user model or None if not found
    """
    user = get_user_by_line_id(session, line_user_id)
    if user:
        user.is_active = False
        session.commit()
        session.refresh(user)
        return user
    return None


def get_location_by_county_district(
    session: Session, county: str, district: str
) -> Location | None:
    """
    Get location by county and district.

    Args:
        session: database Session object
        county: county name (e.g., "新北市")
        district: district name (e.g., "永和區")

    Returns:
        The Location model or None if not found
    """
    return (
        session.query(Location)
        .filter(Location.county == county, Location.district == district)
        .first()
    )


def set_user_location(
    session: Session, line_user_id: str, location_type: str, county: str, district: str
) -> tuple[bool, str, Location | None]:
    """
    Set user's home or work location.

    Args:
        session: database Session object
        line_user_id: LINE user ID
        location_type: "home" or "work"
        county: county name
        district: district name

    Returns:
        Tuple of (success, message, location)
    """
    # Validate location_type
    if location_type not in ["home", "work"]:
        return False, "無效的地點類型", None

    # Get or create user
    user = get_user_by_line_id(session, line_user_id)
    if not user:
        # Auto-create user for LIFF users (they must be authenticated by LINE)
        user = create_user_if_not_exists(session, line_user_id)

    # Get location
    location = get_location_by_county_district(session, county, district)
    if not location:
        return False, "地點不存在", None

    # Update user location
    if location_type == "home":
        user.home_location_id = location.id
    else:  # work
        user.work_location_id = location.id

    session.commit()
    session.refresh(user)

    return True, "地點設定成功", location


def get_recent_queries(session: Session, user_id: int, limit: int = 5) -> list[Location]:
    """
    Get user's recent query locations, excluding home/work locations.

    Args:
        session: database Session object
        user_id: internal user ID
        limit: maximum number of recent queries to return

    Returns:
        List of Location objects for recent queries
    """
    # Get user's home and work location IDs for exclusion
    user = session.query(User).filter(User.id == user_id).first()
    if not user:
        return []

    excluded_location_ids = [
        location_id
        for location_id in (user.home_location_id, user.work_location_id)
        if location_id is not None
    ]

    # Keep the newest query per location in the database so heavily repeated
    # locations cannot push older distinct locations out of the result.
    query = (
        session.query(UserQuery.location_id)
        .filter(UserQuery.user_id == user_id)
        .group_by(UserQuery.location_id)
        .order_by(desc(func.max(UserQuery.query_time)))
    )
    if excluded_location_ids:
        query = query.filter(~UserQuery.location_id.in_(excluded_location_ids))
    location_ids = [row[0] for row in query.limit(limit)]

    if not location_ids:
        return []

    locations = session.query(Location).filter(Location.id.in_(location_ids)).all()
    location_dict = {location.id: location for location in locations}
    return [
        location_dict[location_id] for location_id in location_ids if location_id in location_dict
    ]
