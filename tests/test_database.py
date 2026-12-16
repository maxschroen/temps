from datetime import date

import duckdb
import pytest

from temps import config, database, timesheet
from temps.timesheet import EventType

DAY = date(2025, 6, 2)


def test_initialize_creates_table_with_expected_schema():
    database.initialize()
    database.initialize()  # idempotent
    with database.connect() as connection:
        assert database.table_schema(connection) == config.TABLE_SCHEMA


def test_initialize_creates_table_even_if_other_tables_exist():
    # Checking for "any table" used to skip creating the entries table
    config.data_dir().mkdir(parents=True)
    with duckdb.connect(str(config.db_path())) as connection:
        connection.execute("CREATE TABLE something_else (x INTEGER)")
    database.initialize()
    with database.connect() as connection:
        assert database.table_exists(connection)


def test_schema_mismatch_keeps_data_and_writes_csv_copy():
    config.data_dir().mkdir(parents=True)
    with duckdb.connect(str(config.db_path())) as connection:
        connection.execute("CREATE TABLE times (uuid VARCHAR, note VARCHAR)")
        connection.execute("INSERT INTO times VALUES ('1', 'keep me')")
    with pytest.raises(database.DatabaseError, match="was not modified"):
        database.initialize()
    with duckdb.connect(str(config.db_path())) as connection:
        assert connection.execute("SELECT * FROM times").fetchall() == [("1", "keep me")]
    backups = list(config.output_dir().glob("backup_*.csv"))
    assert len(backups) == 1 and "keep me" in backups[0].read_text(encoding="utf-8")


def test_insert_fetch_update_roundtrip(user_cfg):
    database.initialize()
    entry = timesheet.new_entry(DAY, EventType.WORK, user_cfg, "08:30", "17:15")  # balance 0
    database.insert_entry(entry)
    (stored,) = database.fetch_entries()
    assert stored.day_balance_minutes == 0  # 0 must not become NULL
    assert stored.event_type is EventType.WORK and stored.clock_in == "08:30"
    assert stored.created_at is not None

    edited = timesheet.edited_entry(stored, EventType.OVERTIME_COMPENSATION, user_cfg)
    database.update_entry(edited)
    (updated,) = database.fetch_entries()
    assert updated.uuid == stored.uuid and updated.created_at == stored.created_at
    assert updated.event_type is EventType.OVERTIME_COMPENSATION
    assert updated.clock_in is None and updated.break_time_minutes is None
    assert updated.day_balance_minutes == -525
    assert updated.updated_at >= stored.updated_at


def test_duplicate_date_is_rejected(user_cfg):
    database.initialize()
    database.insert_entry(timesheet.new_entry(DAY, EventType.VACATION, user_cfg))
    with pytest.raises(database.DatabaseError):
        database.insert_entry(timesheet.new_entry(DAY, EventType.VACATION, user_cfg))


def test_update_of_unknown_entry_fails(user_cfg):
    database.initialize()
    with pytest.raises(database.DatabaseError, match="does not exist"):
        database.update_entry(timesheet.new_entry(DAY, EventType.VACATION, user_cfg))


def test_entries_are_sorted_by_date(user_cfg):
    database.initialize()
    for day in (date(2025, 6, 4), date(2025, 6, 2), date(2025, 6, 3)):
        database.insert_entry(timesheet.new_entry(day, EventType.VACATION, user_cfg))
    assert [entry.date for entry in database.fetch_entries()] == [date(2025, 6, 2), date(2025, 6, 3), date(2025, 6, 4)]


def test_delete_entry(user_cfg):
    database.initialize()
    keep = timesheet.new_entry(DAY, EventType.VACATION, user_cfg)
    remove = timesheet.new_entry(date(2025, 6, 3), EventType.VACATION, user_cfg)
    database.insert_entry(keep)
    database.insert_entry(remove)
    database.delete_entry(remove)
    assert [entry.uuid for entry in database.fetch_entries()] == [keep.uuid]
    with pytest.raises(database.DatabaseError, match="does not exist"):
        database.delete_entry(remove)


def test_insert_entries_is_all_or_nothing(user_cfg):
    database.initialize()
    database.insert_entry(timesheet.new_entry(date(2025, 6, 3), EventType.VACATION, user_cfg))
    batch = [timesheet.new_entry(day, EventType.VACATION, user_cfg) for day in (DAY, date(2025, 6, 3))]
    with pytest.raises(database.DatabaseError):
        database.insert_entries(batch)  # second date already exists
    assert [entry.date for entry in database.fetch_entries()] == [date(2025, 6, 3)]
    database.insert_entries(batch[:1])
    assert len(database.fetch_entries()) == 2
