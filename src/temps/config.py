"""Static configuration values and the locations of the user's data."""

import os
from pathlib import Path

# Repository root (src/temps/config.py -> repository). uv installs the project in editable mode, so this
# keeps pointing at the checkout and the existing res/ folder.
PROJECT_DIR = Path(__file__).resolve().parents[2]

DB_FILE_NAME = "temps.duckdb"
USER_CONFIG_FILE_NAME = "user_config.json"
TABLE_NAME = "times"

# Accent colors offered in "Config - Accent Color" (any other #rrggbb color can be entered as custom color)
ACCENT_COLORS = {
    "Orange": "#f97316",
    "Amber": "#f59e0b",
    "Lime": "#84cc16",
    "Emerald": "#10b981",
    "Teal": "#14b8a6",
    "Cyan": "#06b6d4",
    "Sky": "#0ea5e9",
    "Blue": "#3b82f6",
    "Indigo": "#6366f1",
    "Violet": "#8b5cf6",
    "Purple": "#a855f7",
    "Pink": "#ec4899",
    "Rose": "#f43f5e",
}
DEFAULT_ACCENT_COLOR = ACCENT_COLORS["Orange"]

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MINUTES_PER_DAY = 24 * 60

# Expected structure of the 'times' table as reported by DESCRIBE: (column, type, nullable, key).
# Changing it makes existing databases fail validation, so only ever extend it together with a migration.
TABLE_SCHEMA = (
    ("uuid", "VARCHAR", "NO", "PRI"),
    ("date", "DATE", "NO", "UNI"),
    ("day_of_week", "VARCHAR", "NO", None),
    ("event_type", "VARCHAR", "NO", None),
    ("clock_in", "VARCHAR", "YES", None),
    ("clock_out", "VARCHAR", "YES", None),
    ("break_time_minutes", "INTEGER", "YES", None),
    ("expected_total_minutes", "INTEGER", "YES", None),
    ("expected_total_minutes_work_default", "INTEGER", "YES", None),
    ("actual_total_minutes", "INTEGER", "YES", None),
    ("day_balance_minutes", "INTEGER", "YES", None),
    ("created_at", "TIMESTAMP", "NO", None),
    ("updated_at", "TIMESTAMP", "NO", None),
)


def home_dir() -> Path:
    """
    Returns the directory containing res/ (database, user config), out/ (exports) and logs/ (error logs).
    Defaults to the repository root and can be overridden via the TEMPS_HOME env variable.
    """
    if override := os.environ.get("TEMPS_HOME"):
        return Path(override)
    return PROJECT_DIR


def data_dir() -> Path:
    return home_dir() / "res"


def db_path() -> Path:
    return data_dir() / DB_FILE_NAME


def user_config_path() -> Path:
    return data_dir() / USER_CONFIG_FILE_NAME


def output_dir() -> Path:
    return home_dir() / "out"


def log_dir() -> Path:
    return home_dir() / "logs"
