"""The request and response bodies of the routes (design doc 11.5)."""

from pydantic import BaseModel


class RawKnownWord(BaseModel):
    """One note of a known-word snapshot, as the add-on sends it.

    The names are the columns of the known_words table (design doc
    11.2). `expression`, `reading` and `meaning` are the fields as
    Anki stores them; the sync route converts them.
    """

    note_id: int
    note_type: str
    expression: str
    reading: str
    meaning: str
    is_known: bool


class KnownWordsRequest(BaseModel):
    """A full snapshot of the notes of the configured note types."""

    rows: list[RawKnownWord]


class KnownWordsResponse(BaseModel):
    """The number of rows that the sync stored."""

    stored: int
