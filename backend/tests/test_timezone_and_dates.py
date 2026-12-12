from __future__ import annotations

from datetime import date, datetime, time, timezone

from app.utils.datetime_utils import (
    combine_local_to_utc,
    compute_next_recurrence,
    compute_reminder_time,
    utc_to_local,
)


def test_timezone_conversions_winter_and_dst():
    # America/New_York in January is EST (UTC-5): 4:00 PM EST == 21:00 UTC
    winter_utc = combine_local_to_utc(date(2026, 1, 15), time(16, 0), "America/New_York")
    assert winter_utc == datetime(2026, 1, 15, 21, 0, tzinfo=timezone.utc)

    # America/New_York in July is EDT (UTC-4): 4:00 PM EDT == 20:00 UTC
    summer_utc = combine_local_to_utc(date(2026, 7, 15), time(16, 0), "America/New_York")
    assert summer_utc == datetime(2026, 7, 15, 20, 0, tzinfo=timezone.utc)

    # Round trip back to Asia/Tokyo (UTC+9)
    tokyo_local = utc_to_local(winter_utc, "Asia/Tokyo")
    assert tokyo_local.date() == date(2026, 1, 16)
    assert tokyo_local.hour == 6


def test_reminder_offset_computation():
    due_utc = datetime(2026, 12, 15, 21, 0, tzinfo=timezone.utc)  # 4:00 PM EST
    one_hour = compute_reminder_time(due_utc, 60)
    assert one_hour == datetime(2026, 12, 15, 20, 0, tzinfo=timezone.utc)  # 3:00 PM EST

    fifteen_min = compute_reminder_time(due_utc, 15)
    assert fifteen_min == datetime(2026, 12, 15, 20, 45, tzinfo=timezone.utc)

    at_time = compute_reminder_time(due_utc, 0)
    assert at_time == due_utc


def test_recurrence_rules():
    start = date(2026, 12, 11)  # Friday
    assert compute_next_recurrence(start, "daily") == date(2026, 12, 12)
    assert compute_next_recurrence(start, "weekdays") == date(2026, 12, 14)  # Skips weekend to Monday
    assert compute_next_recurrence(start, "weekly") == date(2026, 12, 18)
    assert compute_next_recurrence(start, "monthly") == date(2027, 1, 11)
    assert compute_next_recurrence(start, "FREQ=WEEKLY;INTERVAL=2") == date(2026, 12, 25)
