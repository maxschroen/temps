from dataclasses import replace
from datetime import date, datetime

from rich.console import Console

from temps import cli, database, timesheet, tui, user_config
from temps.timesheet import EventType

MONDAY = date(2025, 6, 2)


def render(renderable) -> str:
    console = Console(width=110, record=True)
    console.print(renderable)
    return console.export_text()


def test_week_progress(user_cfg):
    entries = [
        timesheet.new_entry(MONDAY, EventType.WORK, user_cfg, "08:00", "17:00"),  # 540
        timesheet.new_entry(date(2025, 6, 3), EventType.VACATION, user_cfg),  # no target
        timesheet.clock_in([], user_cfg, date(2025, 6, 4), "08:00"),  # open, 2h so far
        timesheet.new_entry(date(2025, 5, 30), EventType.WORK, user_cfg, "08:00", "17:00"),  # last week
    ]
    worked, target = timesheet.week_progress(entries, user_cfg, datetime(2025, 6, 4, 10, 0))
    assert worked == 540 + 120
    assert target == 4 * 525  # Mon, Wed (entries) + Thu, Fri (no entry yet)


def test_balance_trend(user_cfg):
    entries = [
        timesheet.new_entry(date(2025, 5, 26), EventType.WORK, user_cfg, "08:00", "17:00"),  # +15
        timesheet.new_entry(MONDAY, EventType.WORK, user_cfg, "08:00", "16:00"),  # -45
        timesheet.clock_in([], user_cfg, date(2025, 6, 3), "08:00"),  # open: ignored
    ]
    assert timesheet.balance_trend(entries, date(2025, 6, 3), weeks=3) == [0, 15, -30]


def test_sparkline_and_progress_bar():
    assert tui.sparkline([0, 50, 100]).plain == "▁▅█"
    assert tui.sparkline([5, 5]).plain == "▁▁"
    assert tui.sparkline([]).plain == ""
    assert tui.progress_bar(50, 100, width=10).plain == "█████░░░░░"
    assert tui.progress_bar(200, 100, width=4).plain == "████"
    assert tui.progress_bar(0, 0, width=4).plain == "████"


def test_dashboard_shows_balance_progress_today_and_warnings(user_cfg):
    cfg = replace(user_cfg, start_date=date(2025, 5, 29))
    entries = [
        timesheet.new_entry(date(2025, 5, 29), EventType.WORK, cfg, "08:00", "18:00"),  # +75
        timesheet.clock_in([], cfg, date(2025, 5, 30), "08:00"),  # forgot to clock out
        timesheet.clock_in([], cfg, date(2025, 6, 3), "08:12"),  # today, open
    ]
    text = render(tui.dashboard(entries, cfg, datetime(2025, 6, 3, 12, 0)))
    assert "Hi, Test" in text
    assert "+1h 15min" in text
    assert "in since 08:12" in text and "leave 16:57" in text and "3h 48min so far" in text
    assert "1 missing entry since 2025-06-02" in text
    assert "Not clocked out on 2025-05-30" in text


def test_dashboard_without_entries(user_cfg):
    text = render(tui.dashboard([], replace(user_cfg, start_date=MONDAY), datetime(2025, 6, 2, 7, 0)))
    assert "±0min" in text and "not clocked in yet" in text and "missing" not in text


def test_status_command_prints_dashboard(user_cfg, monkeypatch, capsys):
    user_config.save(user_cfg)
    database.initialize()
    monkeypatch.setattr(cli, "now", lambda: datetime(2025, 5, 1, 9, 0))
    assert cli.main(["status"]) == 0
    out = capsys.readouterr().out
    assert "This Week" in out and "Balance" in out


def test_accent_palette_marks_selected_color():
    text = tui.accent_palette("#8B5CF6").plain
    assert "▸ ████ Violet" in text and "Orange" in text


def test_set_accent_changes_rendered_colors(user_cfg):
    tui.set_accent("#ec4899")
    console = Console(width=110, record=True, color_system="truecolor")
    console.print(tui.dashboard([], user_cfg, datetime(2025, 6, 2, 7, 0)))
    assert "236;72;153" in console.export_text(styles=True)  # #ec4899
    tui.set_accent(None)
    assert tui.ACCENT == "#f97316"
