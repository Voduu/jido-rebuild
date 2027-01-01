"""The request and response bodies of the routes (design doc 11.5)."""

from pydantic import BaseModel

from ..resolution.decisions import JsonObject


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


class ResolveRequest(BaseModel):
    """One word with the choices the user made so far (4.4).

    `word` is the field as Anki stores it; the route converts it.
    `choices` stays a plain object here, because Choices.from_dict
    checks its keys and values. `regenerating_note_id` is the note
    that the duplicate check leaves out, or None.
    """

    word: str
    choices: JsonObject
    regenerating_note_id: int | None = None
