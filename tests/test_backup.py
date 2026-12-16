from datetime import date, timedelta

from temps import backup, config, database, timesheet, user_config
from temps.timesheet import EventType


def test_nothing_to_back_up_on_first_launch():
    assert backup.create_daily_backup(date(2026, 1, 1)) is None
    assert backup.list_backups() == []


def test_daily_backup_copies_database_and_config(user_cfg):
    database.initialize()
    database.insert_entry(timesheet.new_entry(date(2025, 6, 2), EventType.VACATION, user_cfg))
    user_config.save(user_cfg)
    original_db = config.db_path().read_bytes()

    path = backup.create_daily_backup(date(2026, 1, 1))
    assert path == backup.backup_dir() / "2026-01-01"
    assert (path / config.DB_FILE_NAME).read_bytes() == original_db
    assert (path / config.USER_CONFIG_FILE_NAME).read_text() == config.user_config_path().read_text()
    assert config.db_path().read_bytes() == original_db  # original untouched
    # Only one backup per day
    assert backup.create_daily_backup(date(2026, 1, 1)) is None


def test_old_backups_are_rotated_but_foreign_files_kept(user_cfg):
    user_config.save(user_cfg)
    backup.backup_dir().mkdir(parents=True)
    (backup.backup_dir() / "my-notes").mkdir()
    (backup.backup_dir() / "keep.txt").write_text("x")
    start = date(2026, 1, 1)
    for offset in range(5):
        backup.create_daily_backup(start + timedelta(days=offset), keep=3)
    assert [path.name for path in backup.list_backups()] == ["2026-01-03", "2026-01-04", "2026-01-05"]
    assert (backup.backup_dir() / "my-notes").is_dir() and (backup.backup_dir() / "keep.txt").is_file()
    assert config.user_config_path().is_file()
