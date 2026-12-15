"""Persistence of timesheet entries in a DuckDB database (res/temps.duckdb)."""

from collections.abc import Generator
from contextlib import contextmanager
from datetime import datetime

import duckdb

from temps import config
from temps.timesheet import Entry, EventType

COLUMNS = tuple(column for column, *_ in config.TABLE_SCHEMA)

CREATE_TABLE_SQL = f"""
    CREATE TABLE IF NOT EXISTS {config.TABLE_NAME} (
        uuid VARCHAR NOT NULL PRIMARY KEY,
        date DATE NOT NULL UNIQUE,
        day_of_week VARCHAR NOT NULL,
        event_type VARCHAR NOT NULL,
        clock_in VARCHAR,
        clock_out VARCHAR,
        break_time_minutes INTEGER,
        expected_total_minutes INTEGER,
        expected_total_minutes_work_default INTEGER,
        actual_total_minutes INTEGER,
        day_balance_minutes INTEGER,
        created_at TIMESTAMP NOT NULL,
        updated_at TIMESTAMP NOT NULL
    )
"""


class DatabaseError(Exception):
    """Raised when the database cannot be opened, has an unexpected structure or a write fails."""


@contextmanager
def connect() -> Generator[duckdb.DuckDBPyConnection, None, None]:
    """Opens a connection to the database and closes it afterwards. DuckDB errors become DatabaseErrors."""
    path = config.db_path()
    try:
        connection = duckdb.connect(str(path))
    except duckdb.Error as e:
        raise DatabaseError(f"Could not open the database {path}: {e}") from e
    try:
        yield connection
    except duckdb.Error as e:
        raise DatabaseError(f"Database operation failed: {e}") from e
    finally:
        connection.close()


def table_exists(connection: duckdb.DuckDBPyConnection) -> bool:
    query = "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'main' AND table_name = ?"
    return connection.execute(query, [config.TABLE_NAME]).fetchone()[0] > 0


def table_schema(connection: duckdb.DuckDBPyConnection) -> tuple:
    """Returns (column, type, nullable, key) for every column of the entries table."""
    return tuple(tuple(row[:4]) for row in connection.execute(f"DESCRIBE {config.TABLE_NAME}").fetchall())


def initialize() -> None:
    """
    Creates the data directory and the entries table if they do not exist yet and validates the table structure.
    Existing data is never modified or deleted.

    Raises:
    DatabaseError: If the table does not have the expected structure. A CSV copy of the table is written to
    out/ in that case so the data can be inspected.
    """
    config.data_dir().mkdir(parents=True, exist_ok=True)
    with connect() as connection:
        if not table_exists(connection):
            connection.execute(CREATE_TABLE_SQL)
        if table_schema(connection) != config.TABLE_SCHEMA:
            config.output_dir().mkdir(parents=True, exist_ok=True)
            backup_path = config.output_dir() / f"backup_{datetime.now():%Y-%m-%d_%H-%M-%S}.csv"
            escaped_path = str(backup_path).replace("'", "''")
            connection.execute(f"COPY {config.TABLE_NAME} TO '{escaped_path}' (HEADER, DELIMITER ',')")
            raise DatabaseError(
                f"The '{config.TABLE_NAME}' table in {config.db_path()} does not have the structure this version "
                f"of temps expects. The database was not modified; a CSV copy of all entries was written to "
                f"{backup_path}."
            )


def _entry_from_row(row: tuple) -> Entry:
    values = dict(zip(COLUMNS, row, strict=True))
    values.pop("day_of_week")  # derived from the date
    try:
        values["event_type"] = EventType(values["event_type"])
    except ValueError as e:
        raise DatabaseError(f"Entry {values['date']} has an unknown event type: {values['event_type']!r}") from e
    return Entry(**values)


def fetch_entries() -> list[Entry]:
    """Returns all entries, oldest first."""
    with connect() as connection:
        rows = connection.execute(f"SELECT {', '.join(COLUMNS)} FROM {config.TABLE_NAME} ORDER BY date").fetchall()
    return [_entry_from_row(row) for row in rows]


def _values(entry: Entry) -> list:
    return [
        entry.date,
        entry.day_of_week,
        str(entry.event_type),
        entry.clock_in,
        entry.clock_out,
        entry.break_time_minutes,
        entry.expected_total_minutes,
        entry.expected_total_minutes_work_default,
        entry.actual_total_minutes,
        entry.day_balance_minutes,
    ]


def insert_entry(entry: Entry) -> None:
    """Inserts a new entry. Raises DatabaseError if there already is an entry for the date."""
    insert_entries([entry])


def insert_entries(entries: list[Entry]) -> None:
    """
    Inserts new entries in a single transaction: either all of them are added or none.
    Raises DatabaseError if there already is an entry for one of the dates.
    """
    query = f"""
        INSERT INTO {config.TABLE_NAME} ({", ".join(COLUMNS)})
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
    """
    with connect() as connection:
        connection.begin()
        try:
            for entry in entries:
                connection.execute(query, [entry.uuid, *_values(entry)])
        except BaseException:
            connection.rollback()
            raise
        connection.commit()


def delete_entry(entry: Entry) -> None:
    """Deletes an entry (matched by uuid). Raises DatabaseError if the entry does not exist."""
    query = f"DELETE FROM {config.TABLE_NAME} WHERE uuid = ? RETURNING uuid"
    with connect() as connection:
        deleted = connection.execute(query, [entry.uuid]).fetchall()
    if not deleted:
        raise DatabaseError(f"Entry {entry.date} does not exist (anymore).")


def update_entry(entry: Entry) -> None:
    """
    Updates an existing entry (matched by uuid). Raises DatabaseError if the entry does not exist.
    The date is never changed: DuckDB restricts updates of indexed (UNIQUE) columns.
    """
    columns = COLUMNS[3:11]  # event_type .. day_balance_minutes
    assignments = ", ".join(f"{column} = ?" for column in columns)
    query = f"""
        UPDATE {config.TABLE_NAME} SET {assignments}, updated_at = CURRENT_TIMESTAMP
        WHERE uuid = ? RETURNING uuid
    """
    with connect() as connection:
        updated = connection.execute(query, [*_values(entry)[2:], entry.uuid]).fetchall()
    if not updated:
        raise DatabaseError(f"Entry {entry.date} does not exist (anymore).")
