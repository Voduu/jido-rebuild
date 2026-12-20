r"""Save a real sentence reply and two failure replies as fixtures.

A hand-run script (design doc 14.6). It makes one real Anthropic call
with the app's own prompt for one word, then saves three files in
tests/fixtures/sentences/:

- reply_ok.json: the whole response as returned, thinking block
  included.
- reply_no_span.json: a copy in which every <span ...> and </span> is
  removed from the text, so the JSON stays valid and no span remains.
- reply_invalid_json.json: a copy in which the text is cut off after
  its first half, so the JSON is broken.

Before anything is written, the real reply must pass the structural
check with stop reason "end_turn", and the two copies must fail it
with no_span and invalid_json. Otherwise no file is written. The
three files are written one after another, so if a write fails
partway, the files can come from different replies; rerunning the
script overwrites all three. Existing fixture files are overwritten:
the script is rerun when the prompt or the model changes.

The call costs money, so the script checks the key and reads the
grammar file before it calls. The API key comes from the environment
variable ANTHROPIC_API_KEY. The grammar file is known_grammar.txt in
the data folder ($JIDO_DATA_DIR, with ./data as the development
default). The known words are a short everyday list kept here, so the
fixtures do not depend on Devonte's deck.

Usage (from the repository root, with the .venv activated):
    ANTHROPIC_API_KEY=... python scripts/save_api_replies.py
"""

import os
import re
import sys
from collections.abc import Callable, Mapping
from pathlib import Path

import anthropic
from anthropic.types import Message, TextBlock

from jido.sentences.call import generate_reply, make_client
from jido.sentences.grammar import load_known_grammar
from jido.sentences.prompt import build_system_prompt, build_user_message
from jido.sentences.reply import (
    PROBLEM_INVALID_JSON,
    PROBLEM_NO_SPAN,
    first_text,
    parse_reply,
)
from jido.settings import SettingsError, check_data_dir, resolve_data_dir

# The environment variable that holds the Anthropic API key.
API_KEY_VARIABLE = "ANTHROPIC_API_KEY"

# The request, as the app sends it (design doc 6.13 and 11.7).
MODEL = "claude-sonnet-5-5"
MAX_TOKENS = 4000

# The word and the glosses of its chosen sense, joined by "; ".
EXPRESSION = "登る"
MEANING = "to ascend; to go up; to climb"

# A short list of everyday words in place of the deck's known set.
KNOWN_WORDS = (
    "山",
    "友達",
    "一緒に",
    "毎年",
    "夏",
    "週末",
    "朝",
    "今日",
    "明日",
    "天気",
    "いい",
    "高い",
    "早い",
    "楽しい",
    "行く",
    "見る",
    "家族",
    "公園",
    "時間",
    "学校",
)

# The grammar file's name inside the data folder (design doc 6.2).
GRAMMAR_FILE_NAME = "known_grammar.txt"

# The repository root: this file is scripts/save_api_replies.py.
REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE_DIR = REPO_ROOT / "tests" / "fixtures" / "sentences"
OK_FILE_NAME = "reply_ok.json"
NO_SPAN_FILE_NAME = "reply_no_span.json"
INVALID_JSON_FILE_NAME = "reply_invalid_json.json"

# The stop reason of a reply the model finished on its own.
END_TURN = "end_turn"

# An opening span tag with any attributes, and the closing tag.
SPAN_TAG = re.compile(r"<span\b[^>]*>|</span>")

# The fixtures are indented so a changed reply reads well in a diff.
JSON_INDENT = 2

# Exit codes. 1 is left out because Python exits with 1 on an
# uncaught error, and 2 because argparse uses it for usage errors.
EXIT_SUCCESS = 0
# ANTHROPIC_API_KEY is not set.
EXIT_NO_API_KEY = 3
# The data folder or the grammar file cannot be read.
EXIT_GRAMMAR_ERROR = 4
# The reply or a derived copy does not have the expected structure.
EXIT_UNEXPECTED_REPLY = 5
# A fixture file cannot be written.
EXIT_WRITE_ERROR = 6
# The API call failed (for example a bad key, an unknown model or no
# connection after the client's retries).
EXIT_API_ERROR = 7


class SetupError(Exception):
    """An input the call needs is missing or unreadable."""


class UnexpectedReplyError(Exception):
    """A reply does not have the structure its fixture needs."""


def read_api_key(environ: Mapping[str, str] | None = None) -> str:
    """Return the API key from the environment.

    `environ` stands in for os.environ in tests; None reads the real
    environment. Raise SetupError when the variable is unset or
    empty. The key itself is never printed.
    """
    if environ is None:
        environ = os.environ
    key = environ.get(API_KEY_VARIABLE, "").strip()
    if not key:
        raise SetupError(f"{API_KEY_VARIABLE} is not set")
    return key


def grammar_path(data_dir: Path) -> Path:
    """Return the path of the grammar file in the data folder."""
    return data_dir / GRAMMAR_FILE_NAME


def read_grammar(data_dir: Path) -> list[str]:
    """Return the grammar points of the data folder's grammar file.

    Raise SetupError when the data folder does not exist or is not a
    folder, when the file is missing or unreadable, when it is not
    UTF-8, or when it holds no grammar point.
    """
    try:
        check_data_dir(data_dir)
    except SettingsError as error:
        raise SetupError(str(error)) from error
    path = grammar_path(data_dir)
    try:
        points = load_known_grammar(path)
    except UnicodeDecodeError as error:
        message = f"{path} is not UTF-8 text ({error.reason})"
        raise SetupError(message) from error
    except OSError as error:
        reason = error.strerror or str(error)
        raise SetupError(f"cannot read {path}: {reason}") from error
    if not points:
        raise SetupError(f"{path} holds no grammar point")
    return points


def build_request(grammar_points: list[str]) -> tuple[str, str]:
    """Return the system prompt and the user message for the word."""
    system_prompt = build_system_prompt(grammar_points, KNOWN_WORDS)
    user_message = build_user_message(EXPRESSION, MEANING)
    return system_prompt, user_message


def with_text_changed(
    response: Message, change: Callable[[str], str]
) -> Message:
    """Return a copy of the response with each text block changed.

    The change is applied to the text of every text block. Thinking
    blocks and every other field are kept, and the response passed
    in is left as it was.
    """
    new_content = []
    for block in response.content:
        if isinstance(block, TextBlock):
            block = block.model_copy(update={"text": change(block.text)})
        new_content.append(block)
    return response.model_copy(update={"content": new_content})


def remove_spans(text: str) -> str:
    """Return the text with every span tag removed.

    Only the tags go; the words inside a span stay.
    """
    return SPAN_TAG.sub("", text)


def first_half(text: str) -> str:
    """Return the first half of the text (rounded down).

    Half of a JSON object lacks at least its closing brace, so the
    result is never valid JSON.
    """
    return text[: len(text) // 2]


def without_spans(response: Message) -> Message:
    """Return a copy of the response with no span in its text."""
    return with_text_changed(response, remove_spans)


def cut_in_half(response: Message) -> Message:
    """Return a copy of the response with its text cut in half."""
    return with_text_changed(response, first_half)


def check_reply(
    response: Message, expected_problem: str | None, name: str
) -> None:
    """Raise UnexpectedReplyError unless the reply has the problem.

    `expected_problem` None means the reply must pass the structural
    check. `name` is the fixture file name, used in the message.
    """
    problem = parse_reply(first_text(response)).problem
    if problem != expected_problem:
        message = f"{name}: expected problem {expected_problem}, got {problem}"
        raise UnexpectedReplyError(message)


def check_replies(
    response: Message, no_span: Message, invalid_json: Message
) -> None:
    """Check the real reply and both copies before anything is saved.

    Raise UnexpectedReplyError when the real reply did not end on its
    own or fails the structural check, or when a copy does not fail
    it with the problem its file name names.
    """
    if response.stop_reason != END_TURN:
        message = (
            f"{OK_FILE_NAME}: stop reason {response.stop_reason}, "
            f"expected {END_TURN}"
        )
        raise UnexpectedReplyError(message)
    check_reply(response, None, OK_FILE_NAME)
    check_reply(no_span, PROBLEM_NO_SPAN, NO_SPAN_FILE_NAME)
    check_reply(invalid_json, PROBLEM_INVALID_JSON, INVALID_JSON_FILE_NAME)


def fixture_files(response: Message) -> dict[str, Message]:
    """Return the three fixture replies by file name."""
    return {
        OK_FILE_NAME: response,
        NO_SPAN_FILE_NAME: without_spans(response),
        INVALID_JSON_FILE_NAME: cut_in_half(response),
    }


def save_fixtures(replies: Mapping[str, Message], folder: Path) -> None:
    """Write each reply as JSON to its file in the folder.

    The folder is created when missing, and existing files are
    overwritten. Raise OSError when a file cannot be written.
    """
    folder.mkdir(parents=True, exist_ok=True)
    for file_name, reply in replies.items():
        text = reply.model_dump_json(indent=JSON_INDENT)
        path = folder / file_name
        path.write_text(f"{text}\n", encoding="utf-8")


def main() -> int:
    """Make the call, check the replies, save them; return exit code.

    The key and the grammar file are checked before the call, so a
    setup mistake costs nothing.
    """
    try:
        api_key = read_api_key()
    except SetupError as error:
        print(error, file=sys.stderr)
        return EXIT_NO_API_KEY

    try:
        grammar_points = read_grammar(resolve_data_dir())
    except SetupError as error:
        print(error, file=sys.stderr)
        return EXIT_GRAMMAR_ERROR

    system_prompt, user_message = build_request(grammar_points)
    try:
        response = generate_reply(
            make_client(api_key),
            system_prompt,
            user_message,
            MODEL,
            MAX_TOKENS,
        )
    except anthropic.APIError as error:
        # Only the class name and the message: the key is never shown.
        name = type(error).__name__
        print(f"the API call failed: {name}: {error}", file=sys.stderr)
        return EXIT_API_ERROR
    replies = fixture_files(response)
    try:
        check_replies(
            replies[OK_FILE_NAME],
            replies[NO_SPAN_FILE_NAME],
            replies[INVALID_JSON_FILE_NAME],
        )
    except UnexpectedReplyError as error:
        print(f"{error}; no file written", file=sys.stderr)
        print(first_text(response), file=sys.stderr)
        return EXIT_UNEXPECTED_REPLY

    try:
        save_fixtures(replies, FIXTURE_DIR)
    except OSError as error:
        reason = error.strerror or str(error)
        print(f"cannot write the fixtures: {reason}", file=sys.stderr)
        return EXIT_WRITE_ERROR

    print(first_text(response))
    for file_name in replies:
        print(f"Wrote {FIXTURE_DIR / file_name}")
    return EXIT_SUCCESS


if __name__ == "__main__":
    sys.exit(main())
