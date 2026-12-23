"""Write and read the known_words table (design doc 11.2).

The table is the deck mirror: one row per note of the configured
note types. Each sync replaces the whole table with a full snapshot.

The module stores what it is given. The caller has already converted
the reading to kana and turned the expression and the meaning into
field text (design doc 5.1).
"""

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass


class EmptySnapshotError(ValueError):
    """A snapshot holds no rows, so it would empty the table."""


@dataclass(frozen=True, slots=True)
class KnownWordRow:
    """One note of a snapshot.

    `is_known` is the flag the add-on computed (design doc 6.5). The
    sync time is not part of the row, because every row of a snapshot
    carries the same one.
    """

    note_id: int
    note_type: str
    expression: str
    reading: str
    meaning: str
    is_known: bool


def replace_known_words(
    connection: sqlite3.Connection,
    rows: Sequence[KnownWordRow],
    synced_at: int,
) -> int:
    """Replace the whole table with rows and return their number.

    `synced_at` is the sync time in UTC Unix seconds, stored as the
    updated_at of every row. The delete and the inserts are one
    transaction, so a failure keeps the previous rows. A repeated
    note_id raises sqlite3.IntegrityError. Raises EmptySnapshotError
    before any change when rows is empty.
    """
    if not rows:
        raise EmptySnapshotError("the known-word snapshot holds no rows")
    values = [
        (
            row.note_id,
            row.note_type,
            row.expression,
            row.reading,
            row.meaning,
            int(row.is_known),
            synced_at,
        )
        for row in rows
    ]
    with connection:
        connection.execute("DELETE FROM known_words")
        connection.executemany(
            "INSERT INTO known_words ("
            "note_id, note_type, expression, reading, meaning, "
            "is_known, updated_at"
            ") VALUES (?, ?, ?, ?, ?, ?, ?)",
            values,
        )
    return len(values)


def last_sync(connection: sqlite3.Connection) -> int | None:
    """Return the time of the last sync, or None for an empty table.

    The time is in UTC Unix seconds.
    """
    query = "SELECT MAX(updated_at) FROM known_words"
    return connection.execute(query).fetchone()[0]
