"""
tests/test_bookclub.py — BookClub

Regression tests for the two bugs fixed in this lab, plus the genre-streak
challenge. Both original bugs would have been caught by these tests:

  * Bug 1 (streak): calculate_streak counted started_at days, not finished_at
    days, so a user who finished a book every day still got a streak of 0.
  * Bug 2 (history order): get_reading_history ordered by started_at, so books
    came back in the wrong sequence when start order != finish order.
"""

from datetime import datetime, timedelta, timezone

from services import stats_service, reading_service


def _days_ago(days, hours=0):
    return datetime.now(timezone.utc) - timedelta(days=days, hours=hours)


def test_streak_counts_consecutive_finished_days(make_user, finish_book):
    """A user who finished a book on each of three consecutive days has a streak of 3."""
    user = make_user()
    finish_book(user, started_at=_days_ago(10), finished_at=_days_ago(0, hours=2))
    finish_book(user, started_at=_days_ago(11), finished_at=_days_ago(1))
    finish_book(user, started_at=_days_ago(12), finished_at=_days_ago(2))

    assert stats_service.calculate_streak(user.id) == 3


def test_streak_breaks_on_a_gap(make_user, finish_book):
    """A gap of more than one day ends the streak; only the recent run counts."""
    user = make_user()
    finish_book(user, started_at=_days_ago(10), finished_at=_days_ago(0))
    finish_book(user, started_at=_days_ago(11), finished_at=_days_ago(1))
    # gap here: nothing finished 2 or 3 days ago
    finish_book(user, started_at=_days_ago(12), finished_at=_days_ago(4))

    assert stats_service.calculate_streak(user.id) == 2


def test_streak_is_zero_when_last_finish_is_stale(make_user, finish_book):
    """If the most recent finish is more than a day old, the streak is 0."""
    user = make_user()
    finish_book(user, started_at=_days_ago(20), finished_at=_days_ago(8))

    assert stats_service.calculate_streak(user.id) == 0


def test_streak_is_zero_with_no_history(make_user):
    assert stats_service.calculate_streak(make_user().id) == 0


def test_history_is_ordered_most_recently_finished_first(make_user, finish_book):
    """
    Reading history comes back most-recently-finished first, even when the
    start order differs from the finish order.
    """
    user = make_user()
    # Started first, finished last.
    finish_book(
        user, title="Started First", started_at=_days_ago(30), finished_at=_days_ago(1)
    )
    # Started last, finished first.
    finish_book(
        user, title="Started Second", started_at=_days_ago(5), finished_at=_days_ago(3)
    )

    history = reading_service.get_reading_history(user.id)
    titles = [e.book.title for e in history]

    assert titles == ["Started First", "Started Second"]


def test_history_excludes_in_progress_books(make_user, make_book, db):
    """Books that have been started but not finished are not in history."""
    from models import ReadingEvent

    user = make_user()
    book = make_book(added_by=user.id)
    db.session.add(
        ReadingEvent(user_id=user.id, book_id=book.id, started_at=_days_ago(1))
    )
    db.session.commit()

    assert reading_service.get_reading_history(user.id) == []


def test_genre_streak_counts_only_matching_genre(make_user, finish_book):
    """
    Genre streak counts consecutive days with a finished book of that genre.
    Here sci-fi runs today + yesterday (2); the fantasy book two days ago does
    not extend the sci-fi streak.
    """
    user = make_user()
    finish_book(user, genre="sci-fi", started_at=_days_ago(10), finished_at=_days_ago(0))
    finish_book(user, genre="sci-fi", started_at=_days_ago(11), finished_at=_days_ago(1))
    finish_book(user, genre="fantasy", started_at=_days_ago(12), finished_at=_days_ago(2))

    assert stats_service.calculate_genre_streak(user.id, "sci-fi") == 2
    assert stats_service.calculate_genre_streak(user.id, "fantasy") == 0


def test_genre_streak_is_case_insensitive(make_user, finish_book):
    user = make_user()
    finish_book(user, genre="Sci-Fi", started_at=_days_ago(10), finished_at=_days_ago(0))
    assert stats_service.calculate_genre_streak(user.id, "sci-fi") == 1
