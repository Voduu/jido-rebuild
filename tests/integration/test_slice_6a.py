"""One run of slice 6a, from the pool to the files (14.3).

Five words go through as a front end would send them: three become
cards on a CardPool, one has no match and one is skipped. The model
and the speech service are fakes, so nothing reaches the network, and
every file lands in tmp_path.
"""

import json
import sqlite3
import tempfile
import zipfile
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import anthropic
import httpx2
import pytest
from support.fake_anthropic import FakeClient
from support.fake_speech import FakeFuture, rate_limited, success

from jido.cards.card_data import CardData
from jido.cards.furigana import FuriganaStatus, StepOutcome
from jido.db.connection import open_connection
from jido.db.migrate import apply_migrations
from jido.export.package import ExportCard, write_package
from jido.lookup.jmdict import format_jmdict_version
from jido.pipeline import CardPool, Deps
from jido.resolution.decisions import Resolved
from jido.runlog.records import RunRecord, WordOutcome, WordRecord
from jido.runlog.summary import run_log
from jido.runlog.write import write_log
from jido.sentences.prompt import PROMPT_VERSION

# This file is tests/integration/, two folders below the root.
MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"

DECK_NAME = "日本語：単語"
MODEL = "claude-sonnet-5-5"
JMDICT_VERSION = format_jmdict_version("3.6.2", "2026-11-23")
# 09:05 PM on the day before in Los Angeles.
CREATED_AT = int(datetime(2026, 12, 24, 5, 5, tzinfo=UTC).timestamp())

COLLECTION_FILE = "collection.anki2"
FIELD_SEPARATOR = "\x1f"
FIELD_COUNT = 10

DONE = StepOutcome("✓", "")

# (a) The reply and both audio calls succeed.
NOBORU = Resolved(
    user_input="登る",
    entry_id=1352570,
    reading="のぼる",
    meaning="to ascend; to go up; to climb",
    sense_number=1,
)
NOBORU_DATA = CardData(
    expression="登る",
    meaning="to ascend; to go up; to climb",
    reading="のぼる",
    reading_field="登[のぼ]る",
    reading_kana="のぼる",
    furigana_status=FuriganaStatus.FOUND,
    pitch_accent="<svg>1</svg>",
    pitch_type=1,
    pitch_manual=False,
    pitch_source="登る",
    notes="<div>五段動詞／自動詞</div>",
    furigana_step=DONE,
    pitch_step=DONE,
)
# (b) The model call fails. The entry ids of (b) and (c) are made up.
TOZANKYAKU = Resolved(
    user_input="登山客",
    entry_id=2000,
    reading="とざんきゃく",
    meaning="mountain climber",
    sense_number=1,
)
TOZANKYAKU_DATA = CardData(
    expression="登山客",
    meaning="mountain climber",
    reading="とざんきゃく",
    reading_field="登[と]山[ざん]客[きゃく]",
    reading_kana="とざんきゃく",
    furigana_status=FuriganaStatus.FOUND,
    pitch_accent="<svg>2</svg>",
    pitch_type=3,
    pitch_manual=False,
    pitch_source="登山客",
    notes="<div>名詞</div>",
    furigana_step=DONE,
    pitch_step=DONE,
)
# (c) Every attempt at the expression audio fails.
MEZASU = Resolved(
    user_input="目指す",
    entry_id=3000,
    reading="めざす",
    meaning="to aim at; to aim for",
    sense_number=1,
)
MEZASU_DATA = CardData(
    expression="目指す",
    meaning="to aim at; to aim for",
    reading="めざす",
    reading_field="目[め]指[ざ]す",
    reading_kana="めざす",
    furigana_status=FuriganaStatus.FOUND,
    pitch_accent="<svg>3</svg>",
    pitch_type=3,
    pitch_manual=False,
    pitch_source="目指す",
    notes="<div>五段動詞／他動詞</div>",
    furigana_step=DONE,
    pitch_step=DONE,
)

SPAN = '<span style="color: rgb(177, 156, 217);"><b>'
SPAN_END = "</b></span>"
SENTENCES = {
    "登る": (
        f"毎朝、近くの山に{SPAN}登り{SPAN_END}ます。",
        f"Every morning I {SPAN}climb{SPAN_END} the mountain near my house.",
    ),
    "目指す": (
        f"チームは優勝を{SPAN}目指して{SPAN_END}います。",
        f"The team is {SPAN}aiming for{SPAN_END} the championship.",
    ),
}

EXPECTED_LOG = """\
=== Jido Import Log ===
Deck: 日本語：単語
Date: 2026-12-23 09:05 PM
Model: claude-sonnet-5-5 · Prompt: v5 · JMdict: 3.6.2 (2026-11-23) \
· Window: 14 days
Words processed: 5
Sentences: 2 generated, 2 on first attempt
Cards created: 3
    Complete: 1
    No sentence: 1
        ✗ 登山客: API error: Connection error.
    Audio failed: 1
        ✗ 目指す: expression audio
Cards not created: 2
    No match found: 1
        吉田ルート
    Skipped: 1
        登山 (duplicate, existing card kept)

=== Detailed Log ===
1. 登る: to ascend; to go up; to climb
    ✓ Dictionary lookup
    ✓ Furigana
    ✓ Pitch accent
    ✓ Sentence generation
    ✓ Expression audio
    ✓ Sentence audio
2. 吉田ルート
    ✗ Dictionary lookup (no match found)
    Remaining steps not run
3. 登山客: mountain climber
    ✓ Dictionary lookup
    ✓ Furigana
    ✓ Pitch accent
    ✗ Sentence generation (API error: Connection error.)
    ✓ Expression audio
    – Sentence audio (no sentence)
4. 登山
    – Dictionary lookup (duplicate, existing card kept)
    Remaining steps not run
5. 目指す: to aim at; to aim for
    ✓ Dictionary lookup
    ✓ Furigana
    ✓ Pitch accent
    ✓ Sentence generation
    ✗ Expression audio (Error, TooManyRequests: Too many requests)
    ✓ Sentence audio
"""


class SynthesizerByText:
    """Fails for the expression of (c) and succeeds for other texts.

    The result depends on the text and not on the call order, so the
    two workers can share it.
    """

    def speak_text_async(self, text: str) -> FakeFuture:
        if text == MEZASU.user_input:
            return FakeFuture(rate_limited())
        return FakeFuture(success())


def reply(user_message: str) -> str:
    word = user_message.removeprefix("Expression: ").split("; Meaning: ")[0]
    if word == TOZANKYAKU.user_input:
        raise anthropic.APIConnectionError(
            request=httpx2.Request(
                "POST", "https://api.anthropic.com/v1/messages"
            )
        )
    japanese, english = SENTENCES[word]
    return json.dumps(
        {"japanese": japanese, "english": english}, ensure_ascii=False
    )


def make_deps(audio_dir: Path) -> Deps:
    return Deps(
        client=FakeClient(reply),
        model=MODEL,
        max_tokens=4000,
        system_prompt="You write one sentence.",
        prompt_version=PROMPT_VERSION,
        jmdict_version=JMDICT_VERSION,
        clock=lambda: CREATED_AT,
        audio_dir=audio_dir,
        audio_retries=1,
        audio_first_wait_seconds=0.0,
        synthesizer=SynthesizerByText(),
    )


def package_fields(package_path: Path, folder: Path) -> list[list[str]]:
    # The ten fields of each note, in the order the notes were added.
    with zipfile.ZipFile(package_path) as package:
        package.extract(COLLECTION_FILE, folder)
    with closing(sqlite3.connect(folder / COLLECTION_FILE)) as collection:
        rows = collection.execute("SELECT flds FROM notes ORDER BY id")
        return [fields.split(FIELD_SEPARATOR) for (fields,) in rows]


def check_package(cards: list[ExportCard], folder: Path) -> None:
    package_path = folder / "run.apkg"
    write_package(cards, DECK_NAME, package_path)
    notes = package_fields(package_path, folder)
    assert [len(fields) for fields in notes] == [FIELD_COUNT] * 3
    assert notes == [list(card.fields) for card in cards]


def check_attempts(database_path: Path) -> None:
    # The workers insert in the order they finish, so the rows are
    # read by word.
    with closing(open_connection(database_path)) as connection:
        rows = connection.execute(
            "SELECT word, kept, problem FROM generation_attempts"
        ).fetchall()
    assert sorted(rows) == sorted(
        [
            ("登る", 1, None),
            ("登山客", 1, "api_error"),
            ("目指す", 1, None),
        ]
    )


def test_a_run_from_the_pool_to_the_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # genanki leaves its temporary collection file behind, so it is
    # sent into tmp_path, as in tests/unit/export/test_package.py.
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    audio_dir = tmp_path / "audio"
    audio_dir.mkdir()
    database_path = tmp_path / "jido.db"
    with closing(open_connection(database_path)) as connection:
        apply_migrations(connection, MIGRATIONS_DIR)

    deps = make_deps(audio_dir)
    with CardPool(deps, database_path, worker_count=2) as pool:
        pool.submit(NOBORU, NOBORU_DATA)
        pool.submit(TOZANKYAKU, TOZANKYAKU_DATA)
        pool.submit(MEZASU, MEZASU_DATA)
        noboru, tozankyaku, mezasu = pool.results()
    cards = [result.export_card for result in (noboru, tozankyaku, mezasu)]

    check_package(cards, tmp_path)
    check_attempts(database_path)

    # 登る has two files, and the other two cards have one each.
    named_files = [path for card in cards for path in card.audio_paths]
    assert len(named_files) == 4
    assert sorted(audio_dir.iterdir()) == sorted(named_files)

    # The front end makes the records of the words without a card.
    no_match = WordRecord("吉田ルート", WordOutcome.NO_MATCH)
    skipped = WordRecord(
        "登山",
        WordOutcome.SKIPPED,
        skip_reason="duplicate, existing card kept",
    )
    run = RunRecord(
        deck_name=DECK_NAME,
        created_at=CREATED_AT,
        timezone="America/Los_Angeles",
        model=deps.model,
        prompt_version=deps.prompt_version,
        jmdict_version=deps.jmdict_version,
        window_days=14,
        words=(noboru.word, no_match, tozankyaku.word, skipped, mezasu.word),
    )
    log_path = tmp_path / "run.log"
    write_log(log_path, run_log(run))
    assert log_path.read_text(encoding="utf-8") == EXPECTED_LOG
