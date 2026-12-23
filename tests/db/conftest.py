"""Fixtures for the database tests."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import pytest

from jido.db.connection import open_connection
from jido.db.migrate import apply_migrations

# This file is tests/db/conftest.py: parents[2] is the repository.
MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"


@pytest.fixture
def migrations_dir() -> Path:
    """Return the real migrations folder of the repository."""
    return MIGRATIONS_DIR


@pytest.fixture
def database(migrations_dir: Path) -> Iterator[sqlite3.Connection]:
    """Return a fresh in-memory database with every migration."""
    with closing(open_connection(":memory:")) as connection:
        apply_migrations(connection, migrations_dir)
        yield connection
