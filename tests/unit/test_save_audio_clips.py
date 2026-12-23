"""Tests for the script that saves real Azure audio clips (14.6).

No test reaches Azure and no test reads a .env file. main() runs with
make_synthesizer replaced by a fake that hands out prepared results
shaped like the SDK's (reason values from the real enums), the fixture
folder moved into tmp_path, and a fake sleep, so the whole path is
tested without a key, a network or a real wait.
"""

import importlib.util
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType

import azure.cognitiveservices.speech as speechsdk
import pytest

from jido.audio.synthesis import EMPTY_AUDIO_TEXT
from jido.settings import (
    DEFAULT_AUDIO_FIRST_WAIT_SECONDS,
    DEFAULT_AUDIO_RETRIES,
    DEFAULT_VOICE,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "save_audio_clips.py"


def load_script() -> ModuleType:
    # scripts/ is not a package, so the script is loaded from its path.
    spec = importlib.util.spec_from_file_location(
        "save_audio_clips", SCRIPT_PATH
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SAVE = load_script()

COMPLETED = speechsdk.ResultReason.SynthesizingAudioCompleted
CANCELED = speechsdk.ResultReason.Canceled

FAKE_KEY = "fake-azure-key-0123456789abcdef"
FAKE_ENDPOINT = "https://example.invalid/"
EXPRESSION_AUDIO = b"ID3\x04\x00expression clip\xff\xfb"
SENTENCE_AUDIO = b"ID3\x04\x00sentence clip, a longer one\xff\xfb"
RATE_LIMIT_TEXT = "Error, TooManyRequests: Too many requests"
# Every attempt of one clip: the first call and the default retries.
ATTEMPTS_PER_CLIP = 1 + DEFAULT_AUDIO_RETRIES


# ---------------------------------------------------------------------
# Fakes
# ---------------------------------------------------------------------


@dataclass
class FakeCancellationDetails:
    reason: speechsdk.CancellationReason
    error_code: speechsdk.CancellationErrorCode
    error_details: str


@dataclass
class FakeResult:
    reason: speechsdk.ResultReason
    audio_data: bytes = b""
    cancellation_details: FakeCancellationDetails | None = None


@dataclass
class FakeFuture:
    result: FakeResult

    def get(self) -> FakeResult:
        return self.result


@dataclass
class FakeSynthesizer:
    """Returns the prepared results in order, one per call."""

    results: list[FakeResult]
    texts: list[str] = field(default_factory=list)

    def speak_text_async(self, text: str) -> FakeFuture:
        self.texts.append(text)
        return FakeFuture(self.results[len(self.texts) - 1])


@dataclass
class FactoryRecorder:
    """Stands in for make_synthesizer and records its arguments."""

    synthesizer: FakeSynthesizer
    calls: list[tuple[str, str, str]] = field(default_factory=list)

    def __call__(self, key: str, endpoint: str, voice: str) -> object:
        self.calls.append((key, endpoint, voice))
        return self.synthesizer


@dataclass
class FakeSleep:
    waits: list[float] = field(default_factory=list)

    def __call__(self, seconds: float) -> None:
        self.waits.append(seconds)


def success(audio: bytes) -> FakeResult:
    return FakeResult(reason=COMPLETED, audio_data=audio)


def rate_limited() -> FakeResult:
    details = FakeCancellationDetails(
        speechsdk.CancellationReason.Error,
        speechsdk.CancellationErrorCode.TooManyRequests,
        "Too many requests",
    )
    return FakeResult(reason=CANCELED, cancellation_details=details)


def failed_clip() -> list[FakeResult]:
    # Every attempt of one clip fails.
    return [rate_limited()] * ATTEMPTS_PER_CLIP


@pytest.fixture
def fixture_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    folder = tmp_path / "fixtures" / "audio"
    monkeypatch.setenv("AZURE_SPEECH_KEY", FAKE_KEY)
    monkeypatch.setenv("AZURE_SPEECH_ENDPOINT", FAKE_ENDPOINT)
    monkeypatch.setattr(SAVE, "FIXTURE_DIR", folder)
    return folder


def install(
    monkeypatch: pytest.MonkeyPatch, results: list[FakeResult]
) -> FactoryRecorder:
    factory = FactoryRecorder(FakeSynthesizer(results))
    monkeypatch.setattr(SAVE, "make_synthesizer", factory)
    return factory


def both_succeed() -> list[FakeResult]:
    return [success(EXPRESSION_AUDIO), success(SENTENCE_AUDIO)]


# ---------------------------------------------------------------------
# The constants
# ---------------------------------------------------------------------


def test_texts_and_file_names() -> None:
    assert SAVE.EXPRESSION_TEXT == "登る"
    assert SAVE.SENTENCE_TEXT == "毎朝、近くの山に登ります。"
    assert SAVE.EXPRESSION_FILE_NAME == "expression_clip.mp3"
    assert SAVE.SENTENCE_FILE_NAME == "sentence_clip.mp3"


def test_fixture_folder_is_tests_fixtures_audio() -> None:
    assert SAVE.FIXTURE_DIR == PROJECT_ROOT / "tests" / "fixtures" / "audio"


def test_exit_codes() -> None:
    assert SAVE.EXIT_SUCCESS == 0
    assert SAVE.EXIT_MISSING_VARIABLE == 3
    assert SAVE.EXIT_NO_AUDIO == 5
    assert SAVE.EXIT_WRITE_ERROR == 6


def test_write_error_code_matches_save_api_replies() -> None:
    spec = importlib.util.spec_from_file_location(
        "save_api_replies", PROJECT_ROOT / "scripts" / "save_api_replies.py"
    )
    replies = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(replies)
    assert SAVE.EXIT_WRITE_ERROR == replies.EXIT_WRITE_ERROR


# ---------------------------------------------------------------------
# Reading the key and the endpoint
# ---------------------------------------------------------------------


def test_read_api_key_and_endpoint_when_both_present() -> None:
    environ = {
        "AZURE_SPEECH_KEY": FAKE_KEY,
        "AZURE_SPEECH_ENDPOINT": FAKE_ENDPOINT,
    }
    assert SAVE.read_api_key(environ) == FAKE_KEY
    assert SAVE.read_endpoint(environ) == FAKE_ENDPOINT


def test_read_api_key_strips_whitespace() -> None:
    environ = {"AZURE_SPEECH_KEY": f"  {FAKE_KEY}\n"}
    assert SAVE.read_api_key(environ) == FAKE_KEY


def test_read_endpoint_strips_whitespace() -> None:
    environ = {"AZURE_SPEECH_ENDPOINT": f"\t{FAKE_ENDPOINT}  "}
    assert SAVE.read_endpoint(environ) == FAKE_ENDPOINT


def test_read_api_key_missing() -> None:
    with pytest.raises(SAVE.SetupError, match="AZURE_SPEECH_KEY is not set"):
        SAVE.read_api_key({"AZURE_SPEECH_ENDPOINT": FAKE_ENDPOINT})


@pytest.mark.parametrize(
    "value", ["", "   ", "\n"], ids=["empty", "spaces", "newline"]
)
def test_read_api_key_empty(value: str) -> None:
    with pytest.raises(SAVE.SetupError, match="AZURE_SPEECH_KEY is not set"):
        SAVE.read_api_key({"AZURE_SPEECH_KEY": value})


def test_read_endpoint_missing() -> None:
    with pytest.raises(
        SAVE.SetupError, match="AZURE_SPEECH_ENDPOINT is not set"
    ):
        SAVE.read_endpoint({"AZURE_SPEECH_KEY": FAKE_KEY})


@pytest.mark.parametrize(
    "value", ["", "   ", "\n"], ids=["empty", "spaces", "newline"]
)
def test_read_endpoint_empty(value: str) -> None:
    with pytest.raises(
        SAVE.SetupError, match="AZURE_SPEECH_ENDPOINT is not set"
    ):
        SAVE.read_endpoint({"AZURE_SPEECH_ENDPOINT": value})


def test_read_api_key_reads_the_real_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AZURE_SPEECH_KEY", "from-env")
    assert SAVE.read_api_key() == "from-env"


def test_read_endpoint_reads_the_real_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AZURE_SPEECH_ENDPOINT", "https://from-env.invalid/")
    assert SAVE.read_endpoint() == "https://from-env.invalid/"


def test_missing_key_message_does_not_hold_a_value() -> None:
    with pytest.raises(SAVE.SetupError) as raised:
        SAVE.read_api_key({"AZURE_SPEECH_KEY": "   "})
    assert str(raised.value) == "AZURE_SPEECH_KEY is not set"


# ---------------------------------------------------------------------
# main: success
# ---------------------------------------------------------------------


def test_main_success_writes_both_files_with_the_fake_bytes(
    monkeypatch: pytest.MonkeyPatch, fixture_dir: Path
) -> None:
    install(monkeypatch, both_succeed())
    assert SAVE.main(FakeSleep()) == SAVE.EXIT_SUCCESS
    expression = fixture_dir / "expression_clip.mp3"
    sentence = fixture_dir / "sentence_clip.mp3"
    assert expression.read_bytes() == EXPRESSION_AUDIO
    assert sentence.read_bytes() == SENTENCE_AUDIO
    assert sorted(fixture_dir.iterdir()) == [expression, sentence]


def test_main_sends_both_texts_in_order(
    monkeypatch: pytest.MonkeyPatch, fixture_dir: Path
) -> None:
    factory = install(monkeypatch, both_succeed())
    SAVE.main(FakeSleep())
    assert factory.synthesizer.texts == ["登る", "毎朝、近くの山に登ります。"]


def test_main_builds_one_synthesizer_with_the_defaults(
    monkeypatch: pytest.MonkeyPatch, fixture_dir: Path
) -> None:
    factory = install(monkeypatch, both_succeed())
    SAVE.main(FakeSleep())
    assert factory.calls == [(FAKE_KEY, FAKE_ENDPOINT, DEFAULT_VOICE)]


def test_main_creates_the_missing_fixture_folder(
    monkeypatch: pytest.MonkeyPatch, fixture_dir: Path
) -> None:
    assert not fixture_dir.exists()
    install(monkeypatch, both_succeed())
    assert SAVE.main(FakeSleep()) == SAVE.EXIT_SUCCESS
    assert fixture_dir.is_dir()


def test_main_prints_each_file_and_its_size(
    monkeypatch: pytest.MonkeyPatch,
    fixture_dir: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    install(monkeypatch, both_succeed())
    SAVE.main(FakeSleep())
    lines = capsys.readouterr().out.splitlines()
    assert lines == [
        f"Wrote {fixture_dir / 'expression_clip.mp3'} "
        f"({len(EXPRESSION_AUDIO)} bytes)",
        f"Wrote {fixture_dir / 'sentence_clip.mp3'} "
        f"({len(SENTENCE_AUDIO)} bytes)",
    ]


def test_main_success_output_does_not_hold_the_key(
    monkeypatch: pytest.MonkeyPatch,
    fixture_dir: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    install(monkeypatch, both_succeed())
    SAVE.main(FakeSleep())
    output = capsys.readouterr()
    assert FAKE_KEY not in output.out
    assert FAKE_KEY not in output.err


def test_main_overwrites_an_existing_clip(
    monkeypatch: pytest.MonkeyPatch, fixture_dir: Path
) -> None:
    fixture_dir.mkdir(parents=True)
    old = fixture_dir / "expression_clip.mp3"
    old.write_bytes(b"an older and longer recording of the word")
    install(monkeypatch, both_succeed())
    assert SAVE.main(FakeSleep()) == SAVE.EXIT_SUCCESS
    assert old.read_bytes() == EXPRESSION_AUDIO


def test_main_success_after_a_retry_uses_the_default_first_wait(
    monkeypatch: pytest.MonkeyPatch, fixture_dir: Path
) -> None:
    install(
        monkeypatch,
        [rate_limited(), success(EXPRESSION_AUDIO), success(SENTENCE_AUDIO)],
    )
    sleep = FakeSleep()
    assert SAVE.main(sleep) == SAVE.EXIT_SUCCESS
    assert sleep.waits == [DEFAULT_AUDIO_FIRST_WAIT_SECONDS]


# ---------------------------------------------------------------------
# main: missing key or endpoint
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "variable", ["AZURE_SPEECH_KEY", "AZURE_SPEECH_ENDPOINT"]
)
def test_main_without_a_variable_makes_no_call(
    monkeypatch: pytest.MonkeyPatch,
    fixture_dir: Path,
    capsys: pytest.CaptureFixture[str],
    variable: str,
) -> None:
    monkeypatch.delenv(variable)
    factory = install(monkeypatch, both_succeed())
    assert SAVE.main(FakeSleep()) == SAVE.EXIT_MISSING_VARIABLE
    assert factory.calls == []
    assert factory.synthesizer.texts == []
    assert f"{variable} is not set" in capsys.readouterr().err
    assert not fixture_dir.exists()


@pytest.mark.parametrize(
    "variable", ["AZURE_SPEECH_KEY", "AZURE_SPEECH_ENDPOINT"]
)
def test_main_with_an_empty_variable_makes_no_call(
    monkeypatch: pytest.MonkeyPatch,
    fixture_dir: Path,
    variable: str,
) -> None:
    monkeypatch.setenv(variable, "  ")
    factory = install(monkeypatch, both_succeed())
    assert SAVE.main(FakeSleep()) == SAVE.EXIT_MISSING_VARIABLE
    assert factory.calls == []


def test_main_missing_endpoint_output_does_not_hold_the_key(
    monkeypatch: pytest.MonkeyPatch,
    fixture_dir: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delenv("AZURE_SPEECH_ENDPOINT")
    install(monkeypatch, both_succeed())
    SAVE.main(FakeSleep())
    output = capsys.readouterr()
    assert FAKE_KEY not in output.out
    assert FAKE_KEY not in output.err


# ---------------------------------------------------------------------
# main: a failed or empty clip
# ---------------------------------------------------------------------


def test_main_failed_expression_clip_writes_nothing(
    monkeypatch: pytest.MonkeyPatch,
    fixture_dir: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    factory = install(monkeypatch, failed_clip())
    assert SAVE.main(FakeSleep()) == SAVE.EXIT_NO_AUDIO
    assert not fixture_dir.exists()
    # The sentence is never asked for.
    assert factory.synthesizer.texts == ["登る"] * ATTEMPTS_PER_CLIP
    error_output = capsys.readouterr().err
    assert error_output == (
        f"expression_clip.mp3: {RATE_LIMIT_TEXT}; no file written\n"
    )


def test_main_failed_sentence_clip_writes_nothing(
    monkeypatch: pytest.MonkeyPatch,
    fixture_dir: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    install(monkeypatch, [success(EXPRESSION_AUDIO), *failed_clip()])
    assert SAVE.main(FakeSleep()) == SAVE.EXIT_NO_AUDIO
    assert not fixture_dir.exists()
    error_output = capsys.readouterr().err
    assert error_output == (
        f"sentence_clip.mp3: {RATE_LIMIT_TEXT}; no file written\n"
    )


def test_main_failed_clip_retries_with_the_default_waits(
    monkeypatch: pytest.MonkeyPatch, fixture_dir: Path
) -> None:
    install(monkeypatch, failed_clip())
    sleep = FakeSleep()
    SAVE.main(sleep)
    assert len(sleep.waits) == DEFAULT_AUDIO_RETRIES
    assert sleep.waits[0] == DEFAULT_AUDIO_FIRST_WAIT_SECONDS


def test_main_failed_clip_leaves_existing_clips_alone(
    monkeypatch: pytest.MonkeyPatch, fixture_dir: Path
) -> None:
    fixture_dir.mkdir(parents=True)
    old = fixture_dir / "expression_clip.mp3"
    old.write_bytes(b"old clip")
    install(monkeypatch, [success(EXPRESSION_AUDIO), *failed_clip()])
    assert SAVE.main(FakeSleep()) == SAVE.EXIT_NO_AUDIO
    assert old.read_bytes() == b"old clip"


def test_main_failure_output_does_not_hold_the_key(
    monkeypatch: pytest.MonkeyPatch,
    fixture_dir: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    install(monkeypatch, failed_clip())
    SAVE.main(FakeSleep())
    output = capsys.readouterr()
    assert FAKE_KEY not in output.out
    assert FAKE_KEY not in output.err


def test_main_empty_expression_audio_writes_nothing(
    monkeypatch: pytest.MonkeyPatch,
    fixture_dir: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    empty_clip = [success(b"")] * ATTEMPTS_PER_CLIP
    factory = install(monkeypatch, [*empty_clip, success(SENTENCE_AUDIO)])
    assert SAVE.main(FakeSleep()) == SAVE.EXIT_NO_AUDIO
    assert not fixture_dir.exists()
    assert factory.synthesizer.texts == ["登る"] * ATTEMPTS_PER_CLIP
    assert capsys.readouterr().err == (
        f"expression_clip.mp3: {EMPTY_AUDIO_TEXT}; no file written\n"
    )


def test_main_empty_sentence_audio_writes_nothing(
    monkeypatch: pytest.MonkeyPatch,
    fixture_dir: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    empty_clip = [success(b"")] * ATTEMPTS_PER_CLIP
    install(monkeypatch, [success(EXPRESSION_AUDIO), *empty_clip])
    assert SAVE.main(FakeSleep()) == SAVE.EXIT_NO_AUDIO
    assert not fixture_dir.exists()
    assert capsys.readouterr().err == (
        f"sentence_clip.mp3: {EMPTY_AUDIO_TEXT}; no file written\n"
    )


# ---------------------------------------------------------------------
# main: a write error
# ---------------------------------------------------------------------


def test_main_reports_a_write_error(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    fixture_dir: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # A file where the folder should go: mkdir fails.
    blocker = tmp_path / "blocker"
    blocker.write_text("", encoding="utf-8")
    monkeypatch.setattr(SAVE, "FIXTURE_DIR", blocker / "audio")
    install(monkeypatch, both_succeed())
    assert SAVE.main(FakeSleep()) == SAVE.EXIT_WRITE_ERROR
    error_output = capsys.readouterr().err
    assert error_output.startswith("cannot write the clips: ")
    assert FAKE_KEY not in error_output


def test_main_reports_a_write_error_from_a_clip_file(
    monkeypatch: pytest.MonkeyPatch,
    fixture_dir: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # A folder where the sentence clip should go: its write fails.
    (fixture_dir / "sentence_clip.mp3").mkdir(parents=True)
    install(monkeypatch, both_succeed())
    assert SAVE.main(FakeSleep()) == SAVE.EXIT_WRITE_ERROR
    assert capsys.readouterr().err.startswith("cannot write the clips: ")
