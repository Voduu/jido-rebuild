r"""Hand-run live burst test of Azure speech synthesis (8, 14.3).

It builds one synthesizer with the app's default voice and sends 60
real synthesize calls from 10 worker threads, all on that one shared
synthesizer, as the reference and the app do. The texts alternate
between the expression and the sentence of
scripts/save_audio_clips.py. Every call must return audio and no
error. No file is written. Run it when the SDK or the voice changes:

    pytest -m live tests/live/test_audio_call_live.py -v

The module is marked `live`, so a plain `pytest` leaves it out (the
marker is excluded in pyproject.toml's addopts). It skips when
AZURE_SPEECH_KEY or AZURE_SPEECH_ENDPOINT is not set. The calls count
against the Azure quota, and on a busy region the retries can make
the run take longer.
"""

import importlib.util
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import ModuleType

import pytest

from jido.audio.synthesis import (
    SynthesisResult,
    make_synthesizer,
    synthesize,
)
from jido.settings import (
    DEFAULT_AUDIO_FIRST_WAIT_SECONDS,
    DEFAULT_AUDIO_RETRIES,
    DEFAULT_VOICE,
)

pytestmark = pytest.mark.live

# This file is tests/live/, two folders below the root.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "save_audio_clips.py"
KEY_VARIABLE = "AZURE_SPEECH_KEY"
ENDPOINT_VARIABLE = "AZURE_SPEECH_ENDPOINT"

# The burst of design 8: 60 calls from 10 threads.
CALL_COUNT = 60
WORKER_COUNT = 10


def load_script() -> ModuleType:
    # The script holds the clip texts, so the test speaks the same
    # expression and sentence as the saved fixtures.
    spec = importlib.util.spec_from_file_location(
        "save_audio_clips", SCRIPT_PATH
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SAVE = load_script()


def burst_texts() -> list[str]:
    # Even positions get the expression, odd ones the sentence.
    texts = (SAVE.EXPRESSION_TEXT, SAVE.SENTENCE_TEXT)
    return [texts[index % len(texts)] for index in range(CALL_COUNT)]


def failure_lines(
    texts: list[str], results: list[SynthesisResult]
) -> list[str]:
    # One line per call without audio or with an error. Only the
    # call number, the text and the error text are shown, never the
    # key.
    return [
        f"call {number}: {text}: {result.error}"
        for number, (text, result) in enumerate(
            zip(texts, results, strict=True), start=1
        )
        if not result.audio or result.error is not None
    ]


def test_sixty_calls_from_ten_threads_on_one_synthesizer() -> None:
    # The skips live in the test, not at import: a plain pytest
    # deselects the module by its marker and never runs this.
    api_key = os.environ.get(KEY_VARIABLE, "").strip()
    if not api_key:
        pytest.skip(f"{KEY_VARIABLE} is not set")
    endpoint = os.environ.get(ENDPOINT_VARIABLE, "").strip()
    if not endpoint:
        pytest.skip(f"{ENDPOINT_VARIABLE} is not set")

    synthesizer = make_synthesizer(api_key, endpoint, DEFAULT_VOICE)

    def speak(text: str) -> SynthesisResult:
        return synthesize(
            synthesizer,
            text,
            DEFAULT_AUDIO_RETRIES,
            DEFAULT_AUDIO_FIRST_WAIT_SECONDS,
            time.sleep,
        )

    texts = burst_texts()
    with ThreadPoolExecutor(max_workers=WORKER_COUNT) as pool:
        results = list(pool.map(speak, texts))

    failures = failure_lines(texts, results)
    assert not failures, (
        f"{len(failures)} of {CALL_COUNT} calls failed:\n"
        + "\n".join(failures)
    )
