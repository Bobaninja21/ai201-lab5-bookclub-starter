"""
services/stats_service.py — BookClub

Computes reading statistics for a user: streak, books finished this month,
and total pages read.
"""

from datetime import date, datetime, timezone
from services import reading_service


def _local_date(dt: datetime, tz: timezone) -> date:
    """
    Convert a stored timestamp to a calendar date in the given timezone.

    Timestamps are stored in UTC. SQLite hands them back as naive datetimes,
    so a missing tzinfo is treated as UTC before converting. This keeps the
    "which day did it happen" question consistent regardless of where the
    server clock is: a book finished at 11:58 PM local time is counted on the
    user's local day, not on the following UTC day.
    """
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(tz).date()


def _streak_from_dates(dates: set[date], tz: timezone) -> int:
    """
    Given a set of calendar dates on which something happened, return the
    length of the current consecutive-day streak ending today or yesterday.

    Returns 0 if the set is empty or the most recent date is more than one
    day old (the streak has already broken).
    """
    if not dates:
        return 0

    ordered = sorted(dates, reverse=True)
    today = datetime.now(tz).date()

    # Streak must start from today or yesterday — otherwise it has already broken.
    if (today - ordered[0]).days > 1:
        return 0

    streak = 1
    for i in range(len(ordered) - 1):
        if (ordered[i] - ordered[i + 1]).days == 1:
            streak += 1
        else:
            break

    return streak


def calculate_streak(user_id: str, tz: timezone = timezone.utc) -> int:
    """
    Calculate a user's current reading streak in consecutive days.

    A streak is the number of consecutive calendar days on which the user
    finished at least one book, counting back from today (or yesterday, if
    nothing has been finished today yet).

    Returns 0 if the user has no reading history or if there is a gap of
    more than one day since their most recent finished book.

    Args:
        user_id: ID of the user.
        tz:      Timezone in which "a calendar day" is measured. Stored
                 timestamps (UTC) and "today" are both resolved in this zone
                 so the count is internally consistent. Defaults to UTC.

    Returns:
        The streak count as an integer.
    """
    events = reading_service.get_reading_history(user_id)
    dates = {_local_date(e.finished_at, tz) for e in events}
    return _streak_from_dates(dates, tz)


def calculate_genre_streak(user_id: str, genre: str, tz: timezone = timezone.utc) -> int:
    """
    Calculate a user's current reading streak for a specific genre.

    Like calculate_streak, but only counts days on which the user finished at
    least one book of the given genre. Genre matching is case-insensitive.

    Args:
        user_id: ID of the user.
        genre:   Genre to count (e.g. "sci-fi").
        tz:      Timezone in which "a calendar day" is measured. Defaults to UTC.

    Returns:
        The genre streak count as an integer.
    """
    events = reading_service.get_reading_history(user_id)
    target = genre.strip().lower()
    dates = {
        _local_date(e.finished_at, tz)
        for e in events
        if e.book.genre and e.book.genre.lower() == target
    }
    return _streak_from_dates(dates, tz)


def books_this_month(user_id: str) -> int:
    """
    Count the number of books the user finished in the current calendar month.

    Args:
        user_id: ID of the user.

    Returns:
        Count of books finished this month.
    """
    events = reading_service.get_reading_history(user_id)
    today = date.today()
    return sum(
        1
        for e in events
        if e.finished_at.year == today.year and e.finished_at.month == today.month
    )


def total_pages_read(user_id: str) -> int:
    """
    Sum the page counts of all books the user has finished.

    Args:
        user_id: ID of the user.

    Returns:
        Total pages read as an integer.
    """
    events = reading_service.get_reading_history(user_id)
    return sum(e.book.pages for e in events)
