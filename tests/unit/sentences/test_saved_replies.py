"""Tests that replay the saved Sonnet replies (design doc 14.6).

The fixtures in tests/fixtures/sentences/ are real replies from
claude-sonnet-5-5, saved by scripts/save_api_replies.py: a thinking
block, then the text block, as the real API returns them. The other
sentence tests use hand-written replies; these run the real shape
through the code. reply_no_span.json and reply_invalid_json.json are
copies of reply_ok.json with the spans removed and the text cut in
half. The fixtures are read only, never changed; a variant a test
needs is made in memory from reply_ok.json.
"""

import json
import re
from pathlib import Path

import pytest
from anthropic.types import Message, TextBlock

from jido.sentences.call import generate_reply
from jido.sentences.color import PITCH_COLORS, TYPE_0_COLOR, recolor
from jido.sentences.reply import (
    PROBLEM_INVALID_JSON,
    PROBLEM_MISSING_FIELD,
    PROBLEM_NO_SPAN,
    first_text,
    parse_reply,
)

# This file is tests/unit/sentences/, three folders below the root.
PROJECT_ROOT = Path(__file__).resolve().parents[3]
FIXTURE_DIR = PROJECT_ROOT / "tests" / "fixtures" / "sentences"
OK_FILE = "reply_ok.json"
NO_SPAN_FILE = "reply_no_span.json"
INVALID_JSON_FILE = "reply_invalid_json.json"
ALL_FILES = (OK_FILE, NO_SPAN_FILE, INVALID_JSON_FILE)

# The sentences of reply_ok.json, as the model wrote them.
SAVED_STYLE = '<span style="color: rgb(177, 156, 217);">'
OK_JAPANESE = (
    f"天気がいいから、明日、友達と山に{SAVED_STYLE}<b>登ります</b></span>。"
)
OK_ENGLISH = (
    f"Since the weather is nice, I'm going to {SAVED_STYLE}<b>climb</b>"
    "</span> the mountain with my friend tomorrow."
)

# The same sentences with the span tags removed (reply_no_span.json).
PLAIN_JAPANESE = "天気がいいから、明日、友達と山に<b>登ります</b>。"
PLAIN_ENGLISH = (
    "Since the weather is nice, I'm going to <b>climb</b> the mountain "
    "with my friend tomorrow."
)

# The model's type-0 rgb value written without spaces.
TIGHT_TYPE_0_COLOR = "rgb(177,156,217)"

# The color declaration inside an opening span tag.
SPAN_COLOR = re.compile(r"<span\b[^>]*?color:\s*(rgb\([^)]*\))[^>]*>")

PITCH_TYPES = sorted(PITCH_COLORS)

# The request the chain test sends.
SYSTEM_PROMPT = "System prompt v4\nGrammar list (closed):\n～たい"
USER_MESSAGE = "Expression: 登る; Meaning: to ascend; to go up; to climb"
MODEL = "claude-sonnet-5-5"
MAX_TOKENS = 4000


def load_reply(file_name: str) -> Message:
    path = FIXTURE_DIR / file_name
    return Message.model_validate_json(path.read_text(encoding="utf-8"))


def with_text(message: Message, text: str) -> Message:
    # A copy whose text block holds the given text; the thinking
    # block and every other field stay.
    content = [
        block.model_copy(update={"text": text})
        if isinstance(block, TextBlock)
        else block
        for block in message.content
    ]
    return message.model_copy(update={"content": content})


def span_colors(sentence: str) -> list[str]:
    return SPAN_COLOR.findall(sentence)


def block_types(message: Message) -> list[str]:
    return [block.type for block in message.content]


class FakeMessages:
    """Returns the saved reply from each create call."""

    def __init__(self, response: Message) -> None:
        self.response = response

    def create(self, **kwargs: object) -> Message:
        return self.response


class FakeClient:
    """Stands in for anthropic.Anthropic: only `messages` is used."""

    def __init__(self, messages: FakeMessages) -> None:
        self.messages = messages


# ---------------------------------------------------------------------
# Fixture integrity
# ---------------------------------------------------------------------


def test_ok_reply_has_thinking_then_text() -> None:
    assert block_types(load_reply(OK_FILE)) == ["thinking", "text"]


def test_ok_reply_ended_on_its_own() -> None:
    assert load_reply(OK_FILE).stop_reason == "end_turn"


def test_ok_reply_comes_from_sonnet_5_5() -> None:
    assert load_reply(OK_FILE).model == "claude-sonnet-5-5"


@pytest.mark.parametrize("file_name", [NO_SPAN_FILE, INVALID_JSON_FILE])
def test_failure_replies_keep_the_block_order(file_name: str) -> None:
    assert block_types(load_reply(file_name)) == ["thinking", "text"]


@pytest.mark.parametrize("file_name", [NO_SPAN_FILE, INVALID_JSON_FILE])
def test_failure_replies_are_copies_of_the_ok_reply(file_name: str) -> None:
    # Same message apart from the text block.
    ok = load_reply(OK_FILE)
    copy = load_reply(file_name)
    assert copy.id == ok.id
    assert copy.content[0] == ok.content[0]
    assert copy.usage == ok.usage


def test_invalid_json_text_is_the_first_half_of_the_ok_text() -> None:
    ok_text = first_text(load_reply(OK_FILE))
    cut_text = first_text(load_reply(INVALID_JSON_FILE))
    assert cut_text == ok_text[: len(ok_text) // 2]


def test_thinking_block_has_no_text() -> None:
    # The default display is "omitted": empty thinking, a signature.
    thinking = load_reply(OK_FILE).content[0]
    assert thinking.thinking == ""
    assert thinking.signature


# ---------------------------------------------------------------------
# reply_ok.json through the reply reader
# ---------------------------------------------------------------------


def test_first_text_skips_the_real_thinking_block() -> None:
    message = load_reply(OK_FILE)
    assert first_text(message) == message.content[1].text


def test_ok_reply_passes_with_both_sentences() -> None:
    parsed = parse_reply(first_text(load_reply(OK_FILE)))
    assert parsed.problem is None
    assert parsed.japanese == OK_JAPANESE
    assert parsed.english == OK_ENGLISH


def test_ok_reply_sentences_hold_a_span() -> None:
    parsed = parse_reply(first_text(load_reply(OK_FILE)))
    assert "<span" in parsed.japanese
    assert "<span" in parsed.english


def test_ok_reply_spans_use_the_type_0_color() -> None:
    # Prompt v4 asks the model for the type-0 color (design doc 6.9).
    parsed = parse_reply(first_text(load_reply(OK_FILE)))
    assert span_colors(parsed.japanese) == [TYPE_0_COLOR]
    assert span_colors(parsed.english) == [TYPE_0_COLOR]


# ---------------------------------------------------------------------
# Pitch color on the real sentences
# ---------------------------------------------------------------------


@pytest.mark.parametrize("pitch_type", PITCH_TYPES)
def test_every_span_gets_the_type_color(pitch_type: int) -> None:
    parsed = parse_reply(first_text(load_reply(OK_FILE)))
    color = PITCH_COLORS[pitch_type]
    for sentence in (parsed.japanese, parsed.english):
        colors = span_colors(recolor(sentence, pitch_type))
        assert colors
        assert colors == [color] * len(colors)


@pytest.mark.parametrize("pitch_type", PITCH_TYPES)
def test_only_the_color_value_changes(pitch_type: int) -> None:
    # The semicolon after the value, the <b> tags and the text around
    # the span come back exactly as the model wrote them.
    parsed = parse_reply(first_text(load_reply(OK_FILE)))
    color = PITCH_COLORS[pitch_type]
    assert recolor(parsed.japanese, pitch_type) == OK_JAPANESE.replace(
        TYPE_0_COLOR, color
    )
    assert recolor(parsed.english, pitch_type) == OK_ENGLISH.replace(
        TYPE_0_COLOR, color
    )


@pytest.mark.parametrize("pitch_type", PITCH_TYPES)
def test_rgb_without_spaces_gets_the_type_color(pitch_type: int) -> None:
    ok = load_reply(OK_FILE)
    tight_text = first_text(ok).replace(TYPE_0_COLOR, TIGHT_TYPE_0_COLOR)
    assert TYPE_0_COLOR not in tight_text
    parsed = parse_reply(first_text(with_text(ok, tight_text)))
    assert parsed.problem is None
    color = PITCH_COLORS[pitch_type]
    assert recolor(parsed.japanese, pitch_type) == OK_JAPANESE.replace(
        TYPE_0_COLOR, color
    )
    assert recolor(parsed.english, pitch_type) == OK_ENGLISH.replace(
        TYPE_0_COLOR, color
    )


# ---------------------------------------------------------------------
# The failure replies
# ---------------------------------------------------------------------


def test_no_span_reply_gives_no_span() -> None:
    parsed = parse_reply(first_text(load_reply(NO_SPAN_FILE)))
    assert parsed.problem == PROBLEM_NO_SPAN


def test_no_span_reply_keeps_both_sentences() -> None:
    # The keep order of 6.6 item 6 can still use them.
    parsed = parse_reply(first_text(load_reply(NO_SPAN_FILE)))
    assert parsed.japanese == PLAIN_JAPANESE
    assert parsed.english == PLAIN_ENGLISH


def test_recolor_leaves_the_no_span_sentences_unchanged() -> None:
    parsed = parse_reply(first_text(load_reply(NO_SPAN_FILE)))
    assert recolor(parsed.japanese, 2) == PLAIN_JAPANESE
    assert recolor(parsed.english, 2) == PLAIN_ENGLISH


def test_invalid_json_reply_gives_invalid_json() -> None:
    parsed = parse_reply(first_text(load_reply(INVALID_JSON_FILE)))
    assert parsed.problem == PROBLEM_INVALID_JSON
    assert parsed.japanese == ""
    assert parsed.english == ""


def test_reply_without_english_gives_missing_field() -> None:
    ok = load_reply(OK_FILE)
    data = json.loads(first_text(ok))
    del data["english"]
    message = with_text(ok, json.dumps(data, ensure_ascii=False))
    parsed = parse_reply(first_text(message))
    assert parsed.problem == PROBLEM_MISSING_FIELD
    assert parsed.japanese == ""
    assert parsed.english == ""


@pytest.mark.parametrize("file_name", ALL_FILES)
def test_fixture_files_are_not_changed_by_reading(file_name: str) -> None:
    path = FIXTURE_DIR / file_name
    before = path.read_bytes()
    parse_reply(first_text(load_reply(file_name)))
    assert path.read_bytes() == before


# ---------------------------------------------------------------------
# The whole chain with a fake client
# ---------------------------------------------------------------------


def test_chain_from_call_to_colored_sentences() -> None:
    messages = FakeMessages(load_reply(OK_FILE))
    response = generate_reply(
        FakeClient(messages), SYSTEM_PROMPT, USER_MESSAGE, MODEL, MAX_TOKENS
    )
    parsed = parse_reply(first_text(response))
    assert parsed.problem is None

    # Pitch type 3, nakadaka.
    japanese = recolor(parsed.japanese, 3)
    english = recolor(parsed.english, 3)
    assert japanese == (
        "天気がいいから、明日、友達と山に"
        '<span style="color: rgb(111, 168, 220);"><b>登ります</b></span>。'
    )
    assert english == (
        "Since the weather is nice, I'm going to "
        '<span style="color: rgb(111, 168, 220);"><b>climb</b></span>'
        " the mountain with my friend tomorrow."
    )
