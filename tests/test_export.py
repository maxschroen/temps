from datetime import date

from openpyxl import load_workbook

from temps import config, export, timesheet
from temps.timesheet import EventType


def test_export_writes_summary_and_entries(user_cfg):
    entries = [
        timesheet.new_entry(date(2025, 6, 3), EventType.VACATION, user_cfg),
        timesheet.new_entry(date(2025, 6, 2), EventType.WORK, user_cfg, "08:00", "16:00"),
    ]
    stats = timesheet.summarize(entries, user_cfg, today=date(2025, 6, 3))
    path = export.export_timesheet(entries, user_cfg, stats, config.output_dir())

    workbook = load_workbook(path)
    summary = {row[0]: row[1] for row in workbook["Summary"].iter_rows(values_only=True)}
    assert summary["Name"] == "Test User"
    assert summary["Total Balance"] == "-45min"
    assert summary["Total Balance (minutes)"] == -45
    assert summary["Weekly Work (hours)"] == 40

    rows = list(workbook["Entries"].iter_rows(values_only=True))
    assert rows[0][0] == "Date"
    assert [row[0].date() for row in rows[1:]] == [date(2025, 6, 2), date(2025, 6, 3)]  # real dates, sorted
    assert rows[1][2] == "Work" and rows[1][-1] == -45
    assert rows[2][-1] is None
