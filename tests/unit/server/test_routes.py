"""Tests for the server's routes (design doc 11.5, 14.3 slice 6b)."""

from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

from jido.db.connection import open_connection
from jido.db.known_words import KnownWordRow, replace_known_words
from jido.db.migrate import apply_migrations
from jido.pipeline import CardPool
from jido.server.app import create_app
from jido.settings import Settings
from jido.startup import AppParts

# This file is tests/unit/server/, three folders below the root.
MIGRATIONS_DIR = Path(__file__).resolve().parents[3] / "migrations"

OLD_SYNC = 1_766_500_000
NEW_SYNC = 1_766_600_000

OLD_ROW = KnownWordRow(
    1698500000000, "Japanese vocab", "本棚", "ほんだな", "bookshelf", True
)
OLD_STORED = [
    (
        1698500000000,
        "Japanese vocab",
        "本棚",
        "ほんだな",
        "bookshelf",
        1,
        OLD_SYNC,
    )
]


@pytest.fixture
def database_path(tmp_path: Path) -> Path:
    # A migrated database that holds the one row of an earlier sync.
    path = tmp_path / "jido.db"
    with closing(open_connection(path)) as connection:
        apply_migrations(connection, MIGRATIONS_DIR)
        replace_known_words(connection, [OLD_ROW], OLD_SYNC)
    return path


@pytest.fixture
def client(tmp_path: Path, database_path: Path) -> Iterator[TestClient]:
    # The sync uses only the clock and the database path. The pool is
    # a real one, which starts no thread until a word is submitted.
    placeholder = cast(Any, None)
    deps = cast(Any, SimpleNamespace(clock=lambda: NEW_SYNC))
    parts = AppParts(
        settings=Settings(),
        data_dir=tmp_path,
        audio_dir=tmp_path,
        database_path=database_path,
        sources=placeholder,
        deps=deps,
        pool=CardPool(deps, database_path, worker_count=1),
    )
    # The with block runs the lifespan, as the server does.
    with TestClient(create_app(parts)) as test_client:
        yield test_client


def stored_rows(database_path: Path) -> list[tuple[object, ...]]:
    with closing(open_connection(database_path)) as connection:
        return connection.execute(
            "SELECT note_id, note_type, expression, reading, meaning, "
            "is_known, updated_at FROM known_words ORDER BY note_id"
        ).fetchall()


def raw_row(note_id: int) -> dict[str, object]:
    # A note as Anki stores it, with HTML and furigana brackets.
    return {
        "note_id": note_id,
        "note_type": "Jido Model",
        "expression": "<b>食べる</b>",
        "reading": "食[た]べる",
        "meaning": "&lt;b&gt;x",
        "is_known": False,
    }


def test_sync_converts_each_field_once(
    client: TestClient, database_path: Path
) -> None:
    response = client.post("/known-words", json={"rows": [raw_row(1)]})

    assert response.status_code == 200
    assert response.json() == {"stored": 1}
    # A second conversion would drop the <b> of the meaning.
    assert stored_rows(database_path) == [
        (1, "Jido Model", "食べる", "たべる", "<b>x", 0, NEW_SYNC)
    ]


def test_empty_snapshot_is_refused_and_keeps_the_old_rows(
    client: TestClient, database_path: Path
) -> None:
    response = client.post("/known-words", json={"rows": []})

    assert response.status_code == 422
    assert stored_rows(database_path) == OLD_STORED


def test_repeated_note_id_is_refused_and_keeps_the_old_rows(
    client: TestClient, database_path: Path
) -> None:
    rows = [raw_row(1), raw_row(2), raw_row(1)]
    response = client.post("/known-words", json={"rows": rows})

    assert response.status_code == 422
    assert stored_rows(database_path) == OLD_STORED
