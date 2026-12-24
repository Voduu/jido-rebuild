"""Tests for the sentence step of the pipeline (design doc 14.3).

The Anthropic client is a fake; nothing here reaches the network.
"""

import json

import anthropic
import httpx2
import pytest
from support.fake_anthropic import FakeClient, Handler, RecordedCall

from jido.db.generation_attempts import AttemptRow
from jido.pipeline import Deps, SentenceResult, generate_sentence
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

MESSAGES_URL = "https://api.anthropic.com/v1/messages"


def reply_text(**fields: str) -> str:
    return json.dumps(fields, ensure_ascii=False)


def replying(text: str) -> Handler:
    return lambda user_message: text


def raising(error: Exception) -> Handler:
    def handler(user_message: str) -> str:
        raise error

    return handler


def make_deps(client: FakeClient) -> Deps:
    return Deps(
        client=client,
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system_prompt=SYSTEM_PROMPT,
        prompt_version=PROMPT_VERSION,
        jmdict_version=JMDICT_VERSION,
        clock=lambda: NOW,
    )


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
