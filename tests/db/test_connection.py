"""Tests for opening a database connection."""

import sqlite3
from contextlib import closing
from pathlib import Path

from jido.db.connection import open_connection


def pragma(connection: sqlite3.Connection, name: str) -> object:
    return connection.execute(f"PRAGMA {name}").fetchone()[0]


def test_file_database_has_the_settings_of_11_4(tmp_path: Path) -> None:
    with closing(open_connection(tmp_path / "jido.db")) as connection:
        assert pragma(connection, "journal_mode") == "wal"
        assert pragma(connection, "foreign_keys") == 1
        assert pragma(connection, "busy_timeout") == 5000


def test_memory_database_has_foreign_keys_on() -> None:
    with closing(open_connection(":memory:")) as connection:
        assert pragma(connection, "foreign_keys") == 1
