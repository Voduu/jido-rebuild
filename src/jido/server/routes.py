"""The routes of the server (design doc 11.5).

Each route is a plain def, so FastAPI runs it on a worker thread and
a slow request does not block the others. A route that needs the
database opens its own connection, as the workers of the card pool
do (design doc 11.4).
"""

import sqlite3
from contextlib import closing
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status

from ..cards.pitch import PitchDataCheck
from ..db.connection import open_connection
from ..db.known_words import (
    EmptySnapshotError,
    KnownWordRow,
    replace_known_words,
)
from ..field_text import field_text
from ..kana import reading_to_kana
from ..resolution.decisions import Choices, InvalidChoicesError, JsonObject
from ..resolution.deck_mirror import DeckMirror
from ..resolution.resolver import resolve
from ..startup import AppParts
from .schemas import (
    KnownWordsRequest,
    KnownWordsResponse,
    RawKnownWord,
    ResolveRequest,
)

# The 422 messages of a refused snapshot.
EMPTY_SNAPSHOT_MESSAGE = "the snapshot holds no rows"
BAD_ROW_MESSAGE = "the snapshot holds a row that cannot be stored"

router = APIRouter()


def app_parts(request: Request) -> AppParts:
    """Return the parts that create_app stored on the app."""
    return request.app.state.parts


@router.post("/known-words")
def sync_known_words(
    body: KnownWordsRequest, parts: Annotated[AppParts, Depends(app_parts)]
) -> KnownWordsResponse:
    """Replace the deck mirror with the snapshot of the add-on.

    Every row is converted before the database is opened. An empty
    snapshot and a row that breaks a rule of the table, such as a
    repeated note_id, give 422 and keep the previous rows. Any other
    error gives 500.
    """
    rows = [converted_row(raw) for raw in body.rows]
    with closing(open_connection(parts.database_path)) as connection:
        try:
            stored = replace_known_words(connection, rows, parts.deps.clock())
        except EmptySnapshotError as error:
            raise refused(EMPTY_SNAPSHOT_MESSAGE) from error
        except sqlite3.IntegrityError as error:
            raise refused(BAD_ROW_MESSAGE) from error
    return KnownWordsResponse(stored=stored)


@router.post("/resolve")
def resolve_raw_word(
    body: ResolveRequest, parts: Annotated[AppParts, Depends(app_parts)]
) -> JsonObject:
    """Return the next decision for the word, or its final result.

    The route keeps nothing between calls: the add-on sends all the
    choices made so far with every call (design doc 4.4). The word is
    converted here, once, so the resolver sees clean text. Choices
    that do not fit the word give 422 with the resolver's message.
    Any other error gives 500.
    """
    word = field_text(body.word)
    sources = parts.sources
    pitch_check = PitchDataCheck(
        sources.pitch, sources.dictionary, sources.lookup_indexes
    )
    with closing(open_connection(parts.database_path)) as connection:
        try:
            result = resolve(
                word,
                Choices.from_dict(body.choices),
                sources.lookup_indexes,
                DeckMirror(connection),
                body.regenerating_note_id,
                pitch_check,
            )
        except InvalidChoicesError as error:
            raise refused(str(error)) from error
    return result.to_dict()


def refused(message: str) -> HTTPException:
    """Return the 422 answer with this message."""
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, message)


def converted_row(raw: RawKnownWord) -> KnownWordRow:
    """Return the row to store, with its three fields converted.

    This is the only place that converts them: a second conversion
    would drop text such as <b> that was escaped in the field (design
    doc 10, item 3).
    """
    return KnownWordRow(
        note_id=raw.note_id,
        note_type=raw.note_type,
        expression=field_text(raw.expression),
        reading=reading_to_kana(raw.reading),
        meaning=field_text(raw.meaning),
        is_known=raw.is_known,
    )
