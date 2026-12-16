"""Terminal output: title, status spinners, messages and the entry / config / stats panels (rich based)."""

from collections.abc import Generator
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.style import Style
from rich.table import Table
from rich.text import Text

from temps import __version__, config
from temps.timesheet import (
    Entry,
    EventType,
    Stats,
    balance_trend,
    entry_for,
    stale_open_entries,
    summarize,
    week_progress,
)
from temps.user_config import UserConfig
from temps.utils import format_balance, format_duration, format_hours

console = Console(highlight=False)

# Highlight color of the whole UI; changed at runtime via set_accent, so always read it at call time
ACCENT = config.DEFAULT_ACCENT_COLOR
EVENT_LABELS = {
    EventType.WORK: "Work",
    EventType.VACATION: "Vacation",
    EventType.PUBLIC_HOLIDAY: "Public Holiday",
    EventType.SICK_LEAVE: "Sick Leave",
    EventType.OVERTIME_COMPENSATION: "Overtime Comp.",
}


def set_accent(color: str | None) -> None:
    """Sets the highlight color (#rrggbb). None restores the default color."""
    global ACCENT
    ACCENT = color or config.DEFAULT_ACCENT_COLOR


def accent_palette(selected: str) -> Text:
    """Color swatches of all predefined accent colors, the selected one marked."""
    text = Text()
    for index, (name, color) in enumerate(config.ACCENT_COLORS.items()):
        marker = "▸" if color.lower() == selected.lower() else " "
        text.append(f"{marker} ", style=f"bold {color}")
        text.append("████ ", style=color)
        text.append(f"{name:<10}", style=f"bold {color}" if marker != " " else color)
        text.append("\n" if index % 4 == 3 else "  ")
    return text


def title() -> Text:
    return Text.assemble(
        ("⏱ temps", f"bold {ACCENT}"), ("  simple time tracking", "bold"), (f" · v{__version__}", "dim")
    )


def screen(heading: str | None = None) -> None:
    """Clears the terminal and prints the title and an optional section heading."""
    console.clear()
    console.print(title())
    console.print()
    if heading:
        console.print(Text(f"→ {heading.upper()}", style="bold underline cyan"))
        console.print()


def success(message: str | Text) -> None:
    console.print(Text.assemble(("✔ ", "bold green"), message))


def failure(message: str | Text) -> None:
    console.print(Text.assemble(("✗ ", "bold red"), message))


def warning(message: str | Text) -> None:
    console.print(Text.assemble(("→ ", "bold yellow"), message))


@contextmanager
def status(loading_text: str, success_text: str, failure_text: str) -> Generator[None, None, None]:
    """
    Shows a spinner while the wrapped block runs, then a success or failure line. Exceptions are re-raised.

    Usage:
    with status("Saving entry", "Saved entry", "Failed to save entry"):
        do_work()
    """
    finished_successfully = False
    try:
        with console.status(Text(f"{loading_text}…"), spinner="dots", spinner_style=ACCENT):
            yield
        finished_successfully = True
    finally:
        if finished_successfully:
            success(success_text)
        else:
            failure(failure_text)


def balance_text(minutes: int) -> Text:
    style = "bold green" if minutes > 0 else "bold red" if minutes < 0 else "bold"
    return Text(format_balance(minutes), style=style)


def file_link(path: Path) -> Text:
    """A clickable (in terminals supporting OSC 8 hyperlinks) file path."""
    return Text(str(path), style=Style(color="bright_green", bold=True, link=path.resolve().as_uri()))


def _details_table() -> Table:
    table = Table.grid(padding=(0, 3))
    table.add_column(style=f"bold {ACCENT}", no_wrap=True)
    table.add_column()
    return table


def _panel(content, heading: str) -> Panel:
    return Panel(
        content,
        title=Text(f" {heading} ", style=f"bold {ACCENT}"),
        title_align="left",
        border_style=ACCENT,
        box=box.ROUNDED,
        padding=(1, 2),
        expand=False,
    )


def format_date(day: date) -> str:
    return f"{day:%A, %d %B %Y}"


def entry_panel(entry: Entry, heading: str = "Entry") -> Panel:
    table = _details_table()
    table.add_row("Date", format_date(entry.date))
    table.add_row("Type", str(entry.event_type))
    if entry.is_open:
        table.add_row(
            "Clocked In", f"since {entry.clock_in} (incl. {format_duration(entry.break_time_minutes or 0)} break)"
        )
        table.add_row("Leave At", f"{entry.leave_at or 'after midnight'} for ±0")
    elif entry.event_type is EventType.WORK:
        table.add_row(
            "Time Overview",
            f"{entry.clock_in} → {entry.clock_out} (incl. {format_duration(entry.break_time_minutes or 0)} break)",
        )
        worked = f"{format_duration(entry.actual_total_minutes)} / {format_duration(entry.expected_total_minutes)}"
        if entry.expected_total_minutes:
            worked += f" ({entry.actual_total_minutes / entry.expected_total_minutes * 100:.0f}%)"
        table.add_row("Time Worked", worked)
    if entry.day_balance_minutes is not None:
        table.add_row("Balance", balance_text(entry.day_balance_minutes))
    return _panel(table, heading)


def config_panel(user_config: UserConfig) -> Panel:
    table = _details_table()
    table.add_row("Name", user_config.name)
    table.add_row("Start Date", user_config.start_date.isoformat())
    table.add_row("Weekly Work", f"{format_hours(user_config.weekly_work_minutes)}h")
    table.add_row("Work Days", ", ".join(user_config.work_days))
    table.add_row("Daily Break", format_duration(user_config.daily_break_minutes))
    color = user_config.accent_color or config.DEFAULT_ACCENT_COLOR
    color_name = next((name for name, value in config.ACCENT_COLORS.items() if value == color), color)
    table.add_row("Accent Color", Text.assemble(("████ ", color), color_name))
    table.add_row(
        "Expected per Day", f"{format_duration(user_config.expected_daily_total_minutes)} clocked (incl. break)"
    )
    return _panel(table, "Configuration")


def stats_panel(stats: Stats, user_config: UserConfig) -> Panel:
    table = _details_table()
    table.add_row("User", Text(user_config.name, style="cyan"))
    table.add_row(
        "Total Entries",
        Text.assemble(
            (str(stats.total_entries), "green" if not stats.missing else ACCENT),
            f" since {user_config.start_date.isoformat()}",
        ),
    )
    table.add_row("Missing Entries", Text(str(len(stats.missing)), style="bold red" if stats.missing else ""))
    table.add_row("", "")
    for event_type in EventType:
        table.add_row(
            EVENT_LABELS[event_type],
            f"{stats.counts[event_type]} ({stats.share(event_type):.0f}%)",
        )
    table.add_row("", "")
    table.add_row("Total Balance", balance_text(stats.total_balance_minutes))
    table.add_row("Total Time Worked", format_duration(stats.total_worked_minutes))
    table.add_row("Total Time Expected", format_duration(stats.total_expected_minutes))
    return _panel(table, "Stats")


def today_text(entry: Entry | None, is_work_day: bool, now: datetime) -> Text:
    """Describes the state of today: not clocked in, clocked in (with leave time), done or day off."""
    if entry is None:
        return Text("not clocked in yet" if is_work_day else "no work day", style="dim")
    if entry.is_open:
        return Text.assemble(
            "in since ",
            (entry.clock_in, "bold"),
            f" · {format_duration(entry.worked_minutes(now))} so far · leave ",
            (entry.leave_at or "after midnight", f"bold {ACCENT}"),
        )
    if entry.event_type is EventType.WORK:
        return Text.assemble(
            f"done {entry.clock_in}–{entry.clock_out} ", "(", balance_text(entry.day_balance_minutes), ")"
        )
    return Text(f"day off ({entry.event_type})", style="dim")


def status_line(stats: Stats, today_entry: Entry | None, is_work_day: bool, now: datetime) -> Text:
    """One-line status, e.g. for shell prompts or menu bar tools: ⏱ +61h 30min · in since 08:12 · …"""
    text = Text.assemble(
        "⏱ ", balance_text(stats.total_balance_minutes), " · ", today_text(today_entry, is_work_day, now)
    )
    missing = [day for day in stats.missing if day != now.date()]
    if missing:
        text.append(f" · {len(missing)} missing", style="bold red")
    return text


SPARK_BLOCKS = "▁▂▃▄▅▆▇█"


def sparkline(values: list[int]) -> Text:
    """Renders values as a block sparkline; the last value is highlighted."""
    if not values:
        return Text()
    low, high = min(values), max(values)
    span = high - low or 1
    blocks = [SPARK_BLOCKS[round((value - low) / span * (len(SPARK_BLOCKS) - 1))] for value in values]
    return Text.assemble(("".join(blocks[:-1]), "dim"), (blocks[-1], f"bold {ACCENT}"))


def progress_bar(done: int, total: int, width: int = 24) -> Text:
    """A bar like ████████░░░░ that turns green once the total is reached."""
    ratio = min(done / total, 1.0) if total else 1.0
    filled = round(ratio * width)
    style = "bold green" if total and done >= total else ACCENT
    return Text.assemble(("█" * filled, style), ("░" * (width - filled), "dim"))


def dashboard(entries: list[Entry], user_config: UserConfig, now: datetime) -> Panel:
    """Overview shown above the main menu and by `temps status`: balance, week progress, today, warnings."""
    today = now.date()
    stats = summarize(entries, user_config, today)
    table = _details_table()

    trend = balance_trend(entries, today)
    table.add_row(
        "Balance",
        Text.assemble(
            balance_text(stats.total_balance_minutes), "   ", sparkline(trend), (f"  last {len(trend)} weeks", "dim")
        ),
    )
    worked, target = week_progress(entries, user_config, now)
    table.add_row(
        "This Week",
        Text.assemble(
            progress_bar(worked, target),
            f"  {format_duration(worked)} / {format_duration(target)}",
            (f"  ({worked / target * 100:.0f}%)" if target else "", "dim"),
        ),
    )
    is_work_day = today.strftime("%A") in user_config.work_days
    table.add_row("Today", today_text(entry_for(entries, today), is_work_day, now))

    warnings = []
    missing = [day for day in stats.missing if day != today]
    if missing:
        warnings.append(
            Text.assemble(
                (f"⚠ {len(missing)} missing {'entry' if len(missing) == 1 else 'entries'}", "bold red"),
                f" since {missing[0].isoformat()}",
                (" → Fill Missing", "dim"),
            )
        )
    for entry in stale_open_entries(entries, today):
        warnings.append(
            Text.assemble((f"⚠ Not clocked out on {entry.date.isoformat()}", "bold red"), (" → Entry - Edit", "dim"))
        )
    if warnings:
        table.add_row("", "")
        for warning_text in warnings:
            table.add_row("", warning_text)
    return _panel(table, f"Hi, {user_config.name.split()[0]}" if user_config.name.strip() else "Dashboard")


def fill_summary(entries: list[Entry], balance_minutes: int) -> Panel:
    """Summary of entries about to be added by "Fill Missing"."""
    first = entries[0]
    table = _details_table()
    table.add_row("Entries", str(len(entries)))
    table.add_row("Dates", f"{entries[0].date.isoformat()} → {entries[-1].date.isoformat()}")
    table.add_row("Type", str(first.event_type))
    if first.event_type is EventType.WORK:
        table.add_row("Times", f"{first.clock_in} → {first.clock_out}")
    if first.event_type in (EventType.WORK, EventType.OVERTIME_COMPENSATION):
        table.add_row("Balance Change", balance_text(balance_minutes))
    return _panel(table, "Fill Missing")


def missing_dates_text(dates: list[date]) -> Text:
    text = Text()
    for day in dates:
        text.append(f"  - {day.isoformat()}", style="red")
        text.append(f" ({day:%A})\n", style="dim")
    return text
