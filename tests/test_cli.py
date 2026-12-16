import io
from datetime import date

import pytest
from rich.console import Console

from temps import cli, config, database, prompts, timesheet, tui, user_config
from temps.timesheet import EventType


@pytest.fixture
def console(monkeypatch):
    recording = Console(width=100, record=True, file=io.StringIO())
    monkeypatch.setattr(tui, "console", recording)
    monkeypatch.setattr(prompts, "press_enter", lambda: None)
    return recording


@pytest.fixture
def answers(monkeypatch):
    """Replaces the interactive prompts with a queue of scripted answers."""
    queue = []

    def answer(*args, **kwargs):
        value = queue.pop(0)
        if value is prompts.GoBack:
            raise prompts.GoBack
        return value

    for name in (
        "entry_date",
        "entry_dates",
        "event_type",
        "clock_times",
        "confirm",
        "main_menu",
        "user_config",
        "accent_color",
    ):
        monkeypatch.setattr(prompts, name, answer)
    return queue


def test_requires_a_terminal(monkeypatch, capsys):
    monkeypatch.setattr(cli.sys, "stdin", io.StringIO())
    assert cli.main([]) == 2


def test_version(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--version"])
    assert "temps" in capsys.readouterr().out


def test_first_launch_creates_config(user_cfg, console, answers):
    answers.append(user_cfg)
    assert cli.startup() == user_cfg
    assert user_config.load() == user_cfg


def test_add_entry_flow(user_cfg, console, answers, monkeypatch):
    monkeypatch.setattr(cli, "today", lambda: date(2025, 5, 2))
    database.initialize()
    answers += [date(2025, 5, 1), EventType.WORK, ("08:00", "17:00"), True, date(2025, 5, 2), EventType.VACATION]
    answers.append(False)
    cli.add_entries(user_cfg)
    entries = database.fetch_entries()
    assert [(entry.date, entry.event_type) for entry in entries] == [
        (date(2025, 5, 1), EventType.WORK),
        (date(2025, 5, 2), EventType.VACATION),
    ]
    assert entries[0].day_balance_minutes == 15
    assert not answers


def test_add_entry_when_up_to_date(user_cfg, console, answers, monkeypatch):
    monkeypatch.setattr(cli, "today", lambda: date(2025, 5, 1))
    database.initialize()
    database.insert_entry(timesheet.new_entry(date(2025, 5, 1), EventType.VACATION, user_cfg))
    cli.add_entries(user_cfg)
    assert "up-to-date" in console.export_text()


def test_edit_vacation_into_work(user_cfg, console, answers):
    database.initialize()
    database.insert_entry(timesheet.new_entry(date(2025, 5, 1), EventType.VACATION, user_cfg))
    answers += [date(2025, 5, 1), True, EventType.WORK, ("08:00", "18:00"), False]
    cli.edit_entries(user_cfg)
    (entry,) = database.fetch_entries()
    assert entry.event_type is EventType.WORK and entry.day_balance_minutes == 75
    assert "+1h 15min" in console.export_text()


def test_go_back_returns_to_menu_without_saving(user_cfg, console, answers, monkeypatch):
    monkeypatch.setattr(cli, "today", lambda: date(2025, 5, 1))
    database.initialize()
    answers += [prompts.MenuAction.ENTRY_NEW, date(2025, 5, 1), prompts.GoBack, prompts.MenuAction.EXIT]
    cli.run_menu(user_cfg)
    assert database.fetch_entries() == []
    assert not answers


def test_stats_without_entries(user_cfg, console, answers, monkeypatch):
    monkeypatch.setattr(cli, "today", lambda: date(2025, 5, 1))
    database.initialize()
    answers.append(True)  # show missing entries
    cli.show_stats(user_cfg)
    text = console.export_text()
    assert "Missing Entries" in text and "2025-05-01" in text


def test_edit_config_keeps_unknown_keys(user_cfg, console, answers):
    user_cfg.extra = {"retirement_date": "2066-05-01"}
    user_config.save(user_cfg)
    changed = user_config.load()
    changed.daily_break_minutes = 30
    answers += [True, changed]
    updated = cli.edit_config(user_cfg)
    assert updated.daily_break_minutes == 30
    assert user_config.load().extra == {"retirement_date": "2066-05-01"}


def test_unexpected_errors_are_logged(monkeypatch, console):
    monkeypatch.setattr(cli.sys, "stdin", type("Tty", (), {"isatty": lambda self: True})())

    def boom():
        raise RuntimeError("boom")

    monkeypatch.setattr(cli, "startup", boom)
    assert cli.main([]) == 1
    logs = list(cli.config.log_dir().glob("error_*.log"))
    assert len(logs) == 1 and "RuntimeError: boom" in logs[0].read_text(encoding="utf-8")


def test_known_errors_are_printed(monkeypatch, console):
    monkeypatch.setattr(cli.sys, "stdin", type("Tty", (), {"isatty": lambda self: True})())

    def broken():
        raise database.DatabaseError("broken database")

    monkeypatch.setattr(cli, "startup", broken)
    assert cli.main([]) == 1
    assert "broken database" in console.export_text()


def test_delete_needs_confirmation(user_cfg, console, answers):
    database.initialize()
    database.insert_entry(timesheet.new_entry(date(2025, 5, 1), EventType.VACATION, user_cfg))
    database.insert_entry(timesheet.new_entry(date(2025, 5, 2), EventType.VACATION, user_cfg))
    # Decline the first deletion, then delete 2025-05-02
    answers += [date(2025, 5, 1), False, True, date(2025, 5, 2), True, False]
    cli.delete_entries()
    assert [entry.date for entry in database.fetch_entries()] == [date(2025, 5, 1)]
    assert not answers


def test_fill_missing_adds_all_selected_dates(user_cfg, console, answers, monkeypatch):
    monkeypatch.setattr(cli, "today", lambda: date(2025, 5, 7))
    database.initialize()
    database.insert_entry(timesheet.new_entry(date(2025, 5, 2), EventType.WORK, user_cfg, "07:45", "16:30"))
    selected = [date(2025, 5, 6), date(2025, 5, 5)]
    answers += [selected, EventType.WORK, ("07:45", "16:45"), True]
    cli.fill_missing(user_cfg)
    entries = database.fetch_entries()
    assert [entry.date for entry in entries] == [date(2025, 5, 2), date(2025, 5, 5), date(2025, 5, 6)]
    assert all(entry.day_balance_minutes == 15 for entry in entries[1:])
    text = console.export_text()
    assert "+30min" in text and "2025-05-05 → 2025-05-06" in text
    assert not answers


def test_fill_missing_can_be_declined(user_cfg, console, answers, monkeypatch):
    monkeypatch.setattr(cli, "today", lambda: date(2025, 5, 2))
    database.initialize()
    answers += [[date(2025, 5, 1), date(2025, 5, 2)], EventType.VACATION, False]
    cli.fill_missing(user_cfg)
    assert database.fetch_entries() == []


def test_accent_color_is_saved_and_applied(user_cfg, console, answers):
    database.initialize()
    user_config.save(user_cfg)
    answers += ["#8b5cf6", True]
    updated = cli.edit_accent_color(user_cfg)
    assert updated.accent_color == "#8b5cf6" and tui.ACCENT == "#8b5cf6"
    assert user_config.load().accent_color == "#8b5cf6"
    assert prompts.style()["pointer"] == "#8b5cf6 bold"


def test_declined_accent_color_is_reverted(user_cfg, console, answers):
    database.initialize()
    user_config.save(user_cfg)
    answers += ["#ec4899", False]
    assert cli.edit_accent_color(user_cfg) == user_cfg
    assert tui.ACCENT == config.DEFAULT_ACCENT_COLOR
    assert user_config.load().accent_color is None


def test_startup_applies_saved_accent_color(user_cfg, console):
    user_cfg.accent_color = "#10b981"
    user_config.save(user_cfg)
    cli.startup()
    assert tui.ACCENT == "#10b981"


def test_editing_config_keeps_accent_color(user_cfg, console, answers):
    user_cfg.accent_color = "#10b981"
    user_config.save(user_cfg)
    changed = user_config.load()
    changed.daily_break_minutes = 30
    answers += [True, changed]
    assert cli.edit_config(user_cfg).accent_color == "#10b981"
