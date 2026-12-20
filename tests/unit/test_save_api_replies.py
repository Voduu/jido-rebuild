"""Tests for the script that saves real API replies (design doc 14.6).

No test calls the API. The responses are hand-written Message objects
shaped like a Sonnet reply (a thinking block, then the text block),
and main() runs with the client factory and the call replaced, so the
whole path is tested without a key or a network.
"""

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import anthropic
import httpx2
import pytest
from anthropic.types import Message, TextBlock, ThinkingBlock, Usage

from jido.sentences.prompt import load_system_prompt
from jido.sentences.reply import (
    PROBLEM_INVALID_JSON,
    PROBLEM_MISSING_FIELD,
    PROBLEM_NO_SPAN,
    first_text,
    parse_reply,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "save_api_replies.py"


def load_script() -> ModuleType:
    # scripts/ is not a package, so the script is loaded from its path.
    spec = importlib.util.spec_from_file_location(
        "save_api_replies", SCRIPT_PATH
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SAVE = load_script()

SPAN = '<span style="color: rgb(177, 156, 217)">'
JAPANESE = f"毎年夏に友達と山に{SPAN}登ります</span>。"
ENGLISH = f"Every summer I {SPAN}climb</span> a mountain with friends."
REPLY_TEXT = json.dumps(
    {"japanese": JAPANESE, "english": ENGLISH}, ensure_ascii=False
)


def make_message(
    text: str = REPLY_TEXT, stop_reason: str = "end_turn"
) -> Message:
    return Message(
        id="msg_test",
        type="message",
        role="assistant",
        model="claude-sonnet-5-5",
        content=[
            ThinkingBlock(type="thinking", thinking="", signature="sig"),
            TextBlock(type="text", text=text),
        ],
        stop_reason=stop_reason,
        stop_sequence=None,
        usage=Usage(input_tokens=10, output_tokens=20),
    )


def text_of(message: Message) -> str:
    return first_text(message)


# ---------------------------------------------------------------------
# remove_spans and without_spans
# ---------------------------------------------------------------------


def test_remove_spans_keeps_the_words_inside() -> None:
    assert SAVE.remove_spans(JAPANESE) == "毎年夏に友達と山に登ります。"


def test_remove_spans_removes_several_spans() -> None:
    text = f"{SPAN}a</span> and {SPAN}b</span>"
    assert SAVE.remove_spans(text) == "a and b"


def test_remove_spans_handles_any_attributes() -> None:
    text = "<span>a</span><span class='x' style=\"color: red\">b</span>"
    assert SAVE.remove_spans(text) == "ab"


def test_remove_spans_leaves_text_without_spans() -> None:
    assert SAVE.remove_spans("山に登る。") == "山に登る。"


def test_remove_spans_leaves_other_tags_and_span_like_words() -> None:
    # <spanner> is not a span tag; \b in the pattern keeps it.
    text = "<b>x</b><spanner>y</spanner>"
    assert SAVE.remove_spans(text) == text


def test_remove_spans_on_escaped_json_text() -> None:
    # In the JSON text the quotes of the style attribute are escaped;
    # the tags still go and the JSON stays valid.
    cleaned = SAVE.remove_spans(REPLY_TEXT)
    data = json.loads(cleaned)
    assert "<span" not in data["japanese"]
    assert "<span" not in data["english"]
    assert "</span>" not in cleaned


def test_without_spans_gives_a_no_span_reply() -> None:
    copy = SAVE.without_spans(make_message())
    parsed = parse_reply(text_of(copy))
    assert parsed.problem == PROBLEM_NO_SPAN
    assert parsed.japanese == "毎年夏に友達と山に登ります。"
    assert parsed.english == "Every summer I climb a mountain with friends."


def test_without_spans_keeps_thinking_block_and_other_fields() -> None:
    original = make_message()
    copy = SAVE.without_spans(original)
    assert copy.content[0] == original.content[0]
    assert copy.id == original.id
    assert copy.model == original.model
    assert copy.stop_reason == original.stop_reason
    assert copy.usage == original.usage
    assert len(copy.content) == len(original.content)


def test_without_spans_leaves_the_original_unchanged() -> None:
    original = make_message()
    SAVE.without_spans(original)
    assert text_of(original) == REPLY_TEXT


def test_without_spans_changes_every_text_block() -> None:
    message = make_message()
    message = message.model_copy(
        update={
            "content": [
                *message.content,
                TextBlock(type="text", text=f"{SPAN}x</span>"),
            ]
        }
    )
    copy = SAVE.without_spans(message)
    assert copy.content[2].text == "x"


# ---------------------------------------------------------------------
# first_half and cut_in_half
# ---------------------------------------------------------------------


def test_first_half_of_even_length() -> None:
    assert SAVE.first_half("abcd") == "ab"


def test_first_half_rounds_down() -> None:
    assert SAVE.first_half("abcde") == "ab"


def test_first_half_of_empty_and_single_character() -> None:
    assert SAVE.first_half("") == ""
    assert SAVE.first_half("a") == ""


def test_first_half_counts_characters_not_bytes() -> None:
    assert SAVE.first_half("登る山川") == "登る"


@pytest.mark.parametrize(
    "text", [REPLY_TEXT, "{}", '{"japanese": "a", "english": "b"}']
)
def test_first_half_of_a_json_object_is_not_json(text: str) -> None:
    with pytest.raises(json.JSONDecodeError):
        json.loads(SAVE.first_half(text))


def test_cut_in_half_gives_an_invalid_json_reply() -> None:
    copy = SAVE.cut_in_half(make_message())
    assert text_of(copy) == REPLY_TEXT[: len(REPLY_TEXT) // 2]
    assert parse_reply(text_of(copy)).problem == PROBLEM_INVALID_JSON


def test_cut_in_half_keeps_thinking_block_and_leaves_original() -> None:
    original = make_message()
    copy = SAVE.cut_in_half(original)
    assert copy.content[0] == original.content[0]
    assert text_of(original) == REPLY_TEXT


def test_copies_are_still_valid_message_json() -> None:
    # The saved files must load back as Message objects.
    for copy in (
        SAVE.without_spans(make_message()),
        SAVE.cut_in_half(make_message()),
    ):
        loaded = Message.model_validate_json(copy.model_dump_json())
        assert loaded == copy


# ---------------------------------------------------------------------
# read_api_key
# ---------------------------------------------------------------------


def test_read_api_key_returns_the_key() -> None:
    assert SAVE.read_api_key({"ANTHROPIC_API_KEY": "k-123"}) == "k-123"


def test_read_api_key_strips_outer_whitespace() -> None:
    assert SAVE.read_api_key({"ANTHROPIC_API_KEY": " k-123\n"}) == "k-123"


@pytest.mark.parametrize("environ", [{}, {"ANTHROPIC_API_KEY": ""}])
def test_read_api_key_missing_or_empty(environ: dict[str, str]) -> None:
    with pytest.raises(SAVE.SetupError, match="ANTHROPIC_API_KEY"):
        SAVE.read_api_key(environ)


def test_read_api_key_whitespace_only_counts_as_missing() -> None:
    with pytest.raises(SAVE.SetupError):
        SAVE.read_api_key({"ANTHROPIC_API_KEY": "   "})


def test_read_api_key_reads_the_real_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "from-env")
    assert SAVE.read_api_key() == "from-env"


def test_missing_key_message_does_not_hold_a_key() -> None:
    with pytest.raises(SAVE.SetupError) as caught:
        SAVE.read_api_key({"OTHER": "secret-value"})
    assert "secret-value" not in str(caught.value)


# ---------------------------------------------------------------------
# read_grammar
# ---------------------------------------------------------------------


def test_read_grammar_returns_the_points(tmp_path: Path) -> None:
    (tmp_path / "known_grammar.txt").write_text(
        "# comment\n～てから (after doing)\n\n～たい (want to)\n",
        encoding="utf-8",
    )
    assert SAVE.read_grammar(tmp_path) == [
        "～てから (after doing)",
        "～たい (want to)",
    ]


def test_read_grammar_missing_data_folder(tmp_path: Path) -> None:
    missing = tmp_path / "no-such-folder"
    with pytest.raises(SAVE.SetupError, match="does not exist"):
        SAVE.read_grammar(missing)


def test_read_grammar_data_folder_is_a_file(tmp_path: Path) -> None:
    file_path = tmp_path / "data"
    file_path.write_text("", encoding="utf-8")
    with pytest.raises(SAVE.SetupError, match="not a folder"):
        SAVE.read_grammar(file_path)


def test_read_grammar_missing_file(tmp_path: Path) -> None:
    with pytest.raises(SAVE.SetupError, match="known_grammar.txt"):
        SAVE.read_grammar(tmp_path)


def test_read_grammar_file_is_a_folder(tmp_path: Path) -> None:
    (tmp_path / "known_grammar.txt").mkdir()
    with pytest.raises(SAVE.SetupError, match="cannot read"):
        SAVE.read_grammar(tmp_path)


def test_read_grammar_not_utf8(tmp_path: Path) -> None:
    (tmp_path / "known_grammar.txt").write_bytes("～たい".encode("cp932"))
    with pytest.raises(SAVE.SetupError, match="not UTF-8"):
        SAVE.read_grammar(tmp_path)


@pytest.mark.parametrize("text", ["", "\n\n", "# only a comment\n"])
def test_read_grammar_no_points(tmp_path: Path, text: str) -> None:
    (tmp_path / "known_grammar.txt").write_text(text, encoding="utf-8")
    with pytest.raises(SAVE.SetupError, match="no grammar point"):
        SAVE.read_grammar(tmp_path)


# ---------------------------------------------------------------------
# build_request and the constants
# ---------------------------------------------------------------------


def test_build_request_uses_the_app_prompt() -> None:
    system_prompt, user_message = SAVE.build_request(["～たい (want to)"])
    assert system_prompt.startswith(load_system_prompt())
    assert "Grammar list (closed):\n～たい (want to)" in system_prompt
    assert "Known words:\n" + "、".join(SAVE.KNOWN_WORDS) in system_prompt
    assert user_message == (
        "Expression: 登る; Meaning: to ascend; to go up; to climb"
    )


def test_request_constants() -> None:
    assert SAVE.MODEL == "claude-sonnet-5-5"
    assert SAVE.MAX_TOKENS == 4000
    assert SAVE.EXPRESSION == "登る"
    assert SAVE.MEANING == "to ascend; to go up; to climb"


def test_known_words_are_about_twenty_distinct_words() -> None:
    assert 15 <= len(SAVE.KNOWN_WORDS) <= 25
    assert len(set(SAVE.KNOWN_WORDS)) == len(SAVE.KNOWN_WORDS)
    assert all(word.strip() == word and word for word in SAVE.KNOWN_WORDS)


def test_fixture_folder_is_in_tests_fixtures() -> None:
    assert SAVE.FIXTURE_DIR == PROJECT_ROOT / "tests" / "fixtures" / (
        "sentences"
    )


# ---------------------------------------------------------------------
# check_replies
# ---------------------------------------------------------------------


def test_check_replies_accepts_a_good_reply_and_its_copies() -> None:
    files = SAVE.fixture_files(make_message())
    SAVE.check_replies(
        files["reply_ok.json"],
        files["reply_no_span.json"],
        files["reply_invalid_json.json"],
    )


@pytest.mark.parametrize("stop_reason", ["max_tokens", "refusal", None])
def test_check_replies_rejects_other_stop_reasons(
    stop_reason: str | None,
) -> None:
    message = make_message(stop_reason=stop_reason)
    files = SAVE.fixture_files(message)
    with pytest.raises(SAVE.UnexpectedReplyError, match="stop reason"):
        SAVE.check_replies(
            files["reply_ok.json"],
            files["reply_no_span.json"],
            files["reply_invalid_json.json"],
        )


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("not json", PROBLEM_INVALID_JSON),
        ('{"japanese": "a"}', PROBLEM_MISSING_FIELD),
        ('{"japanese": "a", "english": "b"}', PROBLEM_NO_SPAN),
    ],
)
def test_check_replies_rejects_a_reply_that_fails_the_check(
    text: str, problem: str
) -> None:
    files = SAVE.fixture_files(make_message(text))
    with pytest.raises(SAVE.UnexpectedReplyError, match=problem):
        SAVE.check_replies(
            files["reply_ok.json"],
            files["reply_no_span.json"],
            files["reply_invalid_json.json"],
        )


def test_check_replies_rejects_a_wrong_no_span_copy() -> None:
    good = make_message()
    with pytest.raises(SAVE.UnexpectedReplyError, match="reply_no_span"):
        SAVE.check_replies(good, good, SAVE.cut_in_half(good))


def test_check_replies_rejects_a_wrong_invalid_json_copy() -> None:
    good = make_message()
    with pytest.raises(SAVE.UnexpectedReplyError, match="reply_invalid_json"):
        SAVE.check_replies(good, SAVE.without_spans(good), good)


# ---------------------------------------------------------------------
# fixture_files and save_fixtures
# ---------------------------------------------------------------------


def test_fixture_files_names_and_contents() -> None:
    message = make_message()
    files = SAVE.fixture_files(message)
    assert list(files) == [
        "reply_ok.json",
        "reply_no_span.json",
        "reply_invalid_json.json",
    ]
    assert files["reply_ok.json"] is message


def test_save_fixtures_writes_loadable_json(tmp_path: Path) -> None:
    folder = tmp_path / "fixtures" / "sentences"
    files = SAVE.fixture_files(make_message())
    SAVE.save_fixtures(files, folder)
    for name, reply in files.items():
        saved = (folder / name).read_text(encoding="utf-8")
        assert saved.endswith("}\n")
        assert Message.model_validate_json(saved) == reply


def test_save_fixtures_keeps_the_thinking_block(tmp_path: Path) -> None:
    SAVE.save_fixtures(SAVE.fixture_files(make_message()), tmp_path)
    data = json.loads((tmp_path / "reply_ok.json").read_text("utf-8"))
    assert [block["type"] for block in data["content"]] == [
        "thinking",
        "text",
    ]


def test_save_fixtures_overwrites_existing_files(tmp_path: Path) -> None:
    (tmp_path / "reply_ok.json").write_text("old", encoding="utf-8")
    SAVE.save_fixtures(SAVE.fixture_files(make_message()), tmp_path)
    assert (tmp_path / "reply_ok.json").read_text("utf-8") != "old"


def test_save_fixtures_raises_when_folder_cannot_be_made(
    tmp_path: Path,
) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("", encoding="utf-8")
    with pytest.raises(OSError):
        SAVE.save_fixtures(SAVE.fixture_files(make_message()), blocker)


# ---------------------------------------------------------------------
# main, with the call replaced
# ---------------------------------------------------------------------


class CallRecorder:
    """Replaces generate_reply; records calls, returns a message."""

    def __init__(self, response: Message) -> None:
        self.response = response
        self.calls: list[tuple[object, ...]] = []

    def __call__(self, *args: object) -> Message:
        self.calls.append(args)
        return self.response


@pytest.fixture
def setup_main(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> tuple[Path, Path]:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "known_grammar.txt").write_text(
        "～たい (want to)\n", encoding="utf-8"
    )
    fixture_dir = tmp_path / "fixtures"
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("JIDO_DATA_DIR", str(data_dir))
    monkeypatch.setattr(SAVE, "FIXTURE_DIR", fixture_dir)
    monkeypatch.setattr(SAVE, "make_client", lambda key: ("client", key))
    return data_dir, fixture_dir


def test_main_saves_three_files(
    monkeypatch: pytest.MonkeyPatch,
    setup_main: tuple[Path, Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    _, fixture_dir = setup_main
    recorder = CallRecorder(make_message())
    monkeypatch.setattr(SAVE, "generate_reply", recorder)
    assert SAVE.main() == SAVE.EXIT_SUCCESS
    assert sorted(path.name for path in fixture_dir.iterdir()) == [
        "reply_invalid_json.json",
        "reply_no_span.json",
        "reply_ok.json",
    ]
    assert "test-key" not in capsys.readouterr().out


def test_main_sends_the_request_once(
    monkeypatch: pytest.MonkeyPatch, setup_main: tuple[Path, Path]
) -> None:
    recorder = CallRecorder(make_message())
    monkeypatch.setattr(SAVE, "generate_reply", recorder)
    SAVE.main()
    assert len(recorder.calls) == 1
    client, system_prompt, user_message, model, max_tokens = recorder.calls[0]
    assert client == ("client", "test-key")
    assert "～たい (want to)" in system_prompt
    assert user_message == SAVE.build_request([])[1]
    assert model == "claude-sonnet-5-5"
    assert max_tokens == 4000


def test_main_without_key_makes_no_call(
    monkeypatch: pytest.MonkeyPatch,
    setup_main: tuple[Path, Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    _, fixture_dir = setup_main
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    recorder = CallRecorder(make_message())
    monkeypatch.setattr(SAVE, "generate_reply", recorder)
    assert SAVE.main() == SAVE.EXIT_NO_API_KEY
    assert recorder.calls == []
    assert not fixture_dir.exists()
    assert "ANTHROPIC_API_KEY is not set" in capsys.readouterr().err


def test_main_without_grammar_file_makes_no_call(
    monkeypatch: pytest.MonkeyPatch,
    setup_main: tuple[Path, Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    data_dir, fixture_dir = setup_main
    (data_dir / "known_grammar.txt").unlink()
    recorder = CallRecorder(make_message())
    monkeypatch.setattr(SAVE, "generate_reply", recorder)
    assert SAVE.main() == SAVE.EXIT_GRAMMAR_ERROR
    assert recorder.calls == []
    assert not fixture_dir.exists()
    assert "known_grammar.txt" in capsys.readouterr().err


def test_main_without_data_folder_makes_no_call(
    monkeypatch: pytest.MonkeyPatch,
    setup_main: tuple[Path, Path],
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("JIDO_DATA_DIR", str(tmp_path / "missing"))
    recorder = CallRecorder(make_message())
    monkeypatch.setattr(SAVE, "generate_reply", recorder)
    assert SAVE.main() == SAVE.EXIT_GRAMMAR_ERROR
    assert recorder.calls == []


def test_main_writes_nothing_for_a_bad_reply(
    monkeypatch: pytest.MonkeyPatch,
    setup_main: tuple[Path, Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    _, fixture_dir = setup_main
    recorder = CallRecorder(make_message("not json"))
    monkeypatch.setattr(SAVE, "generate_reply", recorder)
    assert SAVE.main() == SAVE.EXIT_UNEXPECTED_REPLY
    assert not fixture_dir.exists()
    error_output = capsys.readouterr().err
    assert "no file written" in error_output
    assert "not json" in error_output


def test_main_reports_a_write_error(
    monkeypatch: pytest.MonkeyPatch,
    setup_main: tuple[Path, Path],
    tmp_path: Path,
) -> None:
    blocker = tmp_path / "blocker"
    blocker.write_text("", encoding="utf-8")
    monkeypatch.setattr(SAVE, "FIXTURE_DIR", blocker / "sentences")
    monkeypatch.setattr(SAVE, "generate_reply", CallRecorder(make_message()))
    assert SAVE.main() == SAVE.EXIT_WRITE_ERROR


MESSAGES_URL = "https://api.anthropic.com/v1/messages"
FAKE_KEY = "sk-ant-fake-key-for-tests"


def authentication_error() -> anthropic.AuthenticationError:
    request = httpx2.Request("POST", MESSAGES_URL)
    response = httpx2.Response(401, request=request)
    return anthropic.AuthenticationError(
        "invalid x-api-key", response=response, body=None
    )


class RaisingCall:
    """Replaces generate_reply; records calls, raises an error."""

    def __init__(self, error: Exception) -> None:
        self.error = error
        self.calls: list[tuple[object, ...]] = []

    def __call__(self, *args: object) -> Message:
        self.calls.append(args)
        raise self.error


def test_main_reports_an_api_error(
    monkeypatch: pytest.MonkeyPatch,
    setup_main: tuple[Path, Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    _, fixture_dir = setup_main
    call = RaisingCall(authentication_error())
    monkeypatch.setattr(SAVE, "generate_reply", call)
    assert SAVE.main() == SAVE.EXIT_API_ERROR
    assert len(call.calls) == 1
    assert not fixture_dir.exists()
    output = capsys.readouterr()
    assert output.out == ""
    error_lines = output.err.splitlines()
    assert len(error_lines) == 1
    assert "AuthenticationError" in error_lines[0]
    assert "invalid x-api-key" in error_lines[0]


def test_main_api_error_output_does_not_hold_the_key(
    monkeypatch: pytest.MonkeyPatch,
    setup_main: tuple[Path, Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", FAKE_KEY)
    monkeypatch.setattr(
        SAVE, "generate_reply", RaisingCall(authentication_error())
    )
    assert SAVE.main() == SAVE.EXIT_API_ERROR
    output = capsys.readouterr()
    assert FAKE_KEY not in output.out
    assert FAKE_KEY not in output.err


def test_main_lets_other_errors_through(
    monkeypatch: pytest.MonkeyPatch, setup_main: tuple[Path, Path]
) -> None:
    # Only anthropic.APIError is caught; anything else is a bug and
    # keeps its traceback.
    monkeypatch.setattr(
        SAVE, "generate_reply", RaisingCall(RuntimeError("unexpected"))
    )
    with pytest.raises(RuntimeError, match="unexpected"):
        SAVE.main()
