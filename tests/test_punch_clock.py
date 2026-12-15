from datetime import date, datetime

import pytest

from temps import cli, database, timesheet, user_config
from temps.timesheet import EventType, PunchClockError

MONDAY = date(2025, 6, 2)


@pytest.fixture
def setup(user_cfg, monkeypatch, capsys):
    """Initialized database + config; returns a function to set the current time."""
    user_config.save(user_cfg)
    database.initialize()

    def set_now(value: datetime):
        monkeypatch.setattr(cli, "now", lambda: value)

    set_now(datetime(2025, 6, 2, 8, 12))
    return set_now


def run(*argv) -> int:
    return cli.main(list(argv))


def test_open_entry(user_cfg):
    entry = timesheet.clock_in([], user_cfg, MONDAY, "08:12")
    assert entry.is_open and entry.leave_at == "16:57"
    assert entry.day_balance_minutes is None and entry.actual_total_minutes is None
    assert entry.worked_minutes(datetime(2025, 6, 2, 10, 0)) == 108
    assert entry.worked_minutes(datetime(2025, 6, 3, 10, 0)) == 0
    # open entries do not count towards totals yet
    stats = timesheet.summarize([entry], user_cfg, MONDAY)
    assert stats.total_entries == 1 and stats.total_balance_minutes == 0 and stats.total_expected_minutes == 0


def test_leave_after_midnight(user_cfg):
    assert timesheet.clock_in([], user_cfg, MONDAY, "18:00").leave_at is None


def test_clock_in_rules(user_cfg):
    entry = timesheet.clock_in([], user_cfg, MONDAY, "08:00")
    with pytest.raises(PunchClockError, match="Already clocked in since 08:00"):
        timesheet.clock_in([entry], user_cfg, MONDAY, "09:00")
    vacation = timesheet.new_entry(MONDAY, EventType.VACATION, user_cfg)
    with pytest.raises(PunchClockError, match="already is an entry"):
        timesheet.clock_in([vacation], user_cfg, MONDAY, "09:00")
    with pytest.raises(PunchClockError, match="Saturday is not one of your work days"):
        timesheet.clock_in([], user_cfg, date(2025, 6, 7), "09:00")


def test_clock_out_rules(user_cfg):
    with pytest.raises(PunchClockError, match="not clocked in"):
        timesheet.clock_out([], user_cfg, MONDAY, "17:00")
    entry = timesheet.clock_in([], user_cfg, MONDAY, "08:00")
    with pytest.raises(PunchClockError, match="must be after"):
        timesheet.clock_out([entry], user_cfg, MONDAY, "07:00")
    done = timesheet.clock_out([entry], user_cfg, MONDAY, "17:00")
    assert not done.is_open and done.day_balance_minutes == 15 and done.uuid == entry.uuid


def test_in_and_out_commands(setup, capsys):
    assert run("in") == 0
    assert "Clocked in at 08:12 · leave at 16:57" in capsys.readouterr().out
    assert run("in") == 1
    assert "Already clocked in" in capsys.readouterr().out

    setup(datetime(2025, 6, 2, 17, 30))
    assert run("status", "--short") == 0
    assert "in since 08:12" in capsys.readouterr().out

    assert run("out") == 0
    out = capsys.readouterr().out
    assert "Clocked out at 17:30" in out and "worked 9h 18min" in out and "+33min" in out
    (entry,) = database.fetch_entries()
    assert entry.clock_out == "17:30" and entry.day_balance_minutes == 33


def test_explicit_times(setup, capsys):
    assert run("in", "07:45") == 0
    assert run("out", "16:30") == 0
    (entry,) = database.fetch_entries()
    assert (entry.clock_in, entry.clock_out, entry.day_balance_minutes) == ("07:45", "16:30", 0)


def test_invalid_time_argument(setup, capsys):
    with pytest.raises(SystemExit) as exc:
        run("in", "25:00")
    assert exc.value.code == 2


def test_commands_work_without_terminal(setup, monkeypatch, capsys):
    monkeypatch.setattr(cli.sys, "stdin", None)
    assert run("status", "-s") == 0
    assert "not clocked in yet" in capsys.readouterr().out


def test_commands_need_a_config(monkeypatch, capsys):
    assert run("status") == 1
    assert "Run `temps` once" in capsys.readouterr().out


def test_status_warns_about_forgotten_clock_out(setup, capsys):
    assert run("in", "08:00") == 0
    setup(datetime(2025, 6, 3, 9, 0))
    assert run("status", "-s") == 0
    assert "Not clocked out on 2025-06-02" in capsys.readouterr().out


def test_open_entry_panel(user_cfg):
    from rich.console import Console

    from temps import tui

    console = Console(width=100, record=True)
    console.print(tui.entry_panel(timesheet.clock_in([], user_cfg, MONDAY, "08:12")))
    text = console.export_text()
    assert "since 08:12" in text and "16:57 for ±0" in text and "None" not in text
