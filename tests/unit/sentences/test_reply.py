"""Tests for reading the model's reply and the structural check.

The responses are small fakes built with SimpleNamespace, shaped like
an Anthropic message response: a `content` list of blocks with a
`type`, and `text` on text blocks. The sentences are made up in the
format prompt v5 asks for.
"""

import dataclasses
import json
from types import SimpleNamespace

import pytest

from jido.sentences.reply import (
    PROBLEM_INVALID_JSON,
    PROBLEM_MISSING_FIELD,
    PROBLEM_NO_SPAN,
    ParsedReply,
    first_text,
    parse_reply,
)

SPAN = '<span style="color: rgb(177, 156, 217)">'

JAPANESE = f"毎朝{SPAN}目覚まし</span>が鳴ります。"
ENGLISH = f"The {SPAN}alarm clock</span> rings every morning."

VALID_REPLY = json.dumps(
    {"japanese": JAPANESE, "english": ENGLISH}, ensure_ascii=False
)


def reply_text(**fields: object) -> str:
    return json.dumps(fields, ensure_ascii=False)


def text_block(text: str) -> SimpleNamespace:
    return SimpleNamespace(type="text", text=text)


def thinking_block() -> SimpleNamespace:
    return SimpleNamespace(
        type="thinking", thinking="The target is a noun.", signature="x"
    )


def tool_block() -> SimpleNamespace:
    return SimpleNamespace(
        type="tool_use", id="toolu_1", name="lookup", input={}
    )


def response(*blocks: SimpleNamespace) -> SimpleNamespace:
    return SimpleNamespace(content=list(blocks))


# --- first_text -------------------------------------------------------


def test_first_text_returns_the_only_text_block() -> None:
    assert first_text(response(text_block(VALID_REPLY))) == VALID_REPLY


def test_first_text_skips_a_thinking_block_before_the_text() -> None:
    reply = response(thinking_block(), text_block(VALID_REPLY))
    assert first_text(reply) == VALID_REPLY


def test_first_text_takes_the_first_of_two_text_blocks() -> None:
    reply = response(text_block("first"), text_block("second"))
    assert first_text(reply) == "first"


def test_first_text_takes_the_first_text_block_after_thinking() -> None:
    reply = response(
        thinking_block(), text_block("first"), text_block("second")
    )
    assert first_text(reply) == "first"


def test_first_text_is_empty_without_a_text_block() -> None:
    assert first_text(response(thinking_block())) == ""


def test_first_text_is_empty_for_an_empty_content_list() -> None:
    assert first_text(response()) == ""


def test_first_text_skips_a_tool_block() -> None:
    reply = response(tool_block(), text_block(VALID_REPLY))
    assert first_text(reply) == VALID_REPLY


def test_first_text_is_empty_with_only_a_tool_block() -> None:
    assert first_text(response(tool_block())) == ""


def test_first_text_returns_an_empty_first_text_block_as_is() -> None:
    # The first text block wins even when its text is empty; the
    # parser then reports invalid_json for it.
    reply = response(text_block(""), text_block(VALID_REPLY))
    assert first_text(reply) == ""


def test_first_text_keeps_the_text_unchanged() -> None:
    text = "  \n" + VALID_REPLY + "\n  "
    assert first_text(response(text_block(text))) == text


# --- parse_reply: valid replies --------------------------------------


def test_valid_reply_passes() -> None:
    assert parse_reply(VALID_REPLY) == ParsedReply(JAPANESE, ENGLISH, None)


def test_valid_reply_with_escaped_japanese_passes() -> None:
    # json.dumps with ensure_ascii writes \u escapes; the sentence
    # comes back as the same Japanese text.
    text = json.dumps({"japanese": JAPANESE, "english": ENGLISH})
    assert "\\u" in text
    assert parse_reply(text) == ParsedReply(JAPANESE, ENGLISH, None)


def test_japanese_text_comes_through_unchanged() -> None:
    # Inner and outer spaces, a full-width space, punctuation and the
    # span markup inside the value are not touched.
    japanese = f"　「{SPAN}ごみ箱</span>」は、どこ？ "
    english = f" Where is the {SPAN}trash can</span>? "
    result = parse_reply(reply_text(japanese=japanese, english=english))
    assert result.japanese == japanese
    assert result.english == english
    assert result.problem is None


def test_reply_with_json_fence_passes() -> None:
    text = "```json\n" + VALID_REPLY + "\n```"
    assert parse_reply(text) == ParsedReply(JAPANESE, ENGLISH, None)


def test_reply_with_plain_fence_passes() -> None:
    text = "```\n" + VALID_REPLY + "\n```"
    assert parse_reply(text) == ParsedReply(JAPANESE, ENGLISH, None)


def test_reply_with_fence_on_the_same_line_passes() -> None:
    text = "```json" + VALID_REPLY + "```"
    assert parse_reply(text) == ParsedReply(JAPANESE, ENGLISH, None)


def test_reply_with_only_an_opening_fence_passes() -> None:
    text = "```json\n" + VALID_REPLY
    assert parse_reply(text) == ParsedReply(JAPANESE, ENGLISH, None)


def test_reply_with_surrounding_whitespace_passes() -> None:
    text = "\n\n  \t" + VALID_REPLY + "  \n"
    assert parse_reply(text) == ParsedReply(JAPANESE, ENGLISH, None)


def test_fenced_reply_with_surrounding_whitespace_passes() -> None:
    text = "  \n```json\n" + VALID_REPLY + "\n```\n  "
    assert parse_reply(text) == ParsedReply(JAPANESE, ENGLISH, None)


def test_extra_keys_are_ignored() -> None:
    text = reply_text(
        japanese=JAPANESE, english=ENGLISH, reading="めざまし", note=3
    )
    assert parse_reply(text) == ParsedReply(JAPANESE, ENGLISH, None)


def test_key_order_does_not_matter() -> None:
    text = reply_text(english=ENGLISH, japanese=JAPANESE)
    assert parse_reply(text) == ParsedReply(JAPANESE, ENGLISH, None)


# --- parse_reply: invalid_json ---------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("", id="empty"),
        pytest.param("   \n\t ", id="whitespace only"),
        pytest.param("```json\n```", id="fence only"),
        pytest.param("not json at all", id="prose"),
        pytest.param(VALID_REPLY[:-10], id="truncated"),
        pytest.param(VALID_REPLY[:1], id="opening brace only"),
        pytest.param(
            "Here is the sentence: " + VALID_REPLY, id="prose before"
        ),
        pytest.param(VALID_REPLY + " I hope this helps.", id="prose after"),
        pytest.param(VALID_REPLY + VALID_REPLY, id="two objects"),
        pytest.param("{'japanese': 'a', 'english': 'b'}", id="single quotes"),
    ],
)
def test_text_that_is_not_json_is_invalid(text: str) -> None:
    assert parse_reply(text) == ParsedReply("", "", PROBLEM_INVALID_JSON)


@pytest.mark.parametrize(
    "text",
    [
        pytest.param(json.dumps([JAPANESE, ENGLISH]), id="array"),
        pytest.param(
            json.dumps([{"japanese": JAPANESE, "english": ENGLISH}]),
            id="array holding the object",
        ),
        pytest.param(json.dumps(JAPANESE), id="string"),
        pytest.param("42", id="number"),
        pytest.param("true", id="boolean"),
        pytest.param("null", id="null"),
    ],
)
def test_json_that_is_not_an_object_is_invalid(text: str) -> None:
    assert parse_reply(text) == ParsedReply("", "", PROBLEM_INVALID_JSON)


@pytest.mark.parametrize(
    "text",
    [
        pytest.param(
            r'{"japanese": "毎朝\ud83d登ります", "english": "I climb."}',
            id="japanese",
        ),
        # Both sentences have a span, so only the encoding is wrong.
        pytest.param(
            r'{"japanese": "毎朝<span style=\"color: rgb(177, 156, 217)\">'
            r'目覚まし</span>が鳴ります。", '
            r'"english": "The <span style=\"color: rgb(177, 156, 217)\">'
            r'alarm clock</span> \ud83d rings every morning."}',
            id="english",
        ),
    ],
)
def test_sentence_with_a_lone_surrogate_is_invalid_json(text: str) -> None:
    # The JSON escape is valid, but the string it gives cannot be
    # encoded as UTF-8.
    assert parse_reply(text) == ParsedReply("", "", PROBLEM_INVALID_JSON)


# --- parse_reply: missing_field --------------------------------------


def test_missing_japanese_is_a_missing_field() -> None:
    text = reply_text(english=ENGLISH)
    assert parse_reply(text) == ParsedReply("", "", PROBLEM_MISSING_FIELD)


def test_missing_english_is_a_missing_field() -> None:
    text = reply_text(japanese=JAPANESE)
    assert parse_reply(text) == ParsedReply("", "", PROBLEM_MISSING_FIELD)


def test_empty_object_is_a_missing_field() -> None:
    assert parse_reply("{}") == ParsedReply("", "", PROBLEM_MISSING_FIELD)


def test_misspelled_key_is_a_missing_field() -> None:
    text = reply_text(Japanese=JAPANESE, english=ENGLISH)
    assert parse_reply(text) == ParsedReply("", "", PROBLEM_MISSING_FIELD)


@pytest.mark.parametrize(
    "value",
    [
        pytest.param(None, id="null"),
        pytest.param(7, id="number"),
        pytest.param(True, id="boolean"),
        pytest.param([JAPANESE], id="list"),
        pytest.param({"text": JAPANESE}, id="object"),
    ],
)
def test_non_string_japanese_is_a_missing_field(value: object) -> None:
    text = reply_text(japanese=value, english=ENGLISH)
    assert parse_reply(text) == ParsedReply("", "", PROBLEM_MISSING_FIELD)


@pytest.mark.parametrize(
    "value",
    [
        pytest.param(None, id="null"),
        pytest.param(7, id="number"),
        pytest.param([ENGLISH], id="list"),
    ],
)
def test_non_string_english_is_a_missing_field(value: object) -> None:
    text = reply_text(japanese=JAPANESE, english=value)
    assert parse_reply(text) == ParsedReply("", "", PROBLEM_MISSING_FIELD)


def test_fenced_reply_with_missing_field_is_a_missing_field() -> None:
    text = "```json\n" + reply_text(japanese=JAPANESE) + "\n```"
    assert parse_reply(text) == ParsedReply("", "", PROBLEM_MISSING_FIELD)


def test_empty_sentences_are_a_missing_field() -> None:
    result = parse_reply(reply_text(japanese="", english=""))
    assert result == ParsedReply("", "", PROBLEM_MISSING_FIELD)


def test_empty_japanese_is_a_missing_field() -> None:
    # The English sentence is dropped too: a card needs both.
    result = parse_reply(reply_text(japanese="", english=ENGLISH))
    assert result == ParsedReply("", "", PROBLEM_MISSING_FIELD)


def test_empty_english_is_a_missing_field() -> None:
    result = parse_reply(reply_text(japanese=JAPANESE, english=""))
    assert result == ParsedReply("", "", PROBLEM_MISSING_FIELD)


def test_whitespace_only_japanese_is_a_missing_field() -> None:
    result = parse_reply(reply_text(japanese="  ", english=ENGLISH))
    assert result == ParsedReply("", "", PROBLEM_MISSING_FIELD)


# --- parse_reply: no_span --------------------------------------------


def test_span_missing_from_japanese_only_is_no_span() -> None:
    japanese = "毎朝目覚ましが鳴ります。"
    result = parse_reply(reply_text(japanese=japanese, english=ENGLISH))
    assert result == ParsedReply(japanese, ENGLISH, PROBLEM_NO_SPAN)


def test_span_missing_from_english_only_is_no_span() -> None:
    english = "The alarm clock rings every morning."
    result = parse_reply(reply_text(japanese=JAPANESE, english=english))
    assert result == ParsedReply(JAPANESE, english, PROBLEM_NO_SPAN)


def test_span_missing_from_both_is_no_span() -> None:
    japanese = "毎朝目覚ましが鳴ります。"
    english = "The alarm clock rings every morning."
    result = parse_reply(reply_text(japanese=japanese, english=english))
    assert result == ParsedReply(japanese, english, PROBLEM_NO_SPAN)


def test_closing_tag_alone_is_no_span() -> None:
    japanese = "毎朝目覚まし</span>が鳴ります。"
    result = parse_reply(reply_text(japanese=japanese, english=ENGLISH))
    assert result.problem == PROBLEM_NO_SPAN


def test_span_without_color_passes_the_structural_check() -> None:
    # Only the presence of a span is checked here; the color is set
    # by the code after generation (6.9).
    japanese = "毎朝<span>目覚まし</span>が鳴ります。"
    english = "The <span>alarm clock</span> rings every morning."
    result = parse_reply(reply_text(japanese=japanese, english=english))
    assert result == ParsedReply(japanese, english, None)


def test_fenced_reply_without_span_keeps_both_sentences() -> None:
    japanese = "毎朝目覚ましが鳴ります。"
    text = "```\n" + reply_text(japanese=japanese, english=ENGLISH) + "```"
    assert parse_reply(text) == ParsedReply(japanese, ENGLISH, PROBLEM_NO_SPAN)


# --- the problem codes and the result type ---------------------------


def test_problem_codes_match_the_problem_column() -> None:
    # The codes are stored in the attempts table (design doc 11.2).
    assert PROBLEM_INVALID_JSON == "invalid_json"
    assert PROBLEM_MISSING_FIELD == "missing_field"
    assert PROBLEM_NO_SPAN == "no_span"


def test_parsed_reply_is_frozen() -> None:
    result = parse_reply(VALID_REPLY)
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.problem = PROBLEM_NO_SPAN


def test_parse_reply_reads_the_text_from_first_text() -> None:
    reply = response(thinking_block(), text_block(VALID_REPLY))
    assert parse_reply(first_text(reply)) == ParsedReply(
        JAPANESE, ENGLISH, None
    )


def test_parse_reply_of_a_response_without_text_is_invalid_json() -> None:
    reply = response(thinking_block())
    assert parse_reply(first_text(reply)) == ParsedReply(
        "", "", PROBLEM_INVALID_JSON
    )
