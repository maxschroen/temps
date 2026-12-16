"""Interactive prompts (InquirerPy)."""

from datetime import date
from enum import Enum

from InquirerPy import prompt
from InquirerPy.separator import Separator

from temps import config, tui
from temps.timesheet import EventType
from temps.user_config import UserConfig
from temps.utils import format_hours, parse_clock, parse_date, parse_hex_color, parse_positive_number


def style() -> dict:
    """InquirerPy style, built at call time so a changed accent color applies immediately."""
    return {
        "questionmark": f"{tui.ACCENT} bold",
        "answermark": "#22c55e bold",
        "answer": tui.ACCENT,
        "pointer": f"{tui.ACCENT} bold",
        "fuzzy_match": tui.ACCENT,
        "checkbox": tui.ACCENT,
        "instruction": "#6b7280",
        "long_instruction": "#6b7280",
    }


BACK_HINT = "Esc to go back to the menu"


class GoBack(Exception):  # noqa: N818 - control flow signal, not an error
    """Raised when the user leaves a prompt with Esc / Ctrl+Z to return to the main menu."""


class MenuAction(Enum):
    ENTRY_NEW = "entry_new"
    ENTRY_FILL = "entry_fill"
    ENTRY_EDIT = "entry_edit"
    ENTRY_VIEW = "entry_view"
    ENTRY_DELETE = "entry_delete"
    STATS_SHOW = "stats_show"
    STATS_EXPORT = "stats_export"
    CONFIG_EDIT = "config_edit"
    CONFIG_ACCENT = "config_accent"
    EXIT = "exit"


def ask(question: dict, back: bool = True):
    """
    Asks a single InquirerPy question and returns the answer.

    Args:
    question (dict): InquirerPy question (type, message, choices, validate, ...).
    back (bool): Allow leaving the prompt with Esc / Ctrl+Z, which raises GoBack.

    Returns:
    answer: The answer of the prompt.
    """
    question = {"name": "answer", "amark": "✔", "qmark": "?", "mandatory": True, **question}
    if back:
        question["mandatory"] = False
        question["keybindings"] = {"skip": [{"key": "escape"}, {"key": "c-z"}]}
    answer = prompt([question], style=style(), style_override=False)["answer"]
    if answer is None:
        raise GoBack
    return answer


def press_enter() -> None:
    tui.console.input("\n[cyan]Press ENTER to continue…[/cyan]")


def confirm(message: str, default: bool = False, back: bool = True) -> bool:
    return ask({"type": "confirm", "message": message, "default": default}, back=back)


def main_menu() -> MenuAction:
    return ask(
        {
            "type": "list",
            "message": "Select an option:",
            "choices": [
                {"name": "Entry - New", "value": MenuAction.ENTRY_NEW},
                {"name": "Entry - Fill Missing", "value": MenuAction.ENTRY_FILL},
                {"name": "Entry - Edit", "value": MenuAction.ENTRY_EDIT},
                {"name": "Entry - View", "value": MenuAction.ENTRY_VIEW},
                {"name": "Entry - Delete", "value": MenuAction.ENTRY_DELETE},
                Separator(),
                {"name": "Stats - Show", "value": MenuAction.STATS_SHOW},
                {"name": "Stats - Export", "value": MenuAction.STATS_EXPORT},
                Separator(),
                {"name": "Config - Edit", "value": MenuAction.CONFIG_EDIT},
                {"name": "Config - Accent Color", "value": MenuAction.CONFIG_ACCENT},
                Separator(),
                {"name": "Exit", "value": MenuAction.EXIT},
            ],
            "border": True,
            "show_cursor": False,
        },
        back=False,
    )


def entry_date(dates: list[date], message: str) -> date:
    """Fuzzy date selection. Dates are shown in the given order, the first one is preselected."""
    return ask(
        {
            "type": "fuzzy",
            "message": message,
            "choices": [{"name": f"{day.isoformat()}  {day:%a}", "value": day} for day in dates],
            "border": True,
            "cycle": True,
            "long_instruction": f"Type to filter · ↑↓ to move · Enter to select · {BACK_HINT}",
        }
    )


def entry_dates(dates: list[date]) -> list[date]:
    """Multi date selection (checkbox), shown in the given order."""
    return ask(
        {
            "type": "checkbox",
            "message": f"Select the dates to fill ({len(dates)} missing):",
            "choices": [{"name": f"{day.isoformat()}  {day:%a}", "value": day} for day in dates],
            "validate": lambda selected: len(selected) > 0,
            "invalid_message": "Select at least one date (Space to toggle, Ctrl+A to select all).",
            "transformer": lambda selected: f"{len(selected)} {'date' if len(selected) == 1 else 'dates'}",
            "border": True,
            "show_cursor": False,
            "cycle": True,
            "max_height": "60%",
            "long_instruction": f"Space to toggle · Ctrl+A select all · Ctrl+R invert · Enter to confirm · {BACK_HINT}",
        }
    )


def event_type(current: EventType = EventType.WORK) -> EventType:
    return ask(
        {
            "type": "list",
            "message": "Select an event type:",
            "choices": [{"name": str(event), "value": event} for event in EventType],
            "default": current,
            "border": True,
            "show_cursor": False,
            "long_instruction": BACK_HINT,
        }
    )


def valid_clock_out(text: str, clock_in: str) -> bool:
    start, end = parse_clock(clock_in), parse_clock(text)
    return start is not None and end is not None and end > start


def clock_times(clock_in: str | None = None, clock_out: str | None = None) -> tuple[str, str]:
    """Asks for clock in and clock out time (HH:MM, same day, out after in). Arguments are used as defaults."""
    clock_in = ask(
        {
            "type": "input",
            "message": "Enter clock in time (HH:MM):",
            "default": clock_in or "",
            "validate": lambda text: parse_clock(text) is not None,
            "invalid_message": "Clock in time must be in format HH:MM, between 00:00 and 23:59.",
            "filter": str.strip,
            "long_instruction": BACK_HINT,
        }
    )
    clock_out = ask(
        {
            "type": "input",
            "message": "Enter clock out time (HH:MM):",
            "default": clock_out or "",
            "validate": lambda text: valid_clock_out(text, clock_in),
            "invalid_message": f"Clock out time must be in format HH:MM, between 00:00 and 23:59, after {clock_in}.",
            "filter": str.strip,
            "long_instruction": BACK_HINT,
        }
    )
    return clock_in, clock_out


CUSTOM_COLOR = "custom"


def accent_color(current: str) -> str:
    """Asks for an accent color: one of the predefined colors or a custom #rrggbb color."""
    choices = [{"name": name, "value": color} for name, color in config.ACCENT_COLORS.items()]
    choices.append({"name": "Custom (#rrggbb)", "value": CUSTOM_COLOR})
    known = current.lower() in (color.lower() for color in config.ACCENT_COLORS.values())
    choice = ask(
        {
            "type": "list",
            "message": "Select an accent color:",
            "choices": choices,
            "default": current if known else CUSTOM_COLOR,
            "border": True,
            "show_cursor": False,
            "max_height": "60%",
            "long_instruction": BACK_HINT,
        }
    )
    if choice != CUSTOM_COLOR:
        return choice
    return ask(
        {
            "type": "input",
            "message": "Enter a color (#rrggbb):",
            "default": "" if known else current,
            "validate": lambda text: parse_hex_color(text) is not None,
            "invalid_message": "Color must be a hex color like #f97316.",
            "filter": parse_hex_color,
            "long_instruction": BACK_HINT,
        }
    )


def valid_name(text: str) -> bool:
    return 0 < len(text.strip()) <= 50 and text.isprintable()


def max_daily_break_minutes(weekly_work_minutes: float, work_day_count: int) -> int:
    """A work day including the break has to fit into 24 hours."""
    return int(config.MINUTES_PER_DAY - weekly_work_minutes / work_day_count)


def valid_break(text: str, maximum: int) -> bool:
    return text.strip().isdigit() and 0 <= int(text) <= maximum


def user_config(current: UserConfig | None = None) -> UserConfig:
    """
    Asks for all user config values. With a current config, its values are the defaults, unknown keys are
    kept and the prompts can be left with Esc (raises GoBack). Without one (first launch), all fields are required.
    """
    back = current is not None
    hint = {"long_instruction": BACK_HINT} if back else {}
    name = ask(
        {
            "type": "input",
            "message": "Enter your name:",
            "default": current.name if current else "",
            "validate": valid_name,
            "invalid_message": "Name must be between 1 and 50 printable characters.",
            "filter": str.strip,
            **hint,
        },
        back=back,
    )
    start_date = ask(
        {
            "type": "input",
            "message": "Enter the start date (YYYY-MM-DD):",
            "default": current.start_date.isoformat() if current else "",
            "validate": lambda text: parse_date(text) is not None,
            "invalid_message": "Start date must be a valid date in format YYYY-MM-DD.",
            "filter": parse_date,
            **hint,
        },
        back=back,
    )
    weekly_work_minutes = ask(
        {
            "type": "input",
            "message": "Enter the number of expected weekly work hours:",
            "default": format_hours(current.weekly_work_minutes) if current else "",
            "validate": lambda text: (hours := parse_positive_number(text)) is not None and hours < 168,
            "invalid_message": "Weekly work hours must be a number greater than 0 and less than 168.",
            "filter": lambda text: parse_positive_number(text) * 60,
            **hint,
        },
        back=back,
    )
    work_days = ask(
        {
            "type": "checkbox",
            "message": "Select your work days:",
            "choices": [
                {"name": day, "value": day, "enabled": bool(current and day in current.work_days)}
                for day in config.WEEKDAYS
            ],
            "validate": lambda days: len(days) > 0,
            "invalid_message": "At least one work day must be selected.",
            "instruction": "(Space to toggle)",
            "border": True,
            "show_cursor": False,
            **hint,
        },
        back=back,
    )
    maximum = max_daily_break_minutes(weekly_work_minutes, len(work_days))
    if maximum < 0:
        # e.g. 100 weekly hours on 4 days: more than 24 hours of work per day
        tui.failure("The weekly work hours do not fit into the selected work days. Please try again.")
        return user_config(current)
    daily_break_minutes = ask(
        {
            "type": "input",
            "message": "Enter the number of daily break minutes:",
            "default": str(current.daily_break_minutes) if current else "0",
            "validate": lambda text: valid_break(text, maximum),
            "invalid_message": f"Daily break minutes must be a whole number between 0 and {maximum}.",
            "filter": int,
            **hint,
        },
        back=back,
    )
    return UserConfig(
        name=name,
        start_date=start_date,
        weekly_work_minutes=weekly_work_minutes,
        work_days=work_days,
        daily_break_minutes=daily_break_minutes,
        accent_color=current.accent_color if current else None,
        extra=dict(current.extra) if current else {},
    )
