"""Tests for the deck mirror table known_words (design doc 11.2)."""

import sqlite3

import pytest

from jido.db.known_words import (
    EmptySnapshotError,
    KnownWordRow,
    last_sync,
    replace_known_words,
)

FIRST_SYNC = 1_766_500_000
SECOND_SYNC = 1_766_600_000

TABERU = KnownWordRow(
    1704067200000, "Jido Model", "食べる", "たべる", "to eat; to live on", True
)
TOZAN = KnownWordRow(
    1731002400000, "Jido Model", "登山", "とざん", "mountain climbing", False
)
HONDANA = KnownWordRow(
    1698500000000, "Japanese vocab", "本棚", "ほんだな", "bookshelf", True
)
MEZASU = KnownWordRow(
    1740000000000, "Jido Model", "目指す", "めざす", "to aim at", False
)
FIRST_SNAPSHOT = [TABERU, TOZAN, HONDANA]


def stored_rows(connection: sqlite3.Connection) -> list[tuple[object, ...]]:
    """Return every row in note_id order."""
    return connection.execute(
        "SELECT note_id, note_type, expression, reading, meaning, "
        "is_known, updated_at FROM known_words ORDER BY note_id"
    ).fetchall()


# FIRST_SNAPSHOT as stored by the first sync, in note_id order.
FIRST_STORED = [
    (
        1698500000000,
        "Japanese vocab",
        "本棚",
        "ほんだな",
        "bookshelf",
        1,
        FIRST_SYNC,
    ),
    (
        1704067200000,
        "Jido Model",
        "食べる",
        "たべる",
        "to eat; to live on",
        1,
        FIRST_SYNC,
    ),
    (
        1731002400000,
        "Jido Model",
        "登山",
        "とざん",
        "mountain climbing",
        0,
        FIRST_SYNC,
    ),
]


def test_first_snapshot_is_written(database: sqlite3.Connection) -> None:
    assert replace_known_words(database, FIRST_SNAPSHOT, FIRST_SYNC) == 3
    assert stored_rows(database) == FIRST_STORED


def test_second_snapshot_replaces_the_first(
    database: sqlite3.Connection,
) -> None:
    replace_known_words(database, FIRST_SNAPSHOT, FIRST_SYNC)
    assert replace_known_words(database, [MEZASU], SECOND_SYNC) == 1
    assert stored_rows(database) == [
        (
            1740000000000,
            "Jido Model",
            "目指す",
            "めざす",
            "to aim at",
            0,
            SECOND_SYNC,
        )
    ]


def test_empty_snapshot_is_rejected_and_changes_nothing(
    database: sqlite3.Connection,
) -> None:
    replace_known_words(database, FIRST_SNAPSHOT, FIRST_SYNC)
    with pytest.raises(EmptySnapshotError):
        replace_known_words(database, [], SECOND_SYNC)
    assert stored_rows(database) == FIRST_STORED


def test_repeated_note_id_keeps_the_previous_rows(
    database: sqlite3.Connection,
) -> None:
    # The delete and the first insert have run when the second MEZASU
    # fails, so the old rows are back only through the rollback.
    replace_known_words(database, FIRST_SNAPSHOT, FIRST_SYNC)
    with pytest.raises(sqlite3.IntegrityError):
        replace_known_words(database, [MEZASU, MEZASU], SECOND_SYNC)
    assert stored_rows(database) == FIRST_STORED


def test_last_sync_of_an_empty_table_is_none(
    database: sqlite3.Connection,
) -> None:
    assert last_sync(database) is None


def test_last_sync_is_the_largest_updated_at(
    database: sqlite3.Connection,
) -> None:
    replace_known_words(database, FIRST_SNAPSHOT, FIRST_SYNC)
    assert last_sync(database) == FIRST_SYNC
    # A snapshot gives every row the same time, so one row is moved
    # back by hand to tell the largest value from the others.
    with database:
        database.execute(
            "UPDATE known_words SET updated_at = ? WHERE note_id = ?",
            (FIRST_SYNC - 1, TABERU.note_id),
        )
    assert last_sync(database) == FIRST_SYNC
