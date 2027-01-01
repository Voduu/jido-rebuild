"""Tests for the server's routes (design doc 11.5, 14.3 slice 6b)."""

import base64
import json
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Event, Lock
from types import SimpleNamespace
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient
from support.fake_anthropic import FakeClient, Handler
from support.fake_speech import (
    CLIP,
    FakeSynthesizer,
    SameResultSynthesizer,
    success,
)

from jido.audio.names import expression_audio_name, sentence_audio_name
from jido.cards.card_data import CardSources
from jido.cards.furigana import FuriganaIndex, FuriganaSegment
from jido.cards.kanji import Kanjidic
from jido.cards.pitch import PitchIndex
from jido.cards.pitch_diagram import pitch_svg
from jido.db.connection import open_connection
from jido.db.known_words import KnownWordRow, replace_known_words
from jido.db.migrate import apply_migrations
from jido.lookup.index import LookupIndexes
from jido.lookup.jmdict import Dictionary
from jido.pipeline import CardPool, Deps
from jido.server.app import create_app
from jido.settings import Settings
from jido.startup import AppParts

# This file is tests/unit/server/, three folders below the root.
PROJECT_ROOT = Path(__file__).resolve().parents[3]
MIGRATIONS_DIR = PROJECT_ROOT / "migrations"
REPLY_PATH = (
    PROJECT_ROOT / "tests" / "fixtures" / "sentences" / "reply_ok.json"
)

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

# The made-up furigana and kanji data, for the word of generate.
FURIGANA = FuriganaIndex(
    rows_by_text={
        "登る": {
            "のぼる": (
                FuriganaSegment("登", "のぼ"),
                FuriganaSegment("る", None),
            )
        }
    },
    row_count=1,
    duplicate_keys=(),
)
KANJIDIC = Kanjidic(
    meanings_by_character={"登": ("ascend", "climb up")},
    version="test",
    dict_date=None,
    character_count=1,
)

# What /resolve returns for 登る with a downstep entered by hand.
RESOLVED = {
    "user_input": "登る",
    "entry_id": NOBORU_ID,
    "reading": "のぼる",
    "meaning": NOBORU_SENSE_1,
    "sense_number": 1,
    "manual_downstep": 0,
}

WORKER_COUNT = 10
REQUEST_COUNT = 12
# How long a fake call waits for the tenth call to start.
FULL_POOL_TIMEOUT_SECONDS = 2.0
# How long it then waits for an eleventh, which must not start.
EXTRA_CALL_WAIT_SECONDS = 0.2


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
def sources(
    jmdict_extract: Dictionary, jmdict_extract_indexes: LookupIndexes
) -> CardSources:
    return CardSources(
        dictionary=jmdict_extract,
        lookup_indexes=jmdict_extract_indexes,
        furigana=FURIGANA,
        pitch=PITCH,
        kanjidic=KANJIDIC,
        overrides={},
    )


def make_parts(
    database_path: Path, sources: CardSources, deps: Deps, worker_count: int
) -> AppParts:
    # The pool is a real one. It starts no thread until a word is
    # submitted.
    return AppParts(
        settings=Settings(),
        data_dir=database_path.parent,
        audio_dir=database_path.parent,
        database_path=database_path,
        sources=sources,
        deps=deps,
        pool=CardPool(deps, database_path, worker_count),
    )


@pytest.fixture
def client(database_path: Path, sources: CardSources) -> Iterator[TestClient]:
    # The sync uses only the clock of deps, and resolve none of it.
    deps = cast(Any, SimpleNamespace(clock=lambda: NEW_SYNC))
    parts = make_parts(database_path, sources, deps, worker_count=1)
    # The with block runs the lifespan, as the server does.
    with TestClient(create_app(parts)) as test_client:
        yield test_client


def generating_client(
    database_path: Path,
    sources: CardSources,
    handler: Handler,
    synthesizer: FakeSynthesizer | None = None,
) -> TestClient:
    # The model answers through the handler, and every synthesis
    # returns CLIP. A test that counts the speech calls passes its
    # own synthesizer. The caller enters the client, which runs the
    # lifespan.
    deps = Deps(
        client=cast(Any, FakeClient(handler)),
        model="claude-sonnet-5-5",
        max_tokens=2500,
        system_prompt="You write one sentence.",
        prompt_version="v5",
        jmdict_version="3.6.2 (2026-11-23)",
        clock=lambda: NEW_SYNC,
        audio_dir=database_path.parent,
        audio_retries=0,
        audio_first_wait_seconds=0.0,
        synthesizer=cast(Any, synthesizer or SameResultSynthesizer(success())),
    )
    parts = make_parts(database_path, sources, deps, WORKER_COUNT)
    return TestClient(create_app(parts))


def saved_reply(user_message: str) -> str:
    # The text block of the saved reply, whose sentence is for 登る.
    content = json.loads(REPLY_PATH.read_text(encoding="utf-8"))["content"]
    (text,) = [block["text"] for block in content if block["type"] == "text"]
    return text


def recording_handler(user_messages: list[str]) -> Handler:
    # Answers with the saved reply and records each model call.
    def handler(user_message: str) -> str:
        user_messages.append(user_message)
        return saved_reply(user_message)

    return handler


def attempt_words(database_path: Path) -> list[str]:
    with closing(open_connection(database_path)) as connection:
        rows = connection.execute("SELECT word FROM generation_attempts")
        return [word for (word,) in rows]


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


@pytest.mark.parametrize(
    ("wrong", "error_type", "key"),
    [
        pytest.param(
            {"deck": "Mining"}, "extra_forbidden", "deck", id="unknown-key"
        ),
        pytest.param({"note_id": "2"}, "int_type", "note_id", id="wrong-type"),
    ],
)
def test_malformed_row_is_refused_and_keeps_the_old_rows(
    client: TestClient,
    database_path: Path,
    wrong: dict[str, object],
    error_type: str,
    key: str,
) -> None:
    # The first row is good, so the whole snapshot must be refused.
    rows = [raw_row(1), raw_row(2) | wrong]
    response = client.post("/known-words", json={"rows": rows})

    assert response.status_code == 422
    (error,) = response.json()["detail"]
    assert error["type"] == error_type
    assert error["loc"] == ["body", "rows", 1, key]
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


def test_resolve_refuses_an_unknown_key(client: TestClient) -> None:
    # If the misspelled key were dropped, the note being regenerated
    # would be reported as its own duplicate.
    body = {
        "word": "上る",
        "choices": {},
        "regenerating_noteid": NOBORU_NOTE_ID,
    }
    response = client.post("/resolve", json=body)

    assert response.status_code == 422
    (error,) = response.json()["detail"]
    assert error["type"] == "extra_forbidden"
    assert error["loc"] == ["body", "regenerating_noteid"]


def test_generate_returns_the_card_and_stores_the_attempt(
    database_path: Path, sources: CardSources
) -> None:
    with generating_client(database_path, sources, saved_reply) as client:
        response = client.post("/generate", json=RESOLVED)

    assert response.status_code == 200
    card = response.json()
    assert list(card) == ["fields", "audio", "steps"]

    expression_file = expression_audio_name("登る", "のぼる")
    sentence_file = sentence_audio_name(
        "天気がいいから、明日、友達と山に登ります。"
    )
    # The downstep 0 gives Pitch Type 1, whose color is green.
    span = '<span style="color: rgb(141, 211, 111);"><b>'
    assert card["fields"] == {
        "expression": "登る",
        "meaning": NOBORU_SENSE_1,
        "reading": "登[のぼ]る",
        "sentence": "天気がいいから、明日、友達と山に"
        f"{span}登ります</b></span>。",
        "sentence_meaning": "Since the weather is nice, I'm going to "
        f"{span}climb</b></span> the mountain with my friend tomorrow.",
        "pitch_accent": pitch_svg("のぼる", 0),
        "pitch_type": "1",
        "audio": f"[sound:{expression_file}]",
        "sentence_audio": f"[sound:{sentence_file}]",
        "notes": '<div class="jido-pos" style="margin-bottom:0.6em">'
        "五段動詞／自動詞</div>"
        '<div class="jido-kanji" style="margin-bottom:0.6em">'
        "<b>登</b>: ascend, climb up</div>",
    }

    names = [entry["file_name"] for entry in card["audio"]]
    assert names == [expression_file, sentence_file]
    clips = [base64.b64decode(entry["base64"]) for entry in card["audio"]]
    assert clips == [CLIP, CLIP]

    done = {"mark": "✓", "wording": "", "group": None, "summary": ""}
    assert card["steps"] == [
        {"name": "Furigana"} | done,
        {
            "name": "Pitch accent",
            "mark": "✎",
            "wording": "entered manually",
            "group": "needed input",
            "summary": "pitch accent entered manually",
        },
        {"name": "Sentence generation"} | done,
        {"name": "Expression audio"} | done,
        {"name": "Sentence audio"} | done,
    ]
    assert attempt_words(database_path) == ["登る"]


@pytest.mark.parametrize(
    ("wrong", "message"),
    [
        pytest.param({"entry_id": 1}, "no JMdict entry with id 1", id="entry"),
        pytest.param({"sense_number": 99}, "no sense numbered 99", id="sense"),
        pytest.param(
            {"reading": "あがる"}, "no reading 'あがる'", id="reading"
        ),
    ],
)
def test_generate_refuses_a_word_that_does_not_fit_the_entry(
    database_path: Path,
    sources: CardSources,
    wrong: dict[str, object],
    message: str,
) -> None:
    with generating_client(database_path, sources, saved_reply) as client:
        response = client.post("/generate", json=RESOLVED | wrong)

    assert response.status_code == 422
    assert message in response.json()["detail"]


def test_generate_refuses_an_unknown_key_before_any_paid_call(
    database_path: Path, sources: CardSources
) -> None:
    # If the key were dropped, the card would get a skipped pitch.
    body: dict[str, object] = dict(RESOLVED)
    body["downstep"] = 2
    del body["manual_downstep"]
    user_messages: list[str] = []
    synthesizer = FakeSynthesizer([success(), success()])
    with generating_client(
        database_path, sources, recording_handler(user_messages), synthesizer
    ) as client:
        response = client.post("/generate", json=body)

    assert response.status_code == 422
    (error,) = response.json()["detail"]
    assert error["type"] == "extra_forbidden"
    assert error["loc"] == ["body", "downstep"]
    assert len(user_messages) == 0
    assert len(synthesizer.texts) == 0


def test_generate_refuses_a_boolean_downstep_before_the_model_call(
    database_path: Path, sources: CardSources
) -> None:
    # Python counts True as 1, which would be a downstep.
    user_messages: list[str] = []
    with generating_client(
        database_path, sources, recording_handler(user_messages)
    ) as client:
        response = client.post(
            "/generate", json=RESOLVED | {"manual_downstep": True}
        )

    assert response.status_code == 422
    (error,) = response.json()["detail"]
    assert error["type"] == "int_type"
    assert error["loc"] == ["body", "manual_downstep"]
    assert len(user_messages) == 0


def test_twelve_generate_requests_run_ten_at_a_time(
    database_path: Path, sources: CardSources
) -> None:
    lock = Lock()
    running = 0
    peak = 0
    pool_is_full = Event()
    extra_call_started = Event()

    def handler(user_message: str) -> str:
        nonlocal running, peak
        with lock:
            running += 1
            peak = max(peak, running)
            if running == WORKER_COUNT:
                pool_is_full.set()
            if running > WORKER_COUNT:
                extra_call_started.set()
        pool_is_full.wait(FULL_POOL_TIMEOUT_SECONDS)
        # Ten calls stay open here, so an eleventh would be counted.
        extra_call_started.wait(EXTRA_CALL_WAIT_SECONDS)
        with lock:
            running -= 1
        return saved_reply(user_message)

    # The route does not check user_input, so each request gets a word
    # of its own and its row can be told apart.
    words = [f"登る{number}" for number in range(REQUEST_COUNT)]
    with (
        generating_client(database_path, sources, handler) as client,
        ThreadPoolExecutor(max_workers=REQUEST_COUNT) as senders,
    ):
        responses = list(
            senders.map(
                lambda word: client.post(
                    "/generate", json=RESOLVED | {"user_input": word}
                ),
                words,
            )
        )

    statuses = [response.status_code for response in responses]
    assert statuses == [200] * REQUEST_COUNT
    assert peak == WORKER_COUNT
    assert sorted(attempt_words(database_path)) == sorted(words)
