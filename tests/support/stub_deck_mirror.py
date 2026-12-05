"""An in-memory stand-in for the deck mirror (slice 1).

The real deck mirror is a database table built in slice 6. Until
then the duplicate check runs against this list of notes, built from
a few lines in each test.
"""

from jido.resolution.duplicates import ExistingNote, notes_matching

# A note row: (note id, expression, reading, meaning).
NoteRow = tuple[int, str, str, str]


class StubDeckMirror:
    """A list of notes from the deck, as a DeckLookup."""

    def __init__(self, notes: list[ExistingNote] | None = None) -> None:
        self.notes = list(notes or [])

    @classmethod
    def from_rows(cls, rows: list[NoteRow]) -> "StubDeckMirror":
        """Build the mirror from NoteRow tuples."""
        return cls(
            [
                ExistingNote(
                    note_id=note_id,
                    expression=expression,
                    reading=reading,
                    meaning=meaning,
                    this_run=False,
                )
                for note_id, expression, reading, meaning in rows
            ]
        )

    def matching(
        self, expression: str, reading: str
    ) -> tuple[ExistingNote, ...]:
        return notes_matching(self.notes, expression, reading)


EMPTY_DECK = StubDeckMirror()
