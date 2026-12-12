from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dateutil.relativedelta import relativedelta


def ensure_utc(dt: datetime) -> datetime:
    """Ensure a datetime object is timezone-aware in UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def get_zone(tz_name: Optional[str]) -> ZoneInfo:
    if not tz_name:
        return ZoneInfo("UTC")
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        return ZoneInfo("UTC")


def is_valid_timezone(tz_name: str) -> bool:
    try:
        ZoneInfo(tz_name)
        return True
    except ZoneInfoNotFoundError:
        return False


def combine_local_to_utc(
    due_date: Optional[date],
    due_time: Optional[time],
    tz_name: str = "UTC",
) -> Optional[datetime]:
    """Combine a user-local date and optional time into a UTC datetime.

    If only `due_date` is provided without `due_time`, defaults to 09:00 local time
    so reminders and due-date ordering remain deterministic.
    """
    if due_date is None:
        return None
    tz = get_zone(tz_name)
    effective_time = due_time if due_time is not None else time(9, 0, 0)
    local_dt = datetime.combine(due_date, effective_time, tzinfo=tz)
    return local_dt.astimezone(timezone.utc)


def utc_to_local(dt: datetime, tz_name: str = "UTC") -> datetime:
    tz = get_zone(tz_name)
    return ensure_utc(dt).astimezone(tz)


def local_day_bounds_utc(
    target_date: Optional[date] = None, tz_name: str = "UTC"
) -> tuple[datetime, datetime]:
    """Return (start_of_day_utc, end_of_day_utc) for a local calendar day."""
    tz = get_zone(tz_name)
    if target_date is None:
        target_date = datetime.now(tz).date()
    start_local = datetime.combine(target_date, time(0, 0, 0), tzinfo=tz)
    end_local = start_local + timedelta(days=1)
    return start_local.astimezone(timezone.utc), end_local.astimezone(timezone.utc)


def compute_reminder_time(
    due_at_utc: datetime,
    offset_minutes: int,
) -> datetime:
    """Compute reminder trigger timestamp in UTC."""
    return ensure_utc(due_at_utc) - timedelta(minutes=max(0, offset_minutes))


def compute_next_recurrence(
    current_date: date,
    recurrence_rule: str,
) -> Optional[date]:
    """Compute next occurrence date for simple or RFC 5545-style recurrence rules."""
    if not recurrence_rule:
        return None
    rule = recurrence_rule.strip().lower()
    if rule in ("none", ""):
        return None

    # Parse simple keywords or FREQ=DAILY;INTERVAL=2 style rules
    freq = rule
    interval = 1
    if "freq=" in rule:
        parts = dict(
            part.split("=", 1) for part in rule.split(";") if "=" in part
        )
        freq = parts.get("freq", "")
        try:
            interval = max(1, int(parts.get("interval", "1")))
        except ValueError:
            interval = 1

    if freq == "daily":
        return current_date + timedelta(days=interval)
    if freq == "weekdays":
        nxt = current_date + timedelta(days=1)
        while nxt.weekday() >= 5:
            nxt += timedelta(days=1)
        return nxt
    if freq == "weekly":
        return current_date + timedelta(weeks=interval)
    if freq == "biweekly":
        return current_date + timedelta(weeks=2 * interval)
    if freq == "monthly":
        return current_date + relativedelta(months=interval)
    if freq == "yearly":
        return current_date + relativedelta(years=interval)
    return None


def greeting_for_timezone(tz_name: str = "UTC", now: Optional[datetime] = None) -> str:
    tz = get_zone(tz_name)
    local_now = (ensure_utc(now) if now else datetime.now(timezone.utc)).astimezone(tz)
    hour = local_now.hour
    if 5 <= hour < 12:
        return "Good morning"
    if 12 <= hour < 17:
        return "Good afternoon"
    if 17 <= hour < 22:
        return "Good evening"
    return "Good night"
