"""Excel timesheet export."""

from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.worksheet.worksheet import Worksheet

from temps.timesheet import Entry, Stats
from temps.user_config import UserConfig
from temps.utils import format_balance, format_hours

ENTRY_COLUMNS = (
    ("Date", lambda entry: entry.date),
    ("Day", lambda entry: entry.day_of_week),
    ("Event Type", lambda entry: str(entry.event_type)),
    ("Clock In", lambda entry: entry.clock_in),
    ("Clock Out", lambda entry: entry.clock_out),
    ("Break Time (minutes)", lambda entry: entry.break_time_minutes),
    ("Expected Total (minutes)", lambda entry: entry.expected_total_minutes),
    ("Actual Total (minutes)", lambda entry: entry.actual_total_minutes),
    ("Balance (minutes)", lambda entry: entry.day_balance_minutes),
)


class ExportError(Exception):
    """Raised when the timesheet cannot be written."""


def _fit_columns(sheet: Worksheet) -> None:
    for column in sheet.columns:
        width = max(len(str(cell.value)) if cell.value is not None else 0 for cell in column)
        sheet.column_dimensions[column[0].column_letter].width = min(max(width, 8), 60) + 2


def export_timesheet(entries: list[Entry], user_config: UserConfig, stats: Stats, directory: Path) -> Path:
    """
    Writes an Excel timesheet with a summary sheet and a sheet with all entries (oldest first).

    Args:
    entries (list[Entry]): Entries to export.
    user_config (UserConfig): User config shown in the summary.
    stats (Stats): Statistics shown in the summary.
    directory (Path): Output directory (created if needed).

    Returns:
    path (Path): Path of the written file.
    """
    now = datetime.now()
    workbook = Workbook()

    summary = workbook.active
    summary.title = "Summary"
    for label, value in (
        ("Name", user_config.name),
        ("Start Date", user_config.start_date),
        ("Work Days", ", ".join(user_config.work_days)),
        ("Weekly Work (hours)", float(format_hours(user_config.weekly_work_minutes))),
        ("Daily Break (minutes)", user_config.daily_break_minutes),
        ("Total Entries", stats.total_entries),
        ("Missing Entries", len(stats.missing)),
        ("Total Balance", format_balance(stats.total_balance_minutes)),
        ("Total Balance (minutes)", stats.total_balance_minutes),
        ("Timesheet Generated", now.replace(microsecond=0)),
    ):
        summary.append([label, value])
        summary.cell(summary.max_row, 1).font = Font(bold=True)
    summary["B2"].number_format = "yyyy-mm-dd"
    summary[f"B{summary.max_row}"].number_format = "yyyy-mm-dd hh:mm:ss"
    _fit_columns(summary)

    sheet = workbook.create_sheet("Entries")
    sheet.append([header for header, _ in ENTRY_COLUMNS])
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for entry in sorted(entries, key=lambda entry: entry.date):
        sheet.append([value(entry) for _, value in ENTRY_COLUMNS])
        sheet.cell(sheet.max_row, 1).number_format = "yyyy-mm-dd"
    sheet.freeze_panes = "A2"
    _fit_columns(sheet)

    path = directory / f"timesheet_{now:%Y-%m-%d_%H-%M-%S}.xlsx"
    try:
        directory.mkdir(parents=True, exist_ok=True)
        workbook.save(path)
    except OSError as e:
        raise ExportError(f"Could not write the timesheet {path}: {e}") from e
    return path
