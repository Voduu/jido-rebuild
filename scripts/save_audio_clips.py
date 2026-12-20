r"""Save two real Azure audio clips as fixtures.

A hand-run script (design doc 14.6). It builds one synthesizer with
the app's default voice, retries and first wait (jido.settings), makes
two real synthesis calls, and saves two files in tests/fixtures/audio/:

- expression_clip.mp3: the word 登る.
- sentence_clip.mp3: the sentence 毎朝、近くの山に登ります。

Both clips must come back with audio, and neither may be empty;
otherwise no file is written. The expression clip is made first, and
a failed expression clip stops the script before the sentence call.
The two files are written one after another, so if a write fails
partway, one file can be from this run and the other from an earlier
one; rerunning the script overwrites both. The folder is created when
missing.

The key and the endpoint come from the environment variables
AZURE_SPEECH_KEY and AZURE_SPEECH_ENDPOINT, and both are checked
before the first call. The key is never printed.

Usage (from the repository root, with the .venv activated):
    AZURE_SPEECH_KEY=... AZURE_SPEECH_ENDPOINT=... \
        python scripts/save_audio_clips.py
"""

import os
import sys
import time
from collections.abc import Callable, Mapping
from pathlib import Path

import azure.cognitiveservices.speech as speechsdk

from jido.audio.files import write_audio
from jido.audio.synthesis import make_synthesizer, synthesize
from jido.settings import (
    DEFAULT_AUDIO_FIRST_WAIT_SECONDS,
    DEFAULT_AUDIO_RETRIES,
    DEFAULT_VOICE,
)

# The environment variables that hold the Azure key and endpoint.
KEY_VARIABLE = "AZURE_SPEECH_KEY"
ENDPOINT_VARIABLE = "AZURE_SPEECH_ENDPOINT"

# The texts spoken for the two clips.
EXPRESSION_TEXT = "登る"
SENTENCE_TEXT = "毎朝、近くの山に登ります。"

# The repository root: this file is scripts/save_audio_clips.py.
REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE_DIR = REPO_ROOT / "tests" / "fixtures" / "audio"
EXPRESSION_FILE_NAME = "expression_clip.mp3"
SENTENCE_FILE_NAME = "sentence_clip.mp3"

# Each fixture file and the text spoken for it, in call order.
CLIPS = (
    (EXPRESSION_FILE_NAME, EXPRESSION_TEXT),
    (SENTENCE_FILE_NAME, SENTENCE_TEXT),
)

# Exit codes, in the range style of save_api_replies.py. 1 is left out
# because Python exits with 1 on an uncaught error, and 2 because
# argparse uses it for usage errors.
EXIT_SUCCESS = 0
# AZURE_SPEECH_KEY or AZURE_SPEECH_ENDPOINT is not set.
EXIT_MISSING_VARIABLE = 3
# A clip failed after its retries, or came back empty.
EXIT_NO_AUDIO = 5
# A fixture file cannot be written (the code save_api_replies.py uses).
EXIT_WRITE_ERROR = 6


class SetupError(Exception):
    """An input the calls need is missing."""


class NoAudioError(Exception):
    """A clip failed after its retries or holds no audio."""


def read_variable(
    variable: str, environ: Mapping[str, str] | None = None
) -> str:
    """Return the stripped value of an environment variable.

    `environ` stands in for os.environ in tests; None reads the real
    environment. Raise SetupError when the variable is unset, empty
    or only whitespace. The value itself is never put in a message.
    """
    if environ is None:
        environ = os.environ
    value = environ.get(variable, "").strip()
    if not value:
        raise SetupError(f"{variable} is not set")
    return value


def read_api_key(environ: Mapping[str, str] | None = None) -> str:
    """Return the Azure key from AZURE_SPEECH_KEY."""
    return read_variable(KEY_VARIABLE, environ)


def read_endpoint(environ: Mapping[str, str] | None = None) -> str:
    """Return the Azure endpoint from AZURE_SPEECH_ENDPOINT."""
    return read_variable(ENDPOINT_VARIABLE, environ)


def make_clips(
    synthesizer: speechsdk.SpeechSynthesizer,
    sleep: Callable[[float], None],
) -> dict[str, bytes]:
    """Return the audio of each clip by file name.

    The clips are made in the order of CLIPS with the default retries
    and first wait. Raise NoAudioError at the first clip that failed
    or came back empty, so no later call is made.
    """
    clips = {}
    for file_name, text in CLIPS:
        result = synthesize(
            synthesizer,
            text,
            DEFAULT_AUDIO_RETRIES,
            DEFAULT_AUDIO_FIRST_WAIT_SECONDS,
            sleep,
        )
        if result.audio is None:
            raise NoAudioError(f"{file_name}: {result.error}")
        if not result.audio:
            raise NoAudioError(f"{file_name}: the audio is empty")
        clips[file_name] = result.audio
    return clips


def save_clips(clips: Mapping[str, bytes], folder: Path) -> list[Path]:
    """Write each clip to its file in the folder; return the paths.

    The folder is created when missing, and existing files are
    overwritten. Raise OSError when a file cannot be written.
    """
    folder.mkdir(parents=True, exist_ok=True)
    return [write_audio(folder, name, audio) for name, audio in clips.items()]


def main(sleep: Callable[[float], None] = time.sleep) -> int:
    """Make the two clips, save them; return the exit code.

    The key and the endpoint are checked before the first call, so a
    setup mistake costs nothing. `sleep` is the wait between retries;
    tests pass a fake so they do not wait.
    """
    try:
        api_key = read_api_key()
        endpoint = read_endpoint()
    except SetupError as error:
        print(error, file=sys.stderr)
        return EXIT_MISSING_VARIABLE

    synthesizer = make_synthesizer(api_key, endpoint, DEFAULT_VOICE)
    try:
        clips = make_clips(synthesizer, sleep)
    except NoAudioError as error:
        print(f"{error}; no file written", file=sys.stderr)
        return EXIT_NO_AUDIO

    try:
        paths = save_clips(clips, FIXTURE_DIR)
    except OSError as error:
        reason = error.strerror or str(error)
        print(f"cannot write the clips: {reason}", file=sys.stderr)
        return EXIT_WRITE_ERROR

    for path in paths:
        print(f"Wrote {path} ({path.stat().st_size} bytes)")
    return EXIT_SUCCESS


if __name__ == "__main__":
    sys.exit(main())
