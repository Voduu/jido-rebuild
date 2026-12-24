"""Tests for the steps of the pipeline (design doc 14.3).

The Anthropic client and the speech synthesizer are fakes; nothing
here reaches the network.
"""

import json
from pathlib import Path

import anthropic
import httpx2
import pytest
from support.fake_anthropic import FakeClient, Handler, RecordedCall
from support.fake_speech import (
    CLIP,
    RATE_LIMIT_TEXT,
    TIMEOUT_TEXT,
    FakeSynthesizer,
    rate_limited,
    success,
    timed_out,
)

from jido.audio.names import (
    clean_sentence,
    expression_audio_name,
    sentence_audio_name,
)
from jido.db.generation_attempts import AttemptRow
from jido.pipeline import (
    AudioResult,
    Deps,
    SentenceResult,
    expression_audio,
    generate_sentence,
    sentence_audio,
)
from jido.resolution.decisions import Resolved
from jido.runlog.records import StepRecord, SummaryGroup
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
    synthesizer: FakeSynthesizer | None = None,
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
