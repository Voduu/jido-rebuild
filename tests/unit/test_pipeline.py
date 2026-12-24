"""Tests for the steps of the pipeline (design doc 14.3).

The Anthropic client and the speech synthesizer are fakes; nothing
here reaches the network.
"""

import json
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from threading import Barrier, Event, Lock

import anthropic
import httpx2
import pytest
from support.fake_anthropic import FakeClient, Handler, RecordedCall
from support.fake_speech import (
    CLIP,
    RATE_LIMIT_TEXT,
    TIMEOUT_TEXT,
    FakeSynthesizer,
    SameResultSynthesizer,
    rate_limited,
    success,
    timed_out,
)

from jido.audio.names import (
    clean_sentence,
    expression_audio_name,
    sentence_audio_name,
)
from jido.cards.card_data import CardData
from jido.cards.furigana import FuriganaStatus, StepOutcome
from jido.db.connection import open_connection
from jido.db.generation_attempts import AttemptRow
from jido.db.migrate import apply_migrations
from jido.export.package import ExportCard
from jido.pipeline import (
    AudioResult,
    CardPool,
    CardResult,
    Deps,
    SentenceResult,
    expression_audio,
    furigana_record,
    generate_and_record,
    generate_card,
    generate_sentence,
    pitch_record,
    sentence_audio,
)
from jido.resolution.decisions import Resolved
from jido.runlog.records import (
    StepRecord,
    SummaryGroup,
    WordOutcome,
    WordRecord,
)
from jido.sentences.prompt import build_user_message

SPAN = '<span style="color: rgb(177, 156, 217)">'
JAPANESE = f"毎朝{SPAN}目覚まし</span>が鳴ります。"
ENGLISH = f"The {SPAN}alarm clock</span> rings every morning."
PLAIN_JAPANESE = "毎朝目覚ましが鳴ります。"
PLAIN_ENGLISH = "The alarm clock rings every morning."

# The "&" shows that the raw meaning is used, not the escaped field.
RESOLVED = Resolved(
    user_input="研究開発",
    entry_id=1000,
    reading="けんきゅうかいはつ",
    meaning="research and development; R&D",
    sense_number=1,
)

SYSTEM_PROMPT = "You write one sentence.\nGrammar list (closed):\n～て"
MODEL = "claude-sonnet-5-5"
MAX_TOKENS = 4000
PROMPT_VERSION = "v5"
JMDICT_VERSION = "3.6.2 (2026-11-23)"
NOW = 1_798_088_700
# Two attempts in all, with no real waiting between them.
AUDIO_RETRIES = 1
NO_WAIT = 0.0

MESSAGES_URL = "https://api.anthropic.com/v1/messages"


def reply_text(**fields: str) -> str:
    return json.dumps(fields, ensure_ascii=False)


def replying(text: str) -> Handler:
    return lambda user_message: text


def raising(error: Exception) -> Handler:
    def handler(user_message: str) -> str:
        raise error

    return handler


def make_deps(
    client: FakeClient,
    synthesizer: FakeSynthesizer | SameResultSynthesizer | None = None,
    audio_dir: Path = Path("not-used"),
) -> Deps:
    if synthesizer is None:
        # It has no results, so a sentence test that spoke would fail.
        synthesizer = FakeSynthesizer([])
    return Deps(
        client=client,
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system_prompt=SYSTEM_PROMPT,
        prompt_version=PROMPT_VERSION,
        jmdict_version=JMDICT_VERSION,
        clock=lambda: NOW,
        audio_dir=audio_dir,
        audio_retries=AUDIO_RETRIES,
        audio_first_wait_seconds=NO_WAIT,
        synthesizer=synthesizer,
    )


def audio_deps(synthesizer: FakeSynthesizer, audio_dir: Path) -> Deps:
    # An audio step must not call the model.
    client = FakeClient(raising(AssertionError("the model was called")))
    return make_deps(client, synthesizer, audio_dir)


def expected_row(
    japanese: str, english: str, problem: str | None
) -> AttemptRow:
    return AttemptRow(
        word="研究開発",
        reading="けんきゅうかいはつ",
        meaning="research and development; R&D",
        attempt_number=1,
        japanese=japanese,
        english=english,
        unknown_words=None,
        kept=True,
        problem=problem,
        prompt_version=PROMPT_VERSION,
        model=MODEL,
        jmdict_version=JMDICT_VERSION,
        created_at=NOW,
    )


def test_success() -> None:
    client = FakeClient(
        replying(reply_text(japanese=JAPANESE, english=ENGLISH))
    )
    result = generate_sentence(RESOLVED, make_deps(client))
    assert result == SentenceResult(
        japanese=JAPANESE,
        english=ENGLISH,
        step=StepRecord(
            "Sentence generation", "✓", wording="", group=None, summary=""
        ),
        attempts=(expected_row(JAPANESE, ENGLISH, None),),
    )
    assert client.calls == [
        RecordedCall(
            system_prompt=SYSTEM_PROMPT,
            user_message=build_user_message(
                "研究開発", "research and development; R&D"
            ),
            model=MODEL,
            max_tokens=MAX_TOKENS,
        )
    ]


def test_no_span_keeps_the_sentences() -> None:
    text = reply_text(japanese=PLAIN_JAPANESE, english=PLAIN_ENGLISH)
    client = FakeClient(replying(text))
    result = generate_sentence(RESOLVED, make_deps(client))
    assert result == SentenceResult(
        japanese=PLAIN_JAPANESE,
        english=PLAIN_ENGLISH,
        step=StepRecord(
            "Sentence generation",
            "✗",
            "kept attempt 1 with a highlight problem: no colored span",
            SummaryGroup.HIGHLIGHT_PROBLEM,
            "no colored span",
        ),
        attempts=(expected_row(PLAIN_JAPANESE, PLAIN_ENGLISH, "no_span"),),
    )


def test_invalid_json_gives_no_sentence() -> None:
    client = FakeClient(replying("not json"))
    result = generate_sentence(RESOLVED, make_deps(client))
    assert result == SentenceResult(
        japanese="",
        english="",
        step=StepRecord(
            "Sentence generation",
            "✗",
            "no sentence after 1 attempt: invalid JSON",
            SummaryGroup.NO_SENTENCE,
            "invalid JSON",
        ),
        attempts=(expected_row("", "", "invalid_json"),),
    )


def test_missing_field_gives_no_sentence() -> None:
    client = FakeClient(replying(reply_text(japanese=JAPANESE)))
    result = generate_sentence(RESOLVED, make_deps(client))
    assert result == SentenceResult(
        japanese="",
        english="",
        step=StepRecord(
            "Sentence generation",
            "✗",
            "no sentence after 1 attempt: missing field",
            SummaryGroup.NO_SENTENCE,
            "missing field",
        ),
        attempts=(expected_row("", "", "missing_field"),),
    )


def test_api_error_gives_no_sentence() -> None:
    error = anthropic.APIConnectionError(
        request=httpx2.Request("POST", MESSAGES_URL)
    )
    client = FakeClient(raising(error))
    result = generate_sentence(RESOLVED, make_deps(client))
    assert result == SentenceResult(
        japanese="",
        english="",
        step=StepRecord(
            "Sentence generation",
            "✗",
            "API error: Connection error.",
            SummaryGroup.NO_SENTENCE,
            "API error: Connection error.",
        ),
        attempts=(expected_row("", "", "api_error"),),
    )


def test_other_exception_propagates() -> None:
    client = FakeClient(raising(ValueError("unexpected")))
    with pytest.raises(ValueError, match="unexpected"):
        generate_sentence(RESOLVED, make_deps(client))


# ---------------------------------------------------------------------
# The audio steps
# ---------------------------------------------------------------------


def test_expression_audio_is_written(tmp_path: Path) -> None:
    synthesizer = FakeSynthesizer([success()])
    deps = audio_deps(synthesizer, tmp_path)
    result = expression_audio(RESOLVED, deps)
    path = tmp_path / expression_audio_name("研究開発", "けんきゅうかいはつ")
    assert result == AudioResult(
        path=path, step=StepRecord("Expression audio", "✓")
    )
    assert path.read_bytes() == CLIP
    assert synthesizer.texts == ["研究開発"]


def test_failed_expression_audio_writes_no_file(tmp_path: Path) -> None:
    synthesizer = FakeSynthesizer([timed_out(), rate_limited()])
    deps = audio_deps(synthesizer, tmp_path)
    result = expression_audio(RESOLVED, deps)
    # The wording is the error of the last attempt.
    assert result == AudioResult(
        path=None,
        step=StepRecord(
            "Expression audio",
            "✗",
            RATE_LIMIT_TEXT,
            SummaryGroup.AUDIO_FAILED,
            "expression audio",
        ),
    )
    assert len(synthesizer.texts) == 1 + AUDIO_RETRIES
    assert list(tmp_path.iterdir()) == []


def test_sentence_audio_speaks_the_text_without_tags(
    tmp_path: Path,
) -> None:
    synthesizer = FakeSynthesizer([success()])
    deps = audio_deps(synthesizer, tmp_path)
    result = sentence_audio(JAPANESE, deps)
    path = tmp_path / sentence_audio_name(clean_sentence(JAPANESE))
    assert result == AudioResult(
        path=path, step=StepRecord("Sentence audio", "✓")
    )
    assert path.read_bytes() == CLIP
    assert synthesizer.texts == [PLAIN_JAPANESE]


def test_failed_sentence_audio(tmp_path: Path) -> None:
    synthesizer = FakeSynthesizer([rate_limited(), timed_out()])
    deps = audio_deps(synthesizer, tmp_path)
    result = sentence_audio(JAPANESE, deps)
    assert result == AudioResult(
        path=None,
        step=StepRecord(
            "Sentence audio",
            "✗",
            TIMEOUT_TEXT,
            SummaryGroup.AUDIO_FAILED,
            "sentence audio",
        ),
    )


def test_no_sentence_makes_no_audio_call(tmp_path: Path) -> None:
    synthesizer = FakeSynthesizer([])
    deps = audio_deps(synthesizer, tmp_path)
    result = sentence_audio("", deps)
    assert result == AudioResult(
        path=None, step=StepRecord("Sentence audio", "–", "no sentence")
    )
    assert synthesizer.texts == []


def test_error_while_writing_audio_propagates(tmp_path: Path) -> None:
    synthesizer = FakeSynthesizer([success()])
    deps = audio_deps(synthesizer, tmp_path / "missing")
    with pytest.raises(FileNotFoundError):
        expression_audio(RESOLVED, deps)


# ---------------------------------------------------------------------
# The furigana and pitch records
# ---------------------------------------------------------------------

NOBORU = Resolved(
    user_input="登る",
    entry_id=2000,
    reading="のぼる",
    meaning="to ascend; to go up; to climb",
    sense_number=1,
)

# Each field value differs, so a swapped field shows.
NOBORU_DATA = CardData(
    expression="登る",
    meaning="to ascend; to go up; to climb",
    reading="のぼる",
    reading_field="登[のぼ]る",
    reading_kana="のぼる",
    furigana_status=FuriganaStatus.FOUND,
    pitch_accent="<svg></svg>",
    pitch_type=1,
    pitch_manual=False,
    pitch_source="登る",
    notes="<div>五段動詞／自動詞</div>",
    furigana_step=StepOutcome("✓", ""),
    pitch_step=StepOutcome("✓", ""),
)


@pytest.mark.parametrize(
    ("status", "step", "expected"),
    [
        pytest.param(
            FuriganaStatus.FOUND,
            StepOutcome("✓", ""),
            StepRecord("Furigana", "✓"),
            id="found",
        ),
        pytest.param(
            FuriganaStatus.NOT_APPLICABLE,
            StepOutcome("–", "not applicable"),
            StepRecord("Furigana", "–", "not applicable"),
            id="not applicable",
        ),
        pytest.param(
            FuriganaStatus.NO_DATA,
            StepOutcome("✗", "no data found"),
            StepRecord(
                "Furigana",
                "✗",
                "no data found",
                SummaryGroup.DATA_GAP,
                "furigana (no data found)",
            ),
            id="no data",
        ),
        pytest.param(
            FuriganaStatus.MISMATCHED_READING,
            StepOutcome("✗", "mismatched reading"),
            StepRecord(
                "Furigana",
                "✗",
                "mismatched reading",
                SummaryGroup.DATA_GAP,
                "furigana (mismatched reading)",
            ),
            id="mismatched",
        ),
    ],
)
def test_furigana_record(
    status: FuriganaStatus, step: StepOutcome, expected: StepRecord
) -> None:
    card_data = replace(
        NOBORU_DATA, furigana_status=status, furigana_step=step
    )
    assert furigana_record(card_data) == expected


@pytest.mark.parametrize(
    ("manual", "source", "step", "expected"),
    [
        pytest.param(
            False,
            "登る",
            StepOutcome("✓", ""),
            StepRecord("Pitch accent", "✓"),
            id="found",
        ),
        pytest.param(
            False,
            "ごみ箱",
            StepOutcome("✓", "from ごみ箱"),
            StepRecord("Pitch accent", "✓", "from ごみ箱"),
            id="found through a sibling",
        ),
        pytest.param(
            True,
            None,
            StepOutcome("✎", "entered manually"),
            StepRecord(
                "Pitch accent",
                "✎",
                "entered manually",
                SummaryGroup.NEEDED_INPUT,
                "pitch accent entered manually",
            ),
            id="entered manually",
        ),
        pytest.param(
            False,
            None,
            StepOutcome("–", "no data found, skipped"),
            StepRecord(
                "Pitch accent",
                "–",
                "no data found, skipped",
                SummaryGroup.SKIPPED_BY_USER,
                "pitch accent",
            ),
            id="skipped",
        ),
    ],
)
def test_pitch_record(
    manual: bool, source: str | None, step: StepOutcome, expected: StepRecord
) -> None:
    card_data = replace(
        NOBORU_DATA, pitch_manual=manual, pitch_source=source, pitch_step=step
    )
    assert pitch_record(card_data) == expected


# ---------------------------------------------------------------------
# The whole card
# ---------------------------------------------------------------------

# The model writes the type-0 color; the card gets that of its type 1.
TYPE_1_SPAN = '<span style="color: rgb(141, 211, 111)">'
NOBORU_JAPANESE = f"山に{SPAN}登り</span>ます。"
NOBORU_ENGLISH = f"I {SPAN}climb</span> the mountain."
NOBORU_REPLY = reply_text(japanese=NOBORU_JAPANESE, english=NOBORU_ENGLISH)

EXPRESSION_FILE = expression_audio_name("登る", "のぼる")
SENTENCE_FILE = sentence_audio_name("山に登ります。")


def noboru_row(japanese: str, english: str, problem: str | None) -> AttemptRow:
    return replace(
        expected_row(japanese, english, problem),
        word="登る",
        reading="のぼる",
        meaning="to ascend; to go up; to climb",
    )


def test_generate_card(tmp_path: Path) -> None:
    client = FakeClient(replying(NOBORU_REPLY))
    synthesizer = FakeSynthesizer([success(b"expression"), success(b"sent")])
    deps = make_deps(client, synthesizer, tmp_path)
    result = generate_card(NOBORU, NOBORU_DATA, deps)
    assert result == CardResult(
        export_card=ExportCard(
            fields=(
                "登る",
                "to ascend; to go up; to climb",
                "登[のぼ]る",
                f"山に{TYPE_1_SPAN}登り</span>ます。",
                f"I {TYPE_1_SPAN}climb</span> the mountain.",
                "<svg></svg>",
                "1",
                f"[sound:{EXPRESSION_FILE}]",
                f"[sound:{SENTENCE_FILE}]",
                "<div>五段動詞／自動詞</div>",
            ),
            audio_paths=(tmp_path / EXPRESSION_FILE, tmp_path / SENTENCE_FILE),
        ),
        word=WordRecord(
            word="登る",
            outcome=WordOutcome.CREATED,
            meaning="to ascend; to go up; to climb",
            steps=(
                StepRecord("Furigana", "✓"),
                StepRecord("Pitch accent", "✓"),
                StepRecord("Sentence generation", "✓"),
                StepRecord("Expression audio", "✓"),
                StepRecord("Sentence audio", "✓"),
            ),
            has_sentence=True,
        ),
        attempts=(noboru_row(NOBORU_JAPANESE, NOBORU_ENGLISH, None),),
    )
    assert (tmp_path / EXPRESSION_FILE).read_bytes() == b"expression"
    assert (tmp_path / SENTENCE_FILE).read_bytes() == b"sent"


def test_generate_card_with_an_api_error(tmp_path: Path) -> None:
    error = anthropic.APIConnectionError(
        request=httpx2.Request("POST", MESSAGES_URL)
    )
    synthesizer = FakeSynthesizer([success()])
    deps = make_deps(FakeClient(raising(error)), synthesizer, tmp_path)
    result = generate_card(NOBORU, NOBORU_DATA, deps)
    assert result == CardResult(
        export_card=ExportCard(
            fields=(
                "登る",
                "to ascend; to go up; to climb",
                "登[のぼ]る",
                "",
                "",
                "<svg></svg>",
                "1",
                f"[sound:{EXPRESSION_FILE}]",
                "",
                "<div>五段動詞／自動詞</div>",
            ),
            audio_paths=(tmp_path / EXPRESSION_FILE,),
        ),
        word=WordRecord(
            word="登る",
            outcome=WordOutcome.CREATED,
            meaning="to ascend; to go up; to climb",
            steps=(
                StepRecord("Furigana", "✓"),
                StepRecord("Pitch accent", "✓"),
                StepRecord(
                    "Sentence generation",
                    "✗",
                    "API error: Connection error.",
                    SummaryGroup.NO_SENTENCE,
                    "API error: Connection error.",
                ),
                StepRecord("Expression audio", "✓"),
                StepRecord("Sentence audio", "–", "no sentence"),
            ),
            has_sentence=False,
        ),
        attempts=(noboru_row("", "", "api_error"),),
    )
    assert synthesizer.texts == ["登る"]


def test_generate_card_with_a_lone_surrogate_in_the_reply(
    tmp_path: Path,
) -> None:
    text = r'{"japanese": "毎朝\ud83d登ります", "english": "I climb."}'
    synthesizer = FakeSynthesizer([success()])
    deps = make_deps(FakeClient(replying(text)), synthesizer, tmp_path)
    result = generate_card(NOBORU, NOBORU_DATA, deps)
    # Sentence and Sentence Meaning, then Sentence Audio.
    assert result.export_card.fields[3:5] == ("", "")
    assert result.export_card.fields[8] == ""
    assert result.word.steps[2] == StepRecord(
        "Sentence generation",
        "✗",
        "no sentence after 1 attempt: invalid JSON",
        SummaryGroup.NO_SENTENCE,
        "invalid JSON",
    )
    assert result.attempts == (noboru_row("", "", "invalid_json"),)


def test_generate_card_with_failed_expression_audio(tmp_path: Path) -> None:
    client = FakeClient(replying(NOBORU_REPLY))
    # Both attempts at the expression fail; the sentence succeeds.
    synthesizer = FakeSynthesizer([timed_out(), rate_limited(), success()])
    deps = make_deps(client, synthesizer, tmp_path)
    result = generate_card(NOBORU, NOBORU_DATA, deps)
    assert result.export_card.fields[7:9] == ("", f"[sound:{SENTENCE_FILE}]")
    assert result.export_card.audio_paths == (tmp_path / SENTENCE_FILE,)
    assert result.word.steps[3:] == (
        StepRecord(
            "Expression audio",
            "✗",
            RATE_LIMIT_TEXT,
            SummaryGroup.AUDIO_FAILED,
            "expression audio",
        ),
        StepRecord("Sentence audio", "✓"),
    )
    assert (tmp_path / SENTENCE_FILE).read_bytes() == CLIP


# ---------------------------------------------------------------------
# The card and its attempt rows
# ---------------------------------------------------------------------

# This file is tests/unit/test_pipeline.py: parents[2] is the
# repository.
MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"

# The default worker_count of design doc 11.7.
WORKER_COUNT = 10
WORDS_PER_WORKER = 6
# A wait that never ends fails the test instead of hanging it.
WAIT_TIMEOUT_SECONDS = 10


@pytest.fixture
def database_path(tmp_path: Path) -> Path:
    # A file, because each connection to ":memory:" gets a database
    # of its own.
    path = tmp_path / "jido.db"
    with closing(open_connection(path)) as connection:
        apply_migrations(connection, MIGRATIONS_DIR)
    return path


def stored_rows(database_path: Path) -> list[AttemptRow]:
    # The columns are in the field order of AttemptRow. unknown_words
    # is NULL in slice 6a, so it needs no JSON decoding.
    with closing(open_connection(database_path)) as connection:
        rows = connection.execute(
            "SELECT word, reading, meaning, attempt_number, japanese, "
            "english, unknown_words, kept, problem, prompt_version, "
            "model, jmdict_version, created_at "
            "FROM generation_attempts ORDER BY id"
        ).fetchall()
    return [AttemptRow(*row) for row in rows]


def word_of(user_message: str) -> str:
    return user_message.removeprefix("Expression: ").split("; Meaning: ")[0]


def reply_with_the_word(user_message: str) -> str:
    # Each word gets a sentence of its own, and so its own file name.
    word = word_of(user_message)
    return reply_text(
        japanese=f"{SPAN}{word}</span>です。",
        english=f"It is {SPAN}{word}</span>.",
    )


def test_generate_and_record(tmp_path: Path, database_path: Path) -> None:
    client = FakeClient(replying(NOBORU_REPLY))
    deps = make_deps(client, SameResultSynthesizer(success()), tmp_path)
    result = generate_and_record(NOBORU, NOBORU_DATA, deps, database_path)
    # test_generate_card checks every value of this result.
    assert result == generate_card(NOBORU, NOBORU_DATA, deps)
    assert stored_rows(database_path) == [
        noboru_row(NOBORU_JAPANESE, NOBORU_ENGLISH, None)
    ]


def test_generate_and_record_stores_nothing_when_generation_raises(
    tmp_path: Path, database_path: Path
) -> None:
    client = FakeClient(raising(ValueError("unexpected")))
    deps = make_deps(client, audio_dir=tmp_path)
    with pytest.raises(ValueError, match="unexpected"):
        generate_and_record(NOBORU, NOBORU_DATA, deps, database_path)
    assert stored_rows(database_path) == []


def test_ten_workers_record_at_the_same_time(
    tmp_path: Path, database_path: Path
) -> None:
    client = FakeClient(reply_with_the_word)
    deps = make_deps(client, SameResultSynthesizer(success()), tmp_path)
    barrier = Barrier(WORKER_COUNT, timeout=WAIT_TIMEOUT_SECONDS)
    words = [f"単語{n}" for n in range(WORKER_COUNT * WORDS_PER_WORKER)]

    def record_words(worker_words: list[str]) -> None:
        barrier.wait()
        for word in worker_words:
            resolved = replace(NOBORU, user_input=word)
            card_data = replace(NOBORU_DATA, expression=word)
            generate_and_record(resolved, card_data, deps, database_path)

    shares = [words[start::WORKER_COUNT] for start in range(WORKER_COUNT)]
    with ThreadPoolExecutor(max_workers=WORKER_COUNT) as pool:
        futures = [pool.submit(record_words, share) for share in shares]
    # result() raises what a worker raised, such as "database is
    # locked".
    for future in futures:
        future.result()

    stored_words = [row.word for row in stored_rows(database_path)]
    assert len(stored_words) == len(words)
    assert set(stored_words) == set(words)


# ---------------------------------------------------------------------
# The pool
# ---------------------------------------------------------------------


def pool_deps(client: FakeClient, audio_dir: Path) -> Deps:
    return make_deps(client, SameResultSynthesizer(success()), audio_dir)


def submit_word(pool: CardPool, word: str) -> Future[CardResult]:
    return pool.submit(
        replace(NOBORU, user_input=word), replace(NOBORU_DATA, expression=word)
    )


def words_of(results: list[CardResult]) -> list[str]:
    return [result.word.word for result in results]


def wait_for(event: Event) -> None:
    assert event.wait(WAIT_TIMEOUT_SECONDS), "the event was never set"


def test_pool_results_are_in_submission_order(
    tmp_path: Path, database_path: Path
) -> None:
    second_done = Event()
    third_done = Event()

    def handler(user_message: str) -> str:
        if word_of(user_message) == "一":
            wait_for(second_done)
            wait_for(third_done)
        return reply_with_the_word(user_message)

    deps = pool_deps(FakeClient(handler), tmp_path)
    with CardPool(deps, database_path, worker_count=3) as pool:
        submit_word(pool, "一")
        second = submit_word(pool, "二")
        third = submit_word(pool, "三")
        second.add_done_callback(lambda future: second_done.set())
        third.add_done_callback(lambda future: third_done.set())
        assert words_of(pool.results()) == ["一", "二", "三"]


def test_pool_runs_at_most_worker_count_words(
    tmp_path: Path, database_path: Path
) -> None:
    lock = Lock()
    in_flight = 0
    highest = 0
    # The calls are held until every word is queued, so a worker too
    # many would have a word to start on.
    all_queued = Event()
    # Each call waits here for a second one, so two are in flight.
    pair = Barrier(2, timeout=WAIT_TIMEOUT_SECONDS)

    def handler(user_message: str) -> str:
        nonlocal in_flight, highest
        with lock:
            in_flight += 1
            highest = max(highest, in_flight)
        wait_for(all_queued)
        pair.wait()
        with lock:
            in_flight -= 1
        return reply_with_the_word(user_message)

    deps = pool_deps(FakeClient(handler), tmp_path)
    words = ["一", "二", "三", "四", "五", "六"]
    with CardPool(deps, database_path, worker_count=2) as pool:
        for word in words:
            submit_word(pool, word)
        all_queued.set()
        assert words_of(pool.results()) == words
    assert highest == 2


def test_pool_results_can_be_read_twice(
    tmp_path: Path, database_path: Path
) -> None:
    deps = pool_deps(FakeClient(reply_with_the_word), tmp_path)
    words = ["一", "二", "三"]
    with CardPool(deps, database_path, worker_count=2) as pool:
        for word in words:
            submit_word(pool, word)
        first_read = pool.results()
        assert pool.results() == first_read
    assert words_of(first_read) == words
    stored_words = [row.word for row in stored_rows(database_path)]
    assert sorted(stored_words) == sorted(words)


def test_pool_raises_the_error_of_the_first_failed_word(
    tmp_path: Path, database_path: Path
) -> None:
    fourth_done = Event()

    def handler(user_message: str) -> str:
        word = word_of(user_message)
        if word == "二":
            # Word 4 fails first in time, word 2 first in order.
            wait_for(fourth_done)
            raise ValueError("error of word 2")
        if word == "四":
            raise ValueError("error of word 4")
        return reply_with_the_word(user_message)

    deps = pool_deps(FakeClient(handler), tmp_path)
    with CardPool(deps, database_path, worker_count=2) as pool:
        first = submit_word(pool, "一")
        submit_word(pool, "二")
        third = submit_word(pool, "三")
        fourth = submit_word(pool, "四")
        fourth.add_done_callback(lambda future: fourth_done.set())
        with pytest.raises(ValueError, match="error of word 2"):
            pool.results()
    cards = [future.result(WAIT_TIMEOUT_SECONDS) for future in (first, third)]
    assert words_of(cards) == ["一", "三"]


def test_leaving_the_pool_cancels_the_words_not_started(
    tmp_path: Path, database_path: Path
) -> None:
    first_started = Event()
    last_cancelled = Event()

    def handler(user_message: str) -> str:
        first_started.set()
        # The pool cancels in queue order, so the running word is
        # released only after both waiting words were cancelled.
        wait_for(last_cancelled)
        return reply_with_the_word(user_message)

    client = FakeClient(handler)
    deps = pool_deps(client, tmp_path)
    with (
        pytest.raises(RuntimeError, match="the front end stopped"),
        CardPool(deps, database_path, worker_count=1) as pool,
    ):
        running = submit_word(pool, "一")
        waiting = [submit_word(pool, "二"), submit_word(pool, "三")]
        waiting[-1].add_done_callback(lambda future: last_cancelled.set())
        wait_for(first_started)
        raise RuntimeError("the front end stopped")
    assert [future.cancelled() for future in waiting] == [True, True]
    assert [word_of(call.user_message) for call in client.calls] == ["一"]
    # The finished card stays reachable after the pool is closed.
    assert words_of([running.result(WAIT_TIMEOUT_SECONDS)]) == ["一"]
