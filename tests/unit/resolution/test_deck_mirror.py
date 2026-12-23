"""Tests for the deck mirror as a DeckLookup (4.6, 11.2)."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest

from jido.db.connection import open_connection
from jido.db.known_words import KnownWordRow, replace_known_words
from jido.db.migrate import apply_migrations
from jido.lookup.jmdict import Dictionary
from jido.resolution.deck_mirror import DeckMirror
from jido.resolution.duplicates import ExistingNote, find_duplicates

# This file is tests/unit/resolution/test_deck_mirror.py: parents[3]
# is the repository.
MIGRATIONS_DIR = Path(__file__).resolve().parents[3] / "migrations"
SYNCED_AT = 1_766_500_000

# The のぼる entry of the pinned extract and the text of its sense 1.
NOBORU_ID = "1352570"
SENSE_1 = "to ascend; to go up; to climb"


@pytest.fixture
def database() -> Iterator[sqlite3.Connection]:
    # The fixture of tests/db/conftest.py is only visible to the
    # tests below tests/db, so this file builds its own database.
    with closing(open_connection(":memory:")) as connection:
        apply_migrations(connection, MIGRATIONS_DIR)
        yield connection


def known_word(
    note_id: int, expression: str, reading: str, meaning: str
) -> KnownWordRow:
    return KnownWordRow(
        note_id, "Jido Model", expression, reading, meaning, is_known=True
    )


def mirror_of(database: sqlite3.Connection, *rows: KnownWordRow) -> DeckMirror:
    replace_known_words(database, rows, SYNCED_AT)
    return DeckMirror(database)


def test_note_with_the_same_expression_and_reading_is_returned(
    database: sqlite3.Connection,
) -> None:
    mirror = mirror_of(database, known_word(101, "登る", "のぼる", "to climb"))
    assert mirror.matching("登る", "のぼる") == (
        ExistingNote(101, "登る", "のぼる", "to climb", this_run=False),
    )


def test_other_reading_or_expression_is_not_returned(
    database: sqlite3.Connection,
) -> None:
    mirror = mirror_of(
        database,
        # The same expression with another reading.
        known_word(101, "開く", "あく", "to open"),
        # The same reading with another expression.
        known_word(102, "拓く", "ひらく", "to open up"),
    )
    assert mirror.matching("開く", "ひらく") == ()


def test_empty_table_returns_an_empty_tuple(
    database: sqlite3.Connection,
) -> None:
    assert DeckMirror(database).matching("登る", "のぼる") == ()


def test_matching_notes_are_in_note_id_order(
    database: sqlite3.Connection,
) -> None:
    mirror = mirror_of(
        database,
        known_word(202, "登る", "のぼる", "to go up"),
        known_word(201, "登る", "のぼる", "to climb"),
    )
    notes = mirror.matching("登る", "のぼる")
    assert [note.note_id for note in notes] == [201, 202]


def test_note_that_is_not_known_is_returned_too(
    database: sqlite3.Connection,
) -> None:
    # Design doc 11.2: duplicate detection reads every row. A new or
    # suspended card has is_known 0 and is still an existing note.
    known = known_word(301, "登る", "のぼる", "to climb")
    not_known = replace(known, note_id=302, is_known=False)
    mirror = mirror_of(database, known, not_known)
    notes = mirror.matching("登る", "のぼる")
    assert [note.note_id for note in notes] == [301, 302]


def test_meaning_is_returned_as_stored(database: sqlite3.Connection) -> None:
    # The table holds field text, so "&lt;" is those four characters.
    mirror = mirror_of(database, known_word(101, "記号", "きごう", "&lt;"))
    (note,) = mirror.matching("記号", "きごう")
    assert note.meaning == "&lt;"


def test_find_duplicates_reads_the_mirror(
    database: sqlite3.Connection, jmdict_extract: Dictionary
) -> None:
    senses = jmdict_extract.entry(NOBORU_ID).senses
    mirror = mirror_of(database, known_word(101, "登る", "のぼる", SENSE_1))
    found = find_duplicates(
        "登る", "のぼる", senses, mirror, None, selected_sense=1
    )
    assert [note.note_id for note in found] == [101]
    # The note is read as sense 1, so a card for sense 2 is new.
    assert (
        find_duplicates(
            "登る", "のぼる", senses, mirror, None, selected_sense=2
        )
        == ()
    )
