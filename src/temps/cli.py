"""Command line interface: startup, the main menu loop and the entry / stats / config workflows."""

import argparse
import sys
import traceback
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path

from rich.text import Text

from temps import __version__, backup, config, database, export, prompts, timesheet, tui, user_config
from temps.timesheet import EventType, PunchClockError
from temps.user_config import UserConfig
from temps.utils import format_duration, parse_clock

ERRORS = (
    database.DatabaseError,
    user_config.ConfigError,
    export.ExportError,
    PunchClockError,
    OSError,
)


def clock_time(text: str) -> str:
    """argparse type for HH:MM times."""
    if parse_clock(text) is None:
        raise argparse.ArgumentTypeError(f"invalid time {text!r}, expected HH:MM between 00:00 and 23:59")
    return text.strip()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="temps",
        description="Simple punch-clock time tracking. Run without a command for the interactive mode.",
    )
    parser.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")
    clock_in = commands.add_parser("in", help="clock in for today (now or at TIME)")
    clock_in.add_argument("time", nargs="?", type=clock_time, metavar="TIME", help="clock in time, HH:MM")
    clock_out = commands.add_parser("out", help="clock out for today (now or at TIME)")
    clock_out.add_argument("time", nargs="?", type=clock_time, metavar="TIME", help="clock out time, HH:MM")
    status = commands.add_parser("status", help="show balance and today's status")
    status.add_argument("-s", "--short", action="store_true", help="single line, e.g. for shell prompts")
    return parser.parse_args(argv)


def now() -> datetime:
    return datetime.now()


def today() -> date:
    return now().date()


def write_error_log(details: str) -> Path:
    """Writes details of an unexpected error to logs/error_<timestamp>.log and returns the path."""
    directory = config.log_dir()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"error_{datetime.now():%Y%m%d_%H%M%S}.log"
    path.write_text(f"{datetime.now().isoformat()} - temps {__version__}\n{details}", encoding="utf-8")
    return path


def daily_backup() -> None:
    """Creates today's backup. A failing backup is reported but does not stop temps."""
    try:
        backup.create_daily_backup(today())
    except OSError as e:
        tui.warning(f"Could not create today's backup in {backup.backup_dir()}: {e}")


def startup() -> UserConfig:
    """
    Backs up and validates (or creates) the database and loads (or creates on first launch) the user config.
    """
    tui.screen()
    daily_backup()
    with tui.status("Validating database", "Validated database", "Failed to validate database"):
        database.initialize()
    if not user_config.exists():
        tui.warning("User config not found, let's create one.")
        tui.console.print()
        user_config.save(prompts.user_config())
        tui.success("Created user configuration.")
        prompts.press_enter()
    with tui.status("Loading user configuration", "Loaded user configuration", "Failed to load user configuration"):
        cfg = user_config.load()
    tui.set_accent(cfg.accent_color)
    return cfg


def load_entries() -> list[timesheet.Entry]:
    with tui.status("Loading entries", "Loaded entries", "Failed to load entries"):
        return database.fetch_entries()


def add_entries(cfg: UserConfig) -> None:
    while True:
        tui.screen("Add new entry")
        entries = load_entries()
        missing = timesheet.missing_dates(cfg, {entry.date for entry in entries}, today())
        if not missing:
            tui.success("Entries are up-to-date. There are currently no missing entries.")
            prompts.press_enter()
            return
        entry_date = prompts.entry_date(list(reversed(missing)), f"Select an entry date ({len(missing)} missing):")
        event_type = prompts.event_type()
        clock_in, clock_out = ask_clock_times(event_type, entries)
        entry = timesheet.new_entry(entry_date, event_type, cfg, clock_in, clock_out)
        with tui.status("Adding new entry", "Added new entry", "Failed to add new entry"):
            database.insert_entry(entry)
        tui.console.print(tui.entry_panel(entry, "New Entry"))
        if not prompts.confirm("Do you want to add another entry?"):
            return


def ask_clock_times(event_type: EventType, entries: list[timesheet.Entry]) -> tuple[str | None, str | None]:
    """Asks for clock times of work entries, suggesting the user's usual times. (None, None) for other types."""
    if event_type is not EventType.WORK:
        return None, None
    return prompts.clock_times(*timesheet.usual_times(entries))


def fill_missing(cfg: UserConfig) -> None:
    """Adds entries of the same type (and times) for several missing dates at once."""
    tui.screen("Fill missing entries")
    entries = load_entries()
    missing = timesheet.missing_dates(cfg, {entry.date for entry in entries}, today())
    if not missing:
        tui.success("Entries are up-to-date. There are currently no missing entries.")
        prompts.press_enter()
        return
    dates = sorted(prompts.entry_dates(list(reversed(missing))))
    event_type = prompts.event_type()
    clock_in, clock_out = ask_clock_times(event_type, entries)
    new_entries = [timesheet.new_entry(day, event_type, cfg, clock_in, clock_out) for day in dates]
    balance = sum(entry.day_balance_minutes or 0 for entry in new_entries)
    tui.console.print(tui.fill_summary(new_entries, balance))
    if not prompts.confirm(f"Add these {len(new_entries)} entries?", default=True):
        return
    with tui.status(f"Adding {len(new_entries)} entries", f"Added {len(new_entries)} entries", "Failed to add entries"):
        database.insert_entries(new_entries)
    prompts.press_enter()


def select_entry(heading: str, entries: list[timesheet.Entry]) -> timesheet.Entry | None:
    """Lets the user pick an existing entry (newest first). Returns None if there are no entries."""
    if not entries:
        tui.warning("No entries yet. Once you have added entries, they will be shown here.")
        prompts.press_enter()
        return None
    by_date = {entry.date: entry for entry in entries}
    selected = prompts.entry_date(sorted(by_date, reverse=True), "Select an entry:")
    tui.screen(heading)
    return by_date[selected]


def edit_entries(cfg: UserConfig) -> None:
    while True:
        tui.screen("Edit entry")
        entry = select_entry("Edit entry", load_entries())
        if entry is None:
            return
        tui.console.print(tui.entry_panel(entry))
        if not prompts.confirm("Do you want to edit this entry?", default=True):
            continue
        event_type = prompts.event_type(current=entry.event_type)
        clock_in, clock_out = (
            prompts.clock_times(entry.clock_in, entry.clock_out) if event_type is EventType.WORK else (None, None)
        )
        updated = timesheet.edited_entry(entry, event_type, cfg, clock_in, clock_out)
        with tui.status("Updating entry", "Updated entry", "Failed to update entry"):
            database.update_entry(updated)
        tui.console.print(tui.entry_panel(updated, "Updated Entry"))
        if not prompts.confirm("Do you want to edit another entry?"):
            return


def view_entries() -> None:
    entries = None
    while True:
        tui.screen("View entry")
        if entries is None:
            entries = load_entries()
        entry = select_entry("View entry", entries)
        if entry is None:
            return
        tui.console.print(tui.entry_panel(entry))
        if not prompts.confirm("Do you want to view another entry?"):
            return


def delete_entries() -> None:
    while True:
        tui.screen("Delete entry")
        entry = select_entry("Delete entry", load_entries())
        if entry is None:
            return
        tui.console.print(tui.entry_panel(entry))
        if prompts.confirm("Delete this entry? This cannot be undone (except via res/backups/).", default=False):
            with tui.status("Deleting entry", "Deleted entry", "Failed to delete entry"):
                database.delete_entry(entry)
        if not prompts.confirm("Do you want to delete another entry?"):
            return


def show_stats(cfg: UserConfig) -> None:
    tui.screen("Show stats")
    stats = timesheet.summarize(load_entries(), cfg, today())
    tui.console.print()
    tui.console.print(tui.stats_panel(stats, cfg))
    if stats.missing and prompts.confirm(f"Show missing entries ({len(stats.missing)})?"):
        tui.console.print(tui.missing_dates_text(stats.missing))
    prompts.press_enter()


def export_stats(cfg: UserConfig) -> None:
    tui.screen("Export stats")
    entries = load_entries()
    stats = timesheet.summarize(entries, cfg, today())
    with tui.status("Exporting timesheet", "Exported timesheet", "Failed to export timesheet"):
        path = export.export_timesheet(entries, cfg, stats, config.output_dir())
    tui.console.print(Text.assemble("  ", tui.file_link(path)))
    prompts.press_enter()


def edit_config(cfg: UserConfig) -> UserConfig:
    """Shows the config and lets the user edit it. Returns the (possibly updated) config."""
    tui.screen("Edit config")
    tui.console.print(tui.config_panel(cfg))
    if not prompts.confirm("Do you want to edit this configuration?"):
        return cfg
    tui.screen("Edit config")
    updated = prompts.user_config(cfg)
    with tui.status("Saving configuration", "Saved configuration", "Failed to save configuration"):
        user_config.save(updated)
        updated = user_config.load()
    tui.console.print(
        Text("Changes apply to new entries only; existing entries keep their expected times.", style="dim")
    )
    prompts.press_enter()
    return updated


def edit_accent_color(cfg: UserConfig) -> UserConfig:
    """Lets the user pick a highlight color with a live preview. Returns the (possibly updated) config."""
    tui.screen("Accent color")
    tui.console.print(tui.accent_palette(tui.ACCENT))
    tui.console.print()
    color = prompts.accent_color(tui.ACCENT)
    previous = tui.ACCENT
    tui.set_accent(color)
    tui.screen("Accent color")
    tui.console.print(tui.dashboard(database.fetch_entries(), cfg, now()))
    if not prompts.confirm("Use this color?", default=True):
        tui.set_accent(previous)
        return cfg
    updated = replace(cfg, accent_color=color)
    with tui.status("Saving accent color", "Saved accent color", "Failed to save accent color"):
        user_config.save(updated)
    return updated


def run_menu(cfg: UserConfig) -> None:
    """Shows the main menu until the user exits. Esc inside a workflow returns to the menu."""
    while True:
        tui.screen()
        tui.console.print(tui.dashboard(database.fetch_entries(), cfg, now()))
        action = prompts.main_menu()
        try:
            match action:
                case prompts.MenuAction.ENTRY_NEW:
                    add_entries(cfg)
                case prompts.MenuAction.ENTRY_FILL:
                    fill_missing(cfg)
                case prompts.MenuAction.ENTRY_EDIT:
                    edit_entries(cfg)
                case prompts.MenuAction.ENTRY_VIEW:
                    view_entries()
                case prompts.MenuAction.ENTRY_DELETE:
                    delete_entries()
                case prompts.MenuAction.STATS_SHOW:
                    show_stats(cfg)
                case prompts.MenuAction.STATS_EXPORT:
                    export_stats(cfg)
                case prompts.MenuAction.CONFIG_EDIT:
                    cfg = edit_config(cfg)
                case prompts.MenuAction.CONFIG_ACCENT:
                    cfg = edit_accent_color(cfg)
                case prompts.MenuAction.EXIT:
                    return
        except prompts.GoBack:
            continue


def prepare_quietly() -> UserConfig:
    """Startup for the non-interactive commands: backup, database check and config, without any prompts."""
    daily_backup()
    database.initialize()
    if not user_config.exists():
        raise user_config.ConfigError("No user config yet. Run `temps` once to set it up.")
    cfg = user_config.load()
    tui.set_accent(cfg.accent_color)
    return cfg


def print_status(cfg: UserConfig, entries: list[timesheet.Entry], short: bool) -> None:
    if not short:
        tui.console.print(tui.title())
        tui.console.print(tui.dashboard(entries, cfg, now()))
        return
    stats = timesheet.summarize(entries, cfg, today())
    line = tui.status_line(stats, timesheet.entry_for(entries, today()), today().strftime("%A") in cfg.work_days, now())
    tui.console.print(line)
    for entry in timesheet.stale_open_entries(entries, today()):
        tui.warning(f"Not clocked out on {entry.date.isoformat()}: fix it via Entry - Edit.")


def run_command(args: argparse.Namespace) -> None:
    """Runs one of the non-interactive commands (in / out / status)."""
    cfg = prepare_quietly()
    entries = database.fetch_entries()
    time = getattr(args, "time", None) or f"{now():%H:%M}"
    if args.command == "in":
        entry = timesheet.clock_in(entries, cfg, today(), time)
        database.insert_entry(entry)
        tui.success(
            Text.assemble(
                f"Clocked in at {entry.clock_in} · leave at ",
                (entry.leave_at or "after midnight", f"bold {tui.ACCENT}"),
                f" for ±0 ({format_duration(entry.expected_total_minutes)} incl. "
                f"{format_duration(entry.break_time_minutes)} break)",
            )
        )
    elif args.command == "out":
        entry = timesheet.clock_out(entries, cfg, today(), time)
        database.update_entry(entry)
        balance = timesheet.summarize(database.fetch_entries(), cfg, today()).total_balance_minutes
        tui.success(
            Text.assemble(
                f"Clocked out at {entry.clock_out} · worked {format_duration(entry.actual_total_minutes)} · day ",
                tui.balance_text(entry.day_balance_minutes),
                " · total ",
                tui.balance_text(balance),
            )
        )
    else:
        print_status(cfg, entries, args.short)


def main(argv: list[str] | None = None) -> int:
    """Entry point for the `temps` command. Returns the process exit code."""
    args = parse_args(argv)
    if args.command is None and not sys.stdin.isatty():
        tui.failure("The interactive mode needs a terminal. Use `temps in`, `temps out` or `temps status`.")
        return 2
    try:
        if args.command is not None:
            run_command(args)
        else:
            run_menu(startup())
        return 0
    except KeyboardInterrupt:
        tui.console.print("\n[yellow]→ Exiting…[/yellow]")
        return 130
    except ERRORS as e:
        tui.failure(str(e))
        return 1
    except Exception:
        path = write_error_log(traceback.format_exc())
        tui.failure(Text.assemble("An unexpected error occurred. Details: ", tui.file_link(path)))
        return 1


if __name__ == "__main__":
    sys.exit(main())
