"""The user configuration (name, start date, working hours, work days, break), stored as JSON in res/."""

import json
import os
import tempfile
from dataclasses import dataclass, field
from datetime import date

from temps import config
from temps.utils import parse_date, parse_hex_color

REQUIRED_KEYS = ("name", "start_date", "weekly_work_minutes", "work_days", "daily_break_minutes")
ACCENT_COLOR_KEY = "accent_color"  # optional, written only once a color was chosen
DERIVED_KEY = "expected_daily_total_minutes"


class ConfigError(Exception):
    """Raised when the user config cannot be read, is incomplete or invalid."""


@dataclass
class UserConfig:
    name: str
    start_date: date
    weekly_work_minutes: float
    work_days: list[str]
    daily_break_minutes: int
    # Highlight color (#rrggbb); None means the default color
    accent_color: str | None = None
    # Keys in the config file that temps does not use itself; they are written back unchanged
    extra: dict = field(default_factory=dict)

    @property
    def daily_work_minutes(self) -> float:
        return self.weekly_work_minutes / len(self.work_days)

    @property
    def expected_daily_total_minutes(self) -> float:
        """Expected minutes between clock in and clock out on a work day (work time + break)."""
        return self.daily_work_minutes + self.daily_break_minutes

    @classmethod
    def from_dict(cls, data: dict) -> "UserConfig":
        """
        Creates a config from the JSON file contents.

        Raises:
        ConfigError: If required keys are missing or have invalid values.
        """
        if not isinstance(data, dict):
            raise ConfigError("The user config must be a JSON object.")
        missing = [key for key in REQUIRED_KEYS if key not in data]
        if missing:
            raise ConfigError(f"The user config is missing required fields: {', '.join(missing)}.")
        start_date = parse_date(str(data["start_date"]))
        if start_date is None:
            raise ConfigError(f"Invalid start date {data['start_date']!r} in the user config (expected YYYY-MM-DD).")
        work_days = data["work_days"]
        if not isinstance(work_days, list) or not work_days or not set(work_days) <= set(config.WEEKDAYS):
            raise ConfigError(f"Invalid work days {work_days!r} in the user config.")
        try:
            weekly_work_minutes = float(data["weekly_work_minutes"])
            daily_break_minutes = int(data["daily_break_minutes"])
        except (TypeError, ValueError) as e:
            raise ConfigError(f"Invalid number in the user config: {e}") from e
        if weekly_work_minutes <= 0 or daily_break_minutes < 0:
            raise ConfigError("Weekly work time must be positive and the daily break must not be negative.")
        accent_color = data.get(ACCENT_COLOR_KEY)
        if accent_color is not None:
            accent_color = parse_hex_color(str(accent_color))
            if accent_color is None:
                raise ConfigError(
                    f"Invalid accent color {data[ACCENT_COLOR_KEY]!r} in the user config (expected #rrggbb)."
                )
        # expected_daily_total_minutes is derived and therefore not kept as an extra key
        known = {*REQUIRED_KEYS, ACCENT_COLOR_KEY, DERIVED_KEY}
        extra = {key: value for key, value in data.items() if key not in known}
        return cls(
            name=str(data["name"]),
            start_date=start_date,
            weekly_work_minutes=weekly_work_minutes,
            work_days=[day for day in config.WEEKDAYS if day in work_days],
            daily_break_minutes=daily_break_minutes,
            accent_color=accent_color,
            extra=extra,
        )

    def to_dict(self) -> dict:
        """
        Returns the JSON file contents. Unknown keys are preserved and expected_daily_total_minutes is still
        written, so the file stays compatible with older versions of temps.
        """
        data = {
            "name": self.name,
            "start_date": self.start_date.isoformat(),
            "weekly_work_minutes": self.weekly_work_minutes,
            "work_days": self.work_days,
            "daily_break_minutes": self.daily_break_minutes,
        }
        if self.accent_color is not None:
            data[ACCENT_COLOR_KEY] = self.accent_color
        return {**data, **self.extra, DERIVED_KEY: self.expected_daily_total_minutes}


def exists() -> bool:
    return config.user_config_path().exists()


def load() -> UserConfig:
    """
    Loads the user config from res/user_config.json.

    Raises:
    ConfigError: If the file cannot be read or is invalid.
    """
    path = config.user_config_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as e:
        raise ConfigError(f"Could not read the user config {path}: {e}") from e
    except ValueError as e:
        raise ConfigError(f"The user config {path} is not valid JSON: {e}") from e
    try:
        return UserConfig.from_dict(data)
    except ConfigError as e:
        raise ConfigError(f"{e} Please fix {path}.") from e


def save(user_config: UserConfig) -> None:
    """
    Saves the user config. The file is written to a temporary file first and then swapped in, so an
    interrupted save never leaves a truncated config behind.
    """
    path = config.user_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    file_descriptor, temp_path = tempfile.mkstemp(dir=path.parent, prefix=".user_config.", suffix=".tmp")
    try:
        with os.fdopen(file_descriptor, "w", encoding="utf-8") as file:
            json.dump(user_config.to_dict(), file, indent=4)
        os.replace(temp_path, path)
    except BaseException:
        os.unlink(temp_path)
        raise
