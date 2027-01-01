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


class GenerateRequest(BaseModel):
    """The resolved object that /resolve returned (4.4).

    The names are those of jido.resolution.decisions.Resolved. Every
    value is used as sent; build_card_data checks the ones that must
    fit the dictionary and the pitch data.
    """

    user_input: str
    entry_id: int
    reading: str
    meaning: str
    sense_number: int
    manual_downstep: int | None = None


class AudioFile(BaseModel):
    """One audio file of a card, with its bytes as base64 text."""

    file_name: str
    base64: str


class CardStep(BaseModel):
    """One step of a card, as the run log records it (12.3).

    `group` is the name of the summary group that lists the step
    (design doc 12.2), or None.
    """

    name: str
    mark: str
    wording: str
    group: str | None
    summary: str


class GenerateResponse(BaseModel):
    """A finished card (4.4).

    `fields` holds the ten fields under the role names of the add-on
    config, `audio` the card's audio files, and `steps` the steps in
    log order.
    """

    fields: dict[str, str]
    audio: list[AudioFile]
    steps: list[CardStep]
