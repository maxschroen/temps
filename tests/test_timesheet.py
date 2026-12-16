from dataclasses import replace
from datetime import date

import pytest

from temps import timesheet
from temps.timesheet import EventType

DAY = date(2025, 6, 2)  # Monday


def test_work_entry(user_cfg):
    entry = timesheet.new_entry(DAY, EventType.WORK, user_cfg, "07:30", "16:45")
    assert entry.day_of_week == "Monday"
    assert entry.break_time_minutes == 45
    assert entry.expected_total_minutes == entry.expected_total_minutes_work_default == 525
    assert entry.actual_total_minutes == 555
    assert entry.day_balance_minutes == 30


def test_exact_day_has_zero_balance(user_cfg):
    assert timesheet.new_entry(DAY, EventType.WORK, user_cfg, "08:30", "17:15").day_balance_minutes == 0


def test_overtime_compensation_costs_a_work_day(user_cfg):
    entry = timesheet.new_entry(DAY, EventType.OVERTIME_COMPENSATION, user_cfg)
    assert entry.expected_total_minutes == 525
    assert entry.day_balance_minutes == -525
    assert entry.break_time_minutes is None and entry.actual_total_minutes is None


@pytest.mark.parametrize("event_type", [EventType.VACATION, EventType.PUBLIC_HOLIDAY, EventType.SICK_LEAVE])
def test_days_off_are_neutral(user_cfg, event_type):
    entry = timesheet.new_entry(DAY, event_type, user_cfg)
    assert entry.expected_total_minutes is None and entry.day_balance_minutes is None
    assert entry.expected_total_minutes_work_default == 525


def test_work_entry_needs_valid_times(user_cfg):
    with pytest.raises(ValueError):
        timesheet.new_entry(DAY, EventType.WORK, user_cfg)
    with pytest.raises(ValueError):
        timesheet.new_entry(DAY, EventType.WORK, user_cfg, "17:00", "08:00")


def test_editing_vacation_into_work_uses_the_work_default(user_cfg):
    # Used to compute the balance from the old (NULL) expected minutes of the vacation entry
    vacation = timesheet.new_entry(DAY, EventType.VACATION, user_cfg)
    edited = timesheet.edited_entry(vacation, EventType.WORK, user_cfg, "08:00", "17:00")
    assert edited.uuid == vacation.uuid
    assert edited.expected_total_minutes == 525
    assert edited.day_balance_minutes == 540 - 525
    assert edited.break_time_minutes == 45


def test_editing_keeps_the_values_stored_with_the_entry(user_cfg):
    # The config changed since the entry was created: the entry keeps its own work default and break
    entry = timesheet.new_entry(DAY, EventType.WORK, user_cfg, "08:00", "17:00")
    changed_cfg = replace(user_cfg, weekly_work_minutes=1200.0, daily_break_minutes=30)
    edited = timesheet.edited_entry(entry, EventType.WORK, changed_cfg, "08:00", "16:00")
    assert edited.expected_total_minutes == 525 and edited.break_time_minutes == 45
    assert edited.day_balance_minutes == 480 - 525


def test_editing_work_into_vacation_clears_work_values(user_cfg):
    entry = timesheet.new_entry(DAY, EventType.WORK, user_cfg, "08:00", "17:00")
    edited = timesheet.edited_entry(entry, EventType.VACATION, user_cfg)
    assert edited.clock_in is None and edited.break_time_minutes is None and edited.day_balance_minutes is None
    assert edited.expected_total_minutes_work_default == 525


def test_missing_dates_only_counts_work_days(user_cfg):
    cfg = replace(user_cfg, start_date=date(2025, 6, 6))  # Friday
    existing = {date(2025, 6, 9)}
    assert timesheet.missing_dates(cfg, existing, today=date(2025, 6, 10)) == [date(2025, 6, 6), date(2025, 6, 10)]
    assert timesheet.missing_dates(cfg, set(), today=date(2025, 6, 1)) == []


def test_summarize(user_cfg):
    cfg = replace(user_cfg, start_date=DAY)
    entries = [
        timesheet.new_entry(DAY, EventType.WORK, cfg, "08:00", "17:00"),
        timesheet.new_entry(date(2025, 6, 3), EventType.OVERTIME_COMPENSATION, cfg),
        timesheet.new_entry(date(2025, 6, 4), EventType.VACATION, cfg),
    ]
    stats = timesheet.summarize(entries, cfg, today=date(2025, 6, 5))
    assert stats.total_entries == 3
    assert stats.missing == [date(2025, 6, 5)]
    assert stats.counts[EventType.WORK] == 1 and stats.counts[EventType.SICK_LEAVE] == 0
    assert stats.share(EventType.VACATION) == pytest.approx(100 / 3)
    assert stats.total_balance_minutes == 15 - 525
    assert stats.total_worked_minutes == 540
    assert stats.total_expected_minutes == 1050


def test_summarize_without_entries(user_cfg):
    # Used to raise ZeroDivisionError
    stats = timesheet.summarize([], user_cfg, today=date(2025, 5, 2))
    assert stats.total_entries == 0 and stats.share(EventType.WORK) == 0
    assert len(stats.missing) == 2


def test_usual_times_uses_the_most_common_recent_times(user_cfg):
    assert timesheet.usual_times([]) == (None, None)
    times = [("08:00", "17:00"), ("08:30", "17:00"), ("08:30", "17:15"), ("08:30", "17:00")]
    entries = [
        timesheet.new_entry(date(2025, 6, 2 + offset), EventType.WORK, user_cfg, clock_in, clock_out)
        for offset, (clock_in, clock_out) in enumerate(times)
    ]
    entries.append(timesheet.new_entry(date(2025, 6, 9), EventType.VACATION, user_cfg))
    assert timesheet.usual_times(entries) == ("08:30", "17:00")
    assert timesheet.usual_times(entries, recent=1) == ("08:30", "17:00")
    assert timesheet.usual_times(entries[:1]) == ("08:00", "17:00")
