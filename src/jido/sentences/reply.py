"""Reading the model's reply and its structural check (6.6, 6.9).

The model answers with a JSON object that holds a Japanese and an
English sentence, each with the target wrapped in a colored span. This
module takes the text out of the API response and checks the reply's
structure. A failed check is reported as a short problem code, the
same code the `problem` column of the attempts table stores (design
doc 11.2), and the retry loop names the problem in its next
instruction (6.6 item 5).

There are three codes: `invalid_json`, `missing_field` and `no_span`.
A sentence that is absent, not a string, or empty (whitespace only
included) counts as a missing field. A sentence that cannot be encoded
as UTF-8 (it holds a lone surrogate) counts as invalid JSON.
The functions are pure: they read no file and never call the network.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

# The structural problem codes (design doc 11.2, the problem column).
PROBLEM_INVALID_JSON = "invalid_json"
PROBLEM_MISSING_FIELD = "missing_field"
PROBLEM_NO_SPAN = "no_span"

# The keys of the reply object, as prompt v5 asks for them.
JAPANESE_KEY = "japanese"
ENGLISH_KEY = "english"

# The type of the content block that holds the reply text. Sonnet
# sends a thinking block before it (design doc 6.13).
TEXT_BLOCK_TYPE = "text"

# Code fence markers the prompt forbids but the model sometimes
# writes. The longer marker is removed first, so that "```json"
# leaves no stray "json" behind.
FENCE_MARKERS = ("```json", "```")

# The text that opens a highlight. The reference checks only that a
# span exists in each sentence (6.9); the color is set later.
SPAN_OPENING = "<span"


class ContentBlock(Protocol):
    """One block of a message response; text blocks also have text."""

    type: str


class MessageResponse(Protocol):
    """The part of an Anthropic message response this module reads."""

    content: Sequence[ContentBlock]


@dataclass(frozen=True)
class ParsedReply:
    """The two sentences of a reply and its structural problem.

    Both sentences are empty when the reply held no usable sentence
    pair (`invalid_json`, `missing_field`). With `no_span` they are
    kept, because the keep order of 6.6 item 6 can still use them.
    `problem` is None when the structure passed.
    """

    japanese: str
    english: str
    problem: str | None


def first_text(response: MessageResponse) -> str:
    """Return the text of the response's first text block.

    Thinking blocks and blocks of any other type are skipped (design
    doc 6.13). Return an empty string when no block is a text block.
    """
    for block in response.content:
        if block.type == TEXT_BLOCK_TYPE:
            # Only text blocks carry a text attribute.
            return block.text
    return ""


def parse_reply(text: str) -> ParsedReply:
    """Parse the reply text and run the structural check.

    The checks run in order: fence markers are removed and the text
    trimmed; text that is not a JSON object is `invalid_json`; an
    object whose `japanese` or `english` is absent, not a string, or
    empty (whitespace only included) is `missing_field`; a pair where
    either sentence cannot be encoded as UTF-8 is `invalid_json` too;
    a pair where either sentence lacks a span is `no_span`. Extra
    keys are ignored, and the sentences are returned exactly as the
    JSON holds them.
    """
    data = load_json_object(remove_fences(text))
    if data is None:
        return empty_reply(PROBLEM_INVALID_JSON)

    japanese = data.get(JAPANESE_KEY)
    english = data.get(ENGLISH_KEY)
    if not isinstance(japanese, str) or not isinstance(english, str):
        return empty_reply(PROBLEM_MISSING_FIELD)
    # An empty sentence is no sentence, and a card needs both.
    if not japanese.strip() or not english.strip():
        return empty_reply(PROBLEM_MISSING_FIELD)
    # The JSON escape of a lone surrogate parses, but the string it
    # gives cannot be hashed for a file name or stored in SQLite.
    if not is_encodable(japanese) or not is_encodable(english):
        return empty_reply(PROBLEM_INVALID_JSON)

    if SPAN_OPENING not in japanese or SPAN_OPENING not in english:
        return ParsedReply(japanese, english, PROBLEM_NO_SPAN)
    return ParsedReply(japanese, english, None)


def remove_fences(text: str) -> str:
    """Return the text without code fence markers, trimmed.

    The markers are removed wherever they appear, as the reference
    and the test round did.
    """
    for marker in FENCE_MARKERS:
        text = text.replace(marker, "")
    return text.strip()


def load_json_object(text: str) -> dict[str, object] | None:
    """Return the JSON object in the text, or None.

    None means the text is not valid JSON, or is valid JSON whose top
    level is not an object (an array, a string, a number).
    """
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    return data


def is_encodable(text: str) -> bool:
    """Return whether the text can be encoded as UTF-8."""
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def empty_reply(problem: str) -> ParsedReply:
    """Return a reply with empty sentences and the given problem."""
    return ParsedReply("", "", problem)
