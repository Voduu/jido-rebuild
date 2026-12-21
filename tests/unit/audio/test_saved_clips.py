"""Tests that run the saved Azure clips through the audio code (14.6).

The clips in tests/fixtures/audio/ are real recordings, saved by
scripts/save_audio_clips.py. A fake synthesizer returns a clip's
bytes as a completed result, so synthesize, the file names and
write_audio run on real mp3 data. The spoken texts come from the
script's constants. No test reaches Azure or sleeps, and every file
is written under tmp_path.
"""

import importlib.util
import re
from pathlib import Path
from types import ModuleType

from support.fake_speech import (
    RATE_LIMIT_TEXT,
    FakeSleep,
    FakeSynthesizer,
    rate_limited,
    success,
)

from jido.audio.files import write_audio
from jido.audio.names import (
    clean_sentence,
    expression_audio_name,
    sentence_audio_name,
)
from jido.audio.synthesis import SynthesisResult, synthesize

# This file is tests/unit/audio/, three folders below the root.
PROJECT_ROOT = Path(__file__).resolve().parents[3]
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "save_audio_clips.py"
CLIP_DIR = PROJECT_ROOT / "tests" / "fixtures" / "audio"
EXPRESSION_CLIP = CLIP_DIR / "expression_clip.mp3"
SENTENCE_CLIP = CLIP_DIR / "sentence_clip.mp3"

EXPRESSION = "登る"
READING = "のぼる"
TAGGED_SENTENCE = "毎朝、近くの<b>山</b>に登ります。"

RETRIES = 3
FIRST_WAIT_SECONDS = 1.0

# A file name: prefix, a SHA-1 digest in lowercase hex, suffix.
NAME_SHAPE = re.compile(r"jido-[0-9a-f]{40}\.mp3")


def load_script() -> ModuleType:
    # scripts/ is not a package, so the script is loaded from its path.
    spec = importlib.util.spec_from_file_location(
        "save_audio_clips", SCRIPT_PATH
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SCRIPT = load_script()


def speak(
    synthesizer: FakeSynthesizer, text: str, sleep: FakeSleep | None = None
) -> SynthesisResult:
    return synthesize(
        synthesizer,  # type: ignore[arg-type]
        text,
        RETRIES,
        FIRST_WAIT_SECONDS,
        sleep or FakeSleep(),
    )


# ---------------------------------------------------------------------
# The saved clips
# ---------------------------------------------------------------------


def test_saved_clips_are_different_and_not_empty() -> None:
    expression = EXPRESSION_CLIP.read_bytes()
    sentence = SENTENCE_CLIP.read_bytes()
    assert expression
    assert sentence
    assert expression != sentence


# ---------------------------------------------------------------------
# Expression clip
# ---------------------------------------------------------------------


def test_expression_clip_is_written_under_its_jido_name(
    tmp_path: Path,
) -> None:
    clip = EXPRESSION_CLIP.read_bytes()
    synthesizer = FakeSynthesizer([success(clip)])
    result = speak(synthesizer, SCRIPT.EXPRESSION_TEXT)
    assert synthesizer.texts == [EXPRESSION]
    assert result.audio is not None

    name = expression_audio_name(EXPRESSION, READING)
    path = write_audio(tmp_path, name, result.audio)
    assert path == tmp_path / name
    assert path.is_file()
    assert NAME_SHAPE.fullmatch(path.name)
    assert path.read_bytes() == clip


# ---------------------------------------------------------------------
# Sentence clip
# ---------------------------------------------------------------------


def test_cleaned_tagged_sentence_equals_the_script_text() -> None:
    assert clean_sentence(TAGGED_SENTENCE) == SCRIPT.SENTENCE_TEXT


def test_sentence_clip_is_written_under_its_jido_name(
    tmp_path: Path,
) -> None:
    clip = SENTENCE_CLIP.read_bytes()
    cleaned = clean_sentence(TAGGED_SENTENCE)
    synthesizer = FakeSynthesizer([success(clip)])
    result = speak(synthesizer, cleaned)
    assert synthesizer.texts == [SCRIPT.SENTENCE_TEXT]
    assert result.audio is not None

    name = sentence_audio_name(cleaned)
    path = write_audio(tmp_path, name, result.audio)
    assert path == tmp_path / name
    assert NAME_SHAPE.fullmatch(path.name)
    assert path.read_bytes() == clip


# ---------------------------------------------------------------------
# Rerun
# ---------------------------------------------------------------------


def test_rerun_leaves_one_file_with_the_second_clip(tmp_path: Path) -> None:
    name = expression_audio_name(EXPRESSION, READING)
    write_audio(tmp_path, name, SENTENCE_CLIP.read_bytes())
    # The second write is shorter than the first.
    second = EXPRESSION_CLIP.read_bytes()
    write_audio(tmp_path, name, second)
    assert list(tmp_path.iterdir()) == [tmp_path / name]
    assert (tmp_path / name).read_bytes() == second


# ---------------------------------------------------------------------
# Retry and failure
# ---------------------------------------------------------------------


def test_retry_then_saved_clip() -> None:
    clip = EXPRESSION_CLIP.read_bytes()
    synthesizer = FakeSynthesizer([rate_limited(), success(clip)])
    sleep = FakeSleep()
    result = speak(synthesizer, SCRIPT.EXPRESSION_TEXT, sleep)
    assert result == SynthesisResult(audio=clip, attempts=2, error=None)
    assert sleep.waits == [FIRST_WAIT_SECONDS]


def test_failure_on_every_attempt_gives_no_audio(tmp_path: Path) -> None:
    synthesizer = FakeSynthesizer([rate_limited()] * (1 + RETRIES))
    result = speak(synthesizer, SCRIPT.EXPRESSION_TEXT)
    assert result.audio is None
    assert result.attempts == 1 + RETRIES
    assert result.error == RATE_LIMIT_TEXT
    # The caller writes only when there is audio, so nothing is here.
    if result.audio is not None:
        write_audio(tmp_path, "unused.mp3", result.audio)
    assert list(tmp_path.iterdir()) == []
