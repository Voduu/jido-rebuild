"""Find existing notes in the deck mirror (design doc 4.6, 11.2).

The deck mirror is the known_words table. It holds every note of the
configured note types, known or not, and the duplicate check reads
all of them.
"""

import sqlite3

from .duplicates import ExistingNote


class DeckMirror:
    """The known_words table, as a DeckLookup.

    The connection belongs to the calling thread (design doc 11.4),
    so each thread makes its own DeckMirror. The rows hold field text
    and kana readings, as written by the sync (design doc 5.1, 6.5).
    """

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection; the caller opens and closes it."""
        self.connection = connection

    def matching(
        self, expression: str, reading: str
    ) -> tuple[ExistingNote, ...]:
        """Return the notes with exactly this expression and reading.

        The notes are ordered by note id. SQLite compares TEXT byte
        by byte by default, so the match is as exact as `==`.
        """
        rows = self.connection.execute(
            "SELECT note_id, expression, reading, meaning "
            "FROM known_words "
            "WHERE expression = ? AND reading = ? "
            "ORDER BY note_id",
            (expression, reading),
        )
        return tuple(
            ExistingNote(
                note_id=note_id,
                expression=stored_expression,
                reading=stored_reading,
                meaning=meaning,
                this_run=False,
            )
            for note_id, stored_expression, stored_reading, meaning in rows
        )
