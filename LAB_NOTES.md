# BookClub — Lab Notes

Work log for Tinker 5: BookClub. Two bugs fixed, four optional challenges attempted.

## The mental map (Milestone 1)

Request → route → service → service → model:

```
GET /stats/<user_id>
  routes/stats.py  get_stats()
    → stats_service.calculate_streak()   ┐
    → stats_service.books_this_month()   ├─ all call →
    → stats_service.total_pages_read()   ┘  reading_service.get_reading_history()
                                              → ReadingEvent query (models.py)
```

`ReadingEvent` has two date fields: `started_at` (always set, `nullable=False`) and
`finished_at` (`None` while a book is in progress). The `UniqueConstraint(user_id, book_id)`
means a user can have at most one event per book — you can't finish the same book twice.
`get_reading_history()` filters to `finished_at IS NOT NULL`, so every event it returns has a
real finish date. `User.reading_streak` exists as a column but the stats endpoint recomputes the
streak live — it never reads that column.

## Milestone 2 — reproducing (alex)

Before the fixes, `GET /stats/<alex>` returned `reading_streak: 0` while `books_this_month` (3) and
`total_pages_read` (814) were correct. Because all three stats call the same
`get_reading_history()`, two being right proved the shared dependency was fine — the streak bug had
to live *inside* `calculate_streak()`. Separately, `GET /reading/history/<alex>` came back
oldest-finished-first, contradicting the route's "most recently finished first" promise. Two
independent bugs, two paths.

Expected streak from the finish dates alone: alex finished a book ~3 h ago, 1 day ago, and 2 days
ago → **3**.

## Bug 1 — the streak (Milestone 3)

- **The docstring says:** streak counts consecutive days on which the user *finished* a book.
- **The code did:** built the date set from `e.started_at.date()`.
- **The bug was on:** `services/stats_service.py`, the `dates = {...}` comprehension.
- **The fix:** `started_at` → `finished_at`.

A logic bug: the function ran fine and returned a number — just the wrong number. `started_at` is a
real, always-set date field, so the code compiled and produced plausible output. That's why reading
the docstring as a contract is more reliable than scanning for something that "looks wrong."

## Bug 2 — the history order (Milestone 4)

- **The docstring says:** returns events "ordered by finished_at descending."
- **The code did:** `.order_by(ReadingEvent.started_at.desc())`.
- **The bug was on:** `services/reading_service.py`, the `order_by` clause of `get_reading_history()`.
- **The fix:** `started_at` → `finished_at`.

A display bug: every value was correct (right books, right dates) — only the *sort* was wrong. It
looks like Bug 1 (same wrong field), but it's a different category, which is why it needs a
different diagnosis (look at the ordering, not the computation).

Verified after both fixes: alex streak 3; history most-recently-finished first; priya streak 0 with
history in the right order; marcus streak 0. `books_this_month` and `total_pages_read` unchanged.

## Discussion prompts

1. **Verification found Bug 2.** Confirming the streak was now 3 wasn't the end — checking the
   history endpoint again surfaced a second, unrelated defect. Stopping at "the reported symptom is
   gone" would have shipped Bug 2.
2. **Codebase-wide search for `started_at`?** Worth a *look*, not a blind replace: `started_at` is
   the correct field in `get_currently_reading()` and `start_reading()`. A find-and-replace would
   introduce new bugs. The pattern is a hint about where to read, not a fix to apply mechanically.
3. **Read-first vs. run-with-logging.** Reading was faster here because the docstrings pinned down
   intended behavior and the bugs were single wrong fields — a contract mismatch you can *see*.
   Logging wins when behavior depends on runtime data you can't predict (which branch runs, what an
   external call returns).

Root-cause question: both bugs used `started_at` where `finished_at` was needed, but they are **not**
the same root cause — one is a wrong computed value (logic), the other correct data in the wrong
order (display). Same typo-shaped mistake, two different failure categories.

---

## Optional challenges

### 1. Timezone-consistent streak

`calculate_streak()` now takes an optional `tz` (default UTC) and resolves both the stored
timestamps and "today" in that single zone (`services/stats_service.py`, helpers `_local_date` /
`_streak_from_dates`). Stored timestamps are UTC; SQLite returns them naive, so a missing `tzinfo`
is treated as UTC before conversion. This fixes the 11:58 PM edge case: a book finished late at
night in the user's local zone is counted on the user's local day, not bumped to the next UTC day.
The original code mixed frames — `finished_at.date()` (UTC) compared against `date.today()`
(server-local) — which could miscount near midnight.

### 2. Genre streak

Added `calculate_genre_streak(user_id, genre, tz=UTC)` (case-insensitive genre match, shares the
streak helper) and the route `GET /stats/<user_id>/genre-streak/<genre>`.

**Result against the seed data — the longest genre streak for alex is `sci-fi` (2):** he finished
*The Left Hand of Darkness* (sci-fi) today and *Parable of the Sower* (sci-fi) yesterday.
*Giovanni's Room* (literary fiction) was finished two days ago, so literary fiction is a stale
streak of 0.

### 3. Tests

`tests/test_bookclub.py` (+ `tests/conftest.py`), pytest against an in-memory SQLite DB. Covers both
regressions: a 3-consecutive-day streak asserts `== 3`, and a user whose start order differs from
finish order asserts history comes back most-recently-finished first. Plus gap/empty/stale streak
cases and genre-streak cases. `python -m pytest tests/` → 8 passed.

### 4. Audit of the other two stats

Both were *correct by design* on the seed data but each has an edge case:

- **`books_this_month()`** — same latent timezone bug as the original streak: it compares
  `e.finished_at` (UTC) against `date.today()` (server-local). On the first day of a month, a book
  finished the previous night at 11:58 PM local, in a zone behind UTC, is stored with a UTC
  timestamp that rolls into the new month — so it's counted in the wrong month (or dropped from the
  intended one). The fix mirrors challenge 1: resolve both the event date and "today" in one zone.
- **`total_pages_read()`** — `sum(e.book.pages for e in events)`. `pages` is `nullable=False` so
  `None` can't sneak in, but a book seeded with `pages = 0` contributes nothing and the total is
  silently low with no error — "correct by coincidence" only because no seed book has 0 pages. It
  also assumes a finished book means every page was read, which the data model doesn't actually
  guarantee.
