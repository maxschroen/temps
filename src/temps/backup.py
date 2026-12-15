"""Automatic daily backups of the database and the user config (res/backups/<date>/)."""

import re
import shutil
from datetime import date
from pathlib import Path

from temps import config

# Only directories matching this pattern are ever considered for rotation
BACKUP_DIR_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
KEEP_BACKUPS = 14


def backup_dir() -> Path:
    return config.data_dir() / "backups"


def list_backups() -> list[Path]:
    """Returns all backup directories, oldest first."""
    if not backup_dir().is_dir():
        return []
    return sorted(path for path in backup_dir().iterdir() if path.is_dir() and BACKUP_DIR_PATTERN.match(path.name))


def create_daily_backup(today: date, keep: int = KEEP_BACKUPS) -> Path | None:
    """
    Copies the database (incl. a pending write-ahead log) and the user config into res/backups/<today>/,
    unless a backup for today already exists. Afterwards only the newest `keep` backups are kept.
    The originals are only read, never modified.

    Args:
    today (date): Date used as backup name.
    keep (int): Number of daily backups to keep.

    Returns:
    path (Path | None): The new backup directory, or None if there was nothing to back up or today's
    backup already exists.
    """
    sources = [
        path
        for path in (
            config.db_path(),
            config.db_path().with_name(f"{config.DB_FILE_NAME}.wal"),
            config.user_config_path(),
        )
        if path.is_file()
    ]
    target = backup_dir() / today.isoformat()
    if not sources or target.exists():
        return None
    # Copy into a temporary directory first, so an interrupted backup never looks complete
    partial = backup_dir() / f".{today.isoformat()}.partial"
    shutil.rmtree(partial, ignore_errors=True)
    partial.mkdir(parents=True)
    for source in sources:
        shutil.copy2(source, partial / source.name)
    partial.rename(target)
    for old in list_backups()[:-keep]:
        shutil.rmtree(old)
    return target
