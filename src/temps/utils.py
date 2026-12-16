"""Small, dependency-free helper functions for parsing and formatting times."""

import re
from datetime import date, datetime

CLOCK_PATTERN = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
HEX_COLOR_PATTERN = re.compile(r"^#?([0-9a-fA-F]{6})$")


def parse_clock(text: str) -> int | None:
    """
    Parses a HH:MM clock time.

    Args:
    text (str): Clock time, e.g. "08:30".

    Returns:
    minutes (int | None): Minutes since midnight, or None if the text is not a valid HH:MM time.
    """
    match = CLOCK_PATTERN.match(text.strip())
    if match is None:
        return None
    return int(match.group(1)) * 60 + int(match.group(2))


def parse_hex_color(text: str) -> str | None:
    """
    Parses a hex color.

    Args:
    text (str): Color, e.g. "#F97316" or "f97316".

    Returns:
    color (str | None): Normalized color (lowercase, leading "#"), or None if the text is not a 6 digit hex color.
    """
    match = HEX_COLOR_PATTERN.match(text.strip())
    return f"#{match.group(1).lower()}" if match else None


def parse_date(text: str) -> date | None:
    """
    Parses a YYYY-MM-DD date.

    Args:
    text (str): Date, e.g. "2025-05-01".

    Returns:
    parsed (date | None): The date, or None if the text is not a valid YYYY-MM-DD date.
    """
    try:
        return datetime.strptime(text.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def parse_positive_number(text: str) -> float | None:
    """Parses a positive (> 0) decimal number, accepting both "." and "," as decimal separator."""
    try:
        number = float(text.strip().replace(",", "."))
    except ValueError:
        return None
    return number if number > 0 else None


def format_duration(minutes: int | float) -> str:
    """
    Formats a number of minutes as hours and minutes, e.g. "1h 05min", "45min" or "2,601h 30min".
    Negative durations are formatted by their absolute value: use format_balance for signed values.

    Args:
    minutes (int | float): Duration in minutes (rounded to whole minutes).

    Returns:
    duration (str): Formatted duration.
    """
    hours, rest = divmod(abs(round(minutes)), 60)
    if hours == 0:
        return f"{rest}min"
    return f"{hours:,}h {rest:02}min"


def format_balance(minutes: int | float) -> str:
    """
    Formats a signed balance, e.g. "+1h 15min", "-1h 15min" or "±0min".

    Python's floor division would turn -75 minutes into "-2h 45min", so the sign is handled separately.
    """
    minutes = round(minutes)
    if minutes == 0:
        return "±0min"
    return f"{'+' if minutes > 0 else '-'}{format_duration(minutes)}"


def format_hours(minutes: int | float) -> str:
    """Formats minutes as decimal hours without trailing zeros, e.g. 2400 -> "40", 2310 -> "38.5"."""
    return f"{minutes / 60:.2f}".rstrip("0").rstrip(".")
