"""Tests for the server's routes (design doc 11.5, 14.3 slice 6b)."""

from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

from jido.cards.card_data import CardSources
from jido.cards.pitch import PitchIndex
from jido.db.connection import open_connection
from jido.db.known_words import KnownWordRow, replace_known_words
from jido.db.migrate import apply_migrations
from jido.lookup.index import LookupIndexes
from jido.lookup.jmdict import Dictionary
from jido.pipeline import CardPool
from jido.server.app import create_app
from jido.settings import Settings
from jido.startup import AppParts

# This file is tests/unit/server/, three folders below the root.
MIGRATIONS_DIR = Path(__file__).resolve().parents[3] / "migrations"

OLD_SYNC = 1_766_500_000
NEW_SYNC = 1_766_600_000

OLD_ROW = KnownWordRow(
    1698500000000, "Japanese vocab", "本棚", "ほんだな", "bookshelf", True
)
OLD_STORED = [
    (
        1698500000000,
        "Japanese vocab",
        "本棚",
        "ほんだな",
        "bookshelf",
        1,
        OLD_SYNC,
    )
]

# The made-up pitch data: 学校 has a row and no other word does, so
# 上る needs the pitch prompt.
PITCH = PitchIndex(downsteps={("学校", "がっこう"): 0}, row_count=1)

NOBORU_ID = 1352570
AGARU_ID = 1352290
NOBORU_NOTE_ID = 1698500000001
OTHER_NOTE_ID = 1698500000002
NOBORU_SENSE_1 = "to ascend; to go up; to climb"
NOBORU_ROW = KnownWordRow(
    NOBORU_NOTE_ID, "Jido Model", "上る", "のぼる", NOBORU_SENSE_1, True
)
# The choices at 上る before the duplicate prompt. The entry has one
# reading, which the resolver takes without asking.
NOBORU_CHOICES = {"entry_id": NOBORU_ID, "sense": 1}


@pytest.fixture
def database_path(tmp_path: Path) -> Path:
    # A migrated database that holds the one row of an earlier sync.
    path = tmp_path / "jido.db"
    with closing(open_connection(path)) as connection:
        apply_migrations(connection, MIGRATIONS_DIR)
        replace_known_words(connection, [OLD_ROW], OLD_SYNC)
    return path


@pytest.fixture
def noboru_in_deck(database_path: Path) -> None:
    # The deck mirror holds one note: 上る (のぼる) with sense 1.
    with closing(open_connection(database_path)) as connection:
        replace_known_words(connection, [NOBORU_ROW], OLD_SYNC)


@pytest.fixture
def client(
    tmp_path: Path,
    database_path: Path,
    jmdict_extract: Dictionary,
    jmdict_extract_indexes: LookupIndexes,
) -> Iterator[TestClient]:
    # The sync uses only the clock and the database path, and resolve
    # the dictionary, the pitch data and the database path. The pool
    # is a real one, which starts no thread until a word is submitted.
    placeholder = cast(Any, None)
    sources = CardSources(
        dictionary=jmdict_extract,
        lookup_indexes=jmdict_extract_indexes,
        furigana=placeholder,
        pitch=PITCH,
        kanjidic=placeholder,
        overrides=placeholder,
    )
    deps = cast(Any, SimpleNamespace(clock=lambda: NEW_SYNC))
    parts = AppParts(
        settings=Settings(),
        data_dir=tmp_path,
        audio_dir=tmp_path,
        database_path=database_path,
        sources=sources,
        deps=deps,
        pool=CardPool(deps, database_path, worker_count=1),
    )
    # The with block runs the lifespan, as the server does.
    with TestClient(create_app(parts)) as test_client:
        yield test_client


def stored_rows(database_path: Path) -> list[tuple[object, ...]]:
    with closing(open_connection(database_path)) as connection:
        return connection.execute(
            "SELECT note_id, note_type, expression, reading, meaning, "
            "is_known, updated_at FROM known_words ORDER BY note_id"
        ).fetchall()


def raw_row(note_id: int) -> dict[str, object]:
    # A note as Anki stores it, with HTML and furigana brackets.
    return {
        "note_id": note_id,
        "note_type": "Jido Model",
        "expression": "<b>食べる</b>",
        "reading": "食[た]べる",
        "meaning": "&lt;b&gt;x",
        "is_known": False,
    }


def test_sync_converts_each_field_once(
    client: TestClient, database_path: Path
) -> None:
    response = client.post("/known-words", json={"rows": [raw_row(1)]})

    assert response.status_code == 200
    assert response.json() == {"stored": 1}
    # A second conversion would drop the <b> of the meaning.
    assert stored_rows(database_path) == [
        (1, "Jido Model", "食べる", "たべる", "<b>x", 0, NEW_SYNC)
    ]


def test_empty_snapshot_is_refused_and_keeps_the_old_rows(
    client: TestClient, database_path: Path
) -> None:
    response = client.post("/known-words", json={"rows": []})

    assert response.status_code == 422
    assert stored_rows(database_path) == OLD_STORED


def test_repeated_note_id_is_refused_and_keeps_the_old_rows(
    client: TestClient, database_path: Path
) -> None:
    rows = [raw_row(1), raw_row(2), raw_row(1)]
    response = client.post("/known-words", json={"rows": rows})

    assert response.status_code == 422
    assert stored_rows(database_path) == OLD_STORED


def needs_decision(
    kind: str, options: list[dict[str, object]], extras: list[str]
) -> dict[str, object]:
    decision = {"kind": kind, "options": options, "extras": extras}
    return {"status": "needs_decision", "decision": decision}


@pytest.mark.usefixtures("noboru_in_deck")
@pytest.mark.parametrize(
    ("word", "choices", "expected"),
    [
        pytest.param(
            "上る",
            {},
            needs_decision(
                "entry",
                [
                    {
                        "entry_id": NOBORU_ID,
                        "written_forms": ["上る", "登る", "昇る"],
                        "readings": ["のぼる"],
                        "first_gloss": "to ascend",
                        "common": True,
                    },
                    {
                        "entry_id": AGARU_ID,
                        "written_forms": ["上がる", "上る", "騰がる", "上ル"],
                        "readings": ["あがる"],
                        "first_gloss": "to rise",
                        "common": True,
                    },
                ],
                ["skip"],
            ),
            id="entry",
        ),
        pytest.param(
            "麦酒",
            {},
            needs_decision(
                "reading",
                [{"reading": "ばくしゅ"}, {"reading": "ビール"}],
                ["skip"],
            ),
            id="reading",
        ),
        pytest.param(
            "昇る",
            {},
            needs_decision(
                "sense",
                [
                    {
                        "number": 2,
                        "glosses": [
                            "to ascend (as a natural process, e.g. the Sun)",
                            "to rise",
                        ],
                    },
                    {"number": 4, "glosses": ["to be promoted"]},
                ],
                ["skip"],
            ),
            id="sense",
        ),
        pytest.param(
            "上る",
            NOBORU_CHOICES,
            needs_decision(
                "duplicate",
                [
                    {
                        "note_id": NOBORU_NOTE_ID,
                        "expression": "上る",
                        "reading": "のぼる",
                        "meaning": NOBORU_SENSE_1,
                        "this_run": False,
                    }
                ],
                ["skip", "continue", "back"],
            ),
            id="duplicate",
        ),
        pytest.param(
            "上る",
            NOBORU_CHOICES | {"duplicate": "continue"},
            needs_decision(
                "pitch",
                [
                    {
                        "typed_form": "上る",
                        "reading": "のぼる",
                        "max_downstep": 3,
                    }
                ],
                ["skip", "back"],
            ),
            id="pitch",
        ),
        pytest.param(
            "上る",
            NOBORU_CHOICES | {"duplicate": "continue", "downstep": 2},
            {
                "status": "resolved",
                "resolved": {
                    "user_input": "上る",
                    "entry_id": NOBORU_ID,
                    "reading": "のぼる",
                    "meaning": NOBORU_SENSE_1,
                    "sense_number": 1,
                    "manual_downstep": 2,
                },
            },
            id="resolved",
        ),
        pytest.param(
            "吉田ルート",
            {},
            {"status": "no_match", "word": "吉田ルート"},
            id="no_match",
        ),
        pytest.param(
            "上る",
            NOBORU_CHOICES | {"skipped_at": "duplicate"},
            {"status": "skipped", "stage": "duplicate"},
            id="skipped",
        ),
    ],
)
def test_resolve_returns_each_decision_kind_and_status(
    client: TestClient,
    word: str,
    choices: dict[str, object],
    expected: dict[str, object],
) -> None:
    response = client.post("/resolve", json={"word": word, "choices": choices})

    assert response.status_code == 200
    assert response.json() == expected


def test_resolve_converts_the_raw_word(client: TestClient) -> None:
    body = {"word": "<b>学校</b>", "choices": {}}
    response = client.post("/resolve", json=body)

    assert response.status_code == 200
    assert response.json()["status"] == "resolved"
    assert response.json()["resolved"]["user_input"] == "学校"


@pytest.mark.usefixtures("noboru_in_deck")
@pytest.mark.parametrize(
    ("regenerating_note_id", "next_kind"),
    [
        # The only matching note is left out, so pitch comes next.
        pytest.param(NOBORU_NOTE_ID, "pitch", id="the-same-note"),
        pytest.param(OTHER_NOTE_ID, "duplicate", id="another-note"),
    ],
)
def test_resolve_ignores_the_note_being_regenerated(
    client: TestClient, regenerating_note_id: int, next_kind: str
) -> None:
    body = {
        "word": "上る",
        "choices": NOBORU_CHOICES,
        "regenerating_note_id": regenerating_note_id,
    }
    response = client.post("/resolve", json=body)

    assert response.status_code == 200
    assert response.json()["decision"]["kind"] == next_kind


@pytest.mark.parametrize(
    ("choices", "message"),
    [
        pytest.param({"entry_id": 1}, "entry 1 is not among", id="entry"),
        # Sense 4 of the entry applies only to 昇る.
        pytest.param(
            {"entry_id": NOBORU_ID, "sense": 4},
            "sense 4 is not among",
            id="sense",
        ),
        pytest.param({"senses": 1}, "unknown key 'senses'", id="unknown-key"),
    ],
)
def test_choices_that_do_not_fit_are_refused(
    client: TestClient, choices: dict[str, object], message: str
) -> None:
    response = client.post(
        "/resolve", json={"word": "上る", "choices": choices}
    )

    assert response.status_code == 422
    assert message in response.json()["detail"]
