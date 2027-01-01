"""The routes of the server (design doc 11.5).

The sync and the resolve route are plain defs, so FastAPI runs them on
a worker thread and a slow request does not block the others. Each
opens its own database connection, as the workers of the card pool do
(design doc 11.4). The generate route is an async def: its work runs
on the card pool, and waiting for it holds no thread.
"""

import asyncio
import base64
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status

from ..cards.card_data import InvalidCardInputError, build_card_data
from ..cards.pitch import PitchDataCheck
from ..db.connection import open_connection
from ..db.known_words import (
    EmptySnapshotError,
    KnownWordRow,
    replace_known_words,
)
from ..field_text import field_text
from ..kana import reading_to_kana
from ..pipeline import CardResult
from ..resolution.decisions import (
    Choices,
    InvalidChoicesError,
    JsonObject,
    Resolved,
)
from ..resolution.deck_mirror import DeckMirror
from ..resolution.resolver import resolve
from ..runlog.records import StepRecord
from ..startup import AppParts
from .schemas import (
    AudioFile,
    CardStep,
    GenerateRequest,
    GenerateResponse,
    KnownWordsRequest,
    KnownWordsResponse,
    RawKnownWord,
    ResolveRequest,
)

# The 422 messages of a refused snapshot.
EMPTY_SNAPSHOT_MESSAGE = "the snapshot holds no rows"
BAD_ROW_MESSAGE = "the snapshot holds a row that cannot be stored"

# The keys of the ten card fields in a generate response (design doc
# 4.4), in the order of FIELD_NAMES in jido.export.model.
CARD_FIELD_KEYS = (
    "expression",
    "meaning",
    "reading",
    "sentence",
    "sentence_meaning",
    "pitch_accent",
    "pitch_type",
    "audio",
    "sentence_audio",
    "notes",
)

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


@router.post("/generate")
async def generate_resolved_word(
    body: GenerateRequest, parts: Annotated[AppParts, Depends(app_parts)]
) -> GenerateResponse:
    """Generate the card of a resolved word and return it.

    The word runs on the card pool, which limits how many words run
    at once (design doc 11.5). A value that does not fit the
    dictionary or the pitch data gives 422. A failed model or speech
    call still gives a card, and its steps say what failed (design
    doc 4.4). Any other error gives 500.
    """
    resolved = Resolved(
        user_input=body.user_input,
        entry_id=body.entry_id,
        reading=body.reading,
        meaning=body.meaning,
        sense_number=body.sense_number,
        manual_downstep=body.manual_downstep,
    )
    try:
        card_data = build_card_data(
            resolved, parts.sources, parts.settings.kanji_meanings
        )
    except InvalidCardInputError as error:
        raise refused(str(error)) from error
    future = parts.pool.submit(resolved, card_data)
    return generate_response(await asyncio.wrap_future(future))


def generate_response(result: CardResult) -> GenerateResponse:
    """Return the response for a generated card."""
    card = result.export_card
    return GenerateResponse(
        fields=dict(zip(CARD_FIELD_KEYS, card.fields, strict=True)),
        audio=[audio_file(path) for path in card.audio_paths],
        steps=[card_step(step) for step in result.word.steps],
    )


def audio_file(path: Path) -> AudioFile:
    """Return the name and the content of one audio file.

    The file stays in the audio folder (design doc 11.6).
    """
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return AudioFile(file_name=path.name, base64=encoded)


def card_step(step: StepRecord) -> CardStep:
    """Return one step record as the response holds it."""
    return CardStep(
        name=step.name,
        mark=step.mark,
        wording=step.wording,
        group=None if step.group is None else step.group.value,
        summary=step.summary,
    )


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
