"""Tests for the migrations runner (design doc 11.9)."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import pytest

from jido.db.connection import open_connection
from jido.db.migrate import MigrationError, apply_migrations


@pytest.fixture
def empty_database() -> Iterator[sqlite3.Connection]:
    with closing(open_connection(":memory:")) as connection:
        yield connection


@pytest.fixture
def fake_migrations(tmp_path: Path) -> Path:
    """Return a folder whose only script, 001, creates table one."""
    folder = tmp_path / "migrations"
    folder.mkdir()
    write_script(folder, "001_one.sql", "CREATE TABLE one (x INTEGER);\n")
    return folder


@pytest.fixture
def backup_folder(tmp_path: Path) -> Path:
    folder = tmp_path / "backups"
    folder.mkdir()
    return folder


def write_script(folder: Path, name: str, sql: str) -> None:
    (folder / name).write_text(sql, encoding="utf-8")


def user_version(connection: sqlite3.Connection) -> int:
    return connection.execute("PRAGMA user_version").fetchone()[0]


def table_names(connection: sqlite3.Connection) -> set[str]:
    rows = connection.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table'"
    )
    return {name for (name,) in rows}


def column_names(connection: sqlite3.Connection, table: str) -> list[str]:
    rows = connection.execute(f"PRAGMA table_info({table})")
    return [row[1] for row in rows]


# ---------------------------------------------------------------------
# Applying scripts
# ---------------------------------------------------------------------


def test_real_migrations_create_the_tables_of_11_2(
    empty_database: sqlite3.Connection, migrations_dir: Path
) -> None:
    assert apply_migrations(empty_database, migrations_dir) == [1]
    assert user_version(empty_database) == 1
    assert table_names(empty_database) == {
        "known_words",
        "generation_attempts",
    }
    assert column_names(empty_database, "known_words") == [
        "note_id",
        "note_type",
        "expression",
        "reading",
        "meaning",
        "is_known",
        "updated_at",
    ]
    assert column_names(empty_database, "generation_attempts") == [
        "id",
        "word",
        "reading",
        "meaning",
        "attempt_number",
        "japanese",
        "english",
        "unknown_words",
        "kept",
        "problem",
        "prompt_version",
        "model",
        "jmdict_version",
        "created_at",
    ]


def test_second_call_changes_nothing(
    empty_database: sqlite3.Connection, migrations_dir: Path
) -> None:
    apply_migrations(empty_database, migrations_dir)
    before = list(empty_database.iterdump())
    assert apply_migrations(empty_database, migrations_dir) == []
    assert list(empty_database.iterdump()) == before
    assert user_version(empty_database) == 1


def test_only_newer_scripts_are_applied_in_order(
    empty_database: sqlite3.Connection, fake_migrations: Path
) -> None:
    apply_migrations(empty_database, fake_migrations)
    assert user_version(empty_database) == 1
    # 003 is written first, so the order cannot come from the order
    # in which the files were made. Running 001 again would fail,
    # because its table exists.
    write_script(
        fake_migrations, "003_three.sql", "CREATE TABLE three (x INTEGER);\n"
    )
    write_script(
        fake_migrations, "002_two.sql", "CREATE TABLE two (x INTEGER);\n"
    )
    assert apply_migrations(empty_database, fake_migrations) == [2, 3]
    assert user_version(empty_database) == 3
    assert table_names(empty_database) == {"one", "two", "three"}


def test_failing_script_is_rolled_back(
    empty_database: sqlite3.Connection, fake_migrations: Path
) -> None:
    write_script(
        fake_migrations,
        "002_broken.sql",
        "CREATE TABLE half (x INTEGER);\nCREATE TABEL broken (x);\n",
    )
    with pytest.raises(sqlite3.OperationalError, match="syntax error"):
        apply_migrations(empty_database, fake_migrations)
    # The first script stays; the valid first statement of the second
    # one is undone, and no transaction is left open.
    assert table_names(empty_database) == {"one"}
    assert user_version(empty_database) == 1
    assert not empty_database.in_transaction


def test_file_name_without_leading_digits_is_rejected(
    empty_database: sqlite3.Connection, fake_migrations: Path
) -> None:
    write_script(
        fake_migrations, "add_column.sql", "CREATE TABLE two (x INTEGER);\n"
    )
    with pytest.raises(MigrationError, match="add_column.sql"):
        apply_migrations(empty_database, fake_migrations)


# ---------------------------------------------------------------------
# Backups
# ---------------------------------------------------------------------


def test_file_database_is_backed_up_before_a_script(
    tmp_path: Path, fake_migrations: Path, backup_folder: Path
) -> None:
    with closing(open_connection(tmp_path / "jido.db")) as connection:
        apply_migrations(connection, fake_migrations)
        # Still in the WAL file, which a plain file copy would miss.
        with connection:
            connection.execute("INSERT INTO one VALUES (42)")
        write_script(
            fake_migrations, "002_two.sql", "CREATE TABLE two (x INTEGER);\n"
        )
        apply_migrations(connection, fake_migrations, backup_folder)
        assert user_version(connection) == 2
    backup_path = backup_folder / "jido.db.before-2.bak"
    assert list(backup_folder.iterdir()) == [backup_path]
    with closing(sqlite3.connect(backup_path)) as backup:
        assert user_version(backup) == 1
        assert table_names(backup) == {"one"}
        assert backup.execute("SELECT x FROM one").fetchall() == [(42,)]


def test_no_backup_when_nothing_is_applied(
    tmp_path: Path, fake_migrations: Path, backup_folder: Path
) -> None:
    with closing(open_connection(tmp_path / "jido.db")) as connection:
        apply_migrations(connection, fake_migrations)
        assert (
            apply_migrations(connection, fake_migrations, backup_folder) == []
        )
    assert list(backup_folder.iterdir()) == []


def test_no_backup_without_a_backup_folder(
    tmp_path: Path, fake_migrations: Path
) -> None:
    with closing(open_connection(tmp_path / "jido.db")) as connection:
        assert apply_migrations(connection, fake_migrations) == [1]
    assert list(tmp_path.rglob("*.bak")) == []
