"""Time tracking domain logic: entries, balance calculation, missing dates and statistics."""

import uuid
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from enum import StrEnum

from temps.user_config import UserConfig
from temps.utils import parse_clock


class EventType(StrEnum):
    """Entry types. The values are stored in the database and must not change."""

    WORK = "Work"
    VACATION = "Vacation"
    PUBLIC_HOLIDAY = "Public / Company Holiday"
    SICK_LEAVE = "Sick Leave"
    OVERTIME_COMPENSATION = "Overtime Compensation"


@dataclass
class Entry:
    """
    One day in the timesheet (one row of the 'times' table).

    The expected minutes are stored per entry, so changing the user config later does not alter the balance of
    past entries. All expected values include the daily break: the break is accounted for by expecting more
    time at work instead of subtracting it from the clocked time.
    """

    date: date
    event_type: EventType
    clock_in: str | None = None
    clock_out: str | None = None
    break_time_minutes: int | None = None
    expected_total_minutes: int | None = None
    # Expected minutes of a regular work day at the time the entry was created, used when editing the entry
    expected_total_minutes_work_default: int | None = None
    actual_total_minutes: int | None = None
    day_balance_minutes: int | None = None
    uuid: str = field(default_factory=lambda: str(uuid.uuid4()))
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @property
    def day_of_week(self) -> str:
        return self.date.strftime("%A")

    @property
    def is_open(self) -> bool:
        """True for a work entry that is clocked in but not clocked out yet."""
        return self.event_type is EventType.WORK and self.clock_out is None

    def worked_minutes(self, now: datetime) -> int:
        """Minutes clocked so far: the actual minutes, or for an open entry of today the minutes since clock in."""
        if not self.is_open:
            return self.actual_total_minutes or 0
        if now.date() != self.date:
            return 0
        return max(now.hour * 60 + now.minute - (parse_clock(self.clock_in) or 0), 0)

    @property
    def leave_at(self) -> str | None:
        """HH:MM at which a work entry reaches a balance of ±0, or None if that is after midnight."""
        start = parse_clock(self.clock_in or "")
        if self.event_type is not EventType.WORK or start is None or self.expected_total_minutes is None:
            return None
        end = start + self.expected_total_minutes
        return f"{end // 60:02}:{end % 60:02}" if end < 24 * 60 else None


def minutes_between(clock_in: str, clock_out: str) -> int:
    """
    Returns the minutes between two HH:MM clock times on the same day.

    Raises:
    ValueError: If a time is invalid or the clock out time is not after the clock in time.
    """
    start, end = parse_clock(clock_in), parse_clock(clock_out)
    if start is None or end is None:
        raise ValueError(f"Invalid clock time: {clock_in!r} → {clock_out!r}")
    if end <= start:
        raise ValueError(f"Clock out time {clock_out} must be after clock in time {clock_in}")
    return end - start


def build_entry(
    entry_date: date,
    event_type: EventType,
    work_default_minutes: int,
    break_minutes: int,
    clock_in: str | None = None,
    clock_out: str | None = None,
    base: Entry | None = None,
) -> Entry:
    """
    Builds an entry with all derived values (expected / actual minutes and balance) filled in.

    Args:
    entry_date (date): Day of the entry.
    event_type (EventType): Type of the entry.
    work_default_minutes (int): Expected minutes of a regular work day, including the break.
    break_minutes (int): Break minutes included in work_default_minutes (stored for work entries only).
    clock_in (str | None): HH:MM clock in time, required for work entries.
    clock_out (str | None): HH:MM clock out time. Without it, a work entry is "open" (clocked in, no balance yet).
    base (Entry | None): Existing entry that is being edited (keeps its uuid and creation timestamp).

    Returns:
    entry (Entry): The new or updated entry.
    """
    entry = Entry(date=entry_date, event_type=event_type, expected_total_minutes_work_default=work_default_minutes)
    if base is not None:
        entry.uuid, entry.created_at = base.uuid, base.created_at
    if event_type is EventType.WORK:
        if clock_in is None or parse_clock(clock_in) is None:
            raise ValueError(f"Work entries need a valid clock in time, got {clock_in!r}")
        entry.clock_in, entry.clock_out = clock_in, clock_out
        entry.break_time_minutes = break_minutes
        entry.expected_total_minutes = work_default_minutes
        if clock_out is not None:
            entry.actual_total_minutes = minutes_between(clock_in, clock_out)
            entry.day_balance_minutes = entry.actual_total_minutes - work_default_minutes
    elif event_type is EventType.OVERTIME_COMPENSATION:
        # A day off paid with overtime costs one full work day
        entry.expected_total_minutes = work_default_minutes
        entry.day_balance_minutes = -work_default_minutes
    # Vacation, public holidays and sick leave are neutral: no expected time, no balance
    return entry


def new_entry(
    entry_date: date,
    event_type: EventType,
    user_config: UserConfig,
    clock_in: str | None = None,
    clock_out: str | None = None,
) -> Entry:
    """Builds a new entry based on the current user config."""
    return build_entry(
        entry_date,
        event_type,
        work_default_minutes=round(user_config.expected_daily_total_minutes),
        break_minutes=user_config.daily_break_minutes,
        clock_in=clock_in,
        clock_out=clock_out,
    )


def edited_entry(
    entry: Entry,
    event_type: EventType,
    user_config: UserConfig,
    clock_in: str | None = None,
    clock_out: str | None = None,
) -> Entry:
    """
    Rebuilds an existing entry with a new type / times. The work day default stored with the entry is used,
    not the current user config, so a config change does not retroactively change past entries.
    """
    work_default = entry.expected_total_minutes_work_default
    if work_default is None:
        work_default = round(user_config.expected_daily_total_minutes)
    break_minutes = entry.break_time_minutes
    if break_minutes is None:
        break_minutes = user_config.daily_break_minutes
    return build_entry(entry.date, event_type, work_default, break_minutes, clock_in, clock_out, base=entry)


def missing_dates(user_config: UserConfig, existing: set[date], today: date) -> list[date]:
    """
    Returns all work days from the start date up to and including today without an entry, oldest first.

    Args:
    user_config (UserConfig): Provides the start date and the work days.
    existing (set[date]): Dates that already have an entry.
    today (date): Last date to consider (entries for future days are not allowed).

    Returns:
    dates (list[date]): Missing dates in ascending order.
    """
    days = (today - user_config.start_date).days + 1
    candidates = (user_config.start_date + timedelta(days=offset) for offset in range(max(days, 0)))
    return [day for day in candidates if day.strftime("%A") in user_config.work_days and day not in existing]


class PunchClockError(Exception):
    """Raised when clocking in / out is not possible (e.g. already clocked in, no work day)."""


def entry_for(entries: list[Entry], day: date) -> Entry | None:
    return next((entry for entry in entries if entry.date == day), None)


def clock_in(entries: list[Entry], user_config: UserConfig, day: date, time: str) -> Entry:
    """
    Creates an open work entry for `day`, clocked in at `time`.

    Raises:
    PunchClockError: If the day is not a work day or already has an entry.
    """
    existing = entry_for(entries, day)
    if existing is not None and existing.is_open:
        raise PunchClockError(f"Already clocked in since {existing.clock_in}.")
    if existing is not None:
        raise PunchClockError(f"There already is an entry for {day.isoformat()} ({existing.event_type}).")
    if day.strftime("%A") not in user_config.work_days:
        raise PunchClockError(f"{day:%A} is not one of your work days.")
    return new_entry(day, EventType.WORK, user_config, clock_in=time)


def clock_out(entries: list[Entry], user_config: UserConfig, day: date, time: str) -> Entry:
    """
    Completes the open work entry of `day` with clock out time `time`.

    Raises:
    PunchClockError: If there is no open entry for the day or the time is not after the clock in time.
    """
    existing = entry_for(entries, day)
    if existing is None or not existing.is_open:
        raise PunchClockError(f"You are not clocked in on {day.isoformat()}.")
    try:
        return edited_entry(existing, EventType.WORK, user_config, existing.clock_in, time)
    except ValueError as e:
        raise PunchClockError(f"{e}.") from e


def stale_open_entries(entries: list[Entry], today: date) -> list[Entry]:
    """Open entries of past days (clocked in, but forgot to clock out)."""
    return [entry for entry in entries if entry.is_open and entry.date < today]


def week_progress(entries: list[Entry], user_config: UserConfig, now: datetime) -> tuple[int, int]:
    """
    Returns (clocked minutes, target minutes) for the current week (Monday - Sunday), including the time since
    clocking in for an open entry of today. Work days without an entry count with the default expected minutes;
    days off (vacation, holidays, sick leave, overtime compensation) do not count towards the target.
    """
    monday = now.date() - timedelta(days=now.weekday())
    week = [monday + timedelta(days=offset) for offset in range(7)]
    by_date = {entry.date: entry for entry in entries if monday <= entry.date <= week[-1]}
    worked = sum(entry.worked_minutes(now) for entry in by_date.values() if entry.event_type is EventType.WORK)
    target = 0
    for day in week:
        entry = by_date.get(day)
        if entry is None:
            if day.strftime("%A") in user_config.work_days:
                target += round(user_config.expected_daily_total_minutes)
        elif entry.event_type is EventType.WORK:
            target += entry.expected_total_minutes or 0
    return worked, target


def balance_trend(entries: list[Entry], today: date, weeks: int = 12) -> list[int]:
    """Cumulative balance at the end of each of the last `weeks` weeks (the last value is the current balance)."""
    current_sunday = today + timedelta(days=6 - today.weekday())
    ends = [current_sunday - timedelta(weeks=offset) for offset in reversed(range(weeks))]
    closed = [entry for entry in entries if not entry.is_open]
    return [sum(entry.day_balance_minutes or 0 for entry in closed if entry.date <= end) for end in ends]


def usual_times(entries: list[Entry], recent: int = 40) -> tuple[str | None, str | None]:
    """
    Returns the most common clock in and clock out time of the most recent completed work entries, used as
    defaults for new entries. (None, None) if there are no work entries yet.
    """
    work = sorted(
        (entry for entry in entries if entry.event_type is EventType.WORK and entry.clock_in and entry.clock_out),
        key=lambda entry: entry.date,
    )[-recent:]
    if not work:
        return None, None
    clock_in = Counter(entry.clock_in for entry in work).most_common(1)[0][0]
    clock_out = Counter(entry.clock_out for entry in work).most_common(1)[0][0]
    return clock_in, clock_out


@dataclass
class Stats:
    total_entries: int
    missing: list[date]
    counts: dict[EventType, int]
    total_balance_minutes: int
    total_worked_minutes: int
    total_expected_minutes: int

    def share(self, event_type: EventType) -> float:
        """Share (0..100) of entries of the given type. 0 if there are no entries."""
        return self.counts[event_type] / self.total_entries * 100 if self.total_entries else 0.0


def summarize(entries: list[Entry], user_config: UserConfig, today: date) -> Stats:
    """
    Computes the statistics shown on the stats screen and in the export. Open entries (clocked in, not yet
    clocked out) count as entries, but not towards the time totals and the balance.
    """
    counter = Counter(entry.event_type for entry in entries)
    closed = [entry for entry in entries if not entry.is_open]
    return Stats(
        total_entries=len(entries),
        missing=missing_dates(user_config, {entry.date for entry in entries}, today),
        counts={event_type: counter.get(event_type, 0) for event_type in EventType},
        total_balance_minutes=sum(entry.day_balance_minutes or 0 for entry in closed),
        total_worked_minutes=sum(entry.actual_total_minutes or 0 for entry in closed),
        total_expected_minutes=sum(entry.expected_total_minutes or 0 for entry in closed),
    )
