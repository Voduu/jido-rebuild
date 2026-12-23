"""Speech synthesis through Azure, with retry and backoff (design 8).

`make_synthesizer` builds the one SpeechSynthesizer that the worker
threads share, as the reference does. `synthesize` sends plain text
and retries every failed attempt, a 429 included, with a wait that
starts at `first_wait_seconds` and doubles on each retry. It writes
no file and does not log: the caller decides what a failure means.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass

import azure.cognitiveservices.speech as speechsdk

# Design 8: mp3 at 24 kHz, 160 kbps, mono.
OUTPUT_FORMAT = (
    speechsdk.SpeechSynthesisOutputFormat.Audio24Khz160KBitRateMonoMp3
)
# Each retry waits twice as long as the one before.
BACKOFF_FACTOR = 2
# The error text for an attempt that raised RuntimeError starts with
# this label, before the exception's message.
RUNTIME_ERROR_LABEL = "RuntimeError"
# The error text for a completed result whose audio is empty.
EMPTY_AUDIO_TEXT = "Completed result without audio"


@dataclass(frozen=True, slots=True)
class SynthesisResult:
    """The outcome of one `synthesize` call.

    `audio` holds the mp3 bytes, or None when no attempt succeeded.
    `attempts` counts the calls made, the first one included. `error`
    is the text of the last failure when no attempt succeeded, and
    None on success.
    """

    audio: bytes | None
    attempts: int
    error: str | None


def make_synthesizer(
    key: str, endpoint: str, voice: str
) -> speechsdk.SpeechSynthesizer:
    """Return a SpeechSynthesizer for the voice and the mp3 format.

    `audio_config=None` keeps the audio in the result instead of
    playing it on a speaker, which is the SDK's default. The values
    come in as parameters; nothing is read from the environment.
    """
    config = speechsdk.SpeechConfig(subscription=key, endpoint=endpoint)
    config.speech_synthesis_voice_name = voice
    config.set_speech_synthesis_output_format(OUTPUT_FORMAT)
    return speechsdk.SpeechSynthesizer(speech_config=config, audio_config=None)


def synthesize(
    synthesizer: speechsdk.SpeechSynthesizer,
    text: str,
    retries: int,
    first_wait_seconds: float,
    sleep: Callable[[float], None] = time.sleep,
) -> SynthesisResult:
    """Return the audio for `text`, retrying failed attempts.

    At most 1 + `retries` attempts are made. Before retry n (n = 1,
    2, ...) the function waits `first_wait_seconds * 2 ** (n - 1)`,
    and it does not wait after the last failed attempt. Every result
    that is not completed audio counts as a failure, so a 429 needs
    no special case. A completed result without audio also counts
    as a failed attempt. A RuntimeError from the SDK, which it raises
    when a native call returns an error code, also counts as a failed
    attempt. Every other exception, and any exception from `sleep`,
    is not caught.
    """
    max_attempts = 1 + retries
    error = None
    for attempt in range(1, max_attempts + 1):
        if attempt > 1:
            sleep(retry_wait_seconds(first_wait_seconds, attempt - 1))
        try:
            result = synthesizer.speak_text_async(text).get()
        except RuntimeError as exception:
            error = label_with_message(RUNTIME_ERROR_LABEL, str(exception))
            continue
        if result.reason != speechsdk.ResultReason.SynthesizingAudioCompleted:
            error = failure_text(result)
            continue
        audio = bytes(result.audio_data)
        if not audio:
            error = EMPTY_AUDIO_TEXT
            continue
        return SynthesisResult(audio=audio, attempts=attempt, error=None)
    return SynthesisResult(audio=None, attempts=max_attempts, error=error)


def retry_wait_seconds(first_wait_seconds: float, retry_number: int) -> float:
    """Return the wait before retry `retry_number`, counted from 1."""
    return first_wait_seconds * BACKOFF_FACTOR ** (retry_number - 1)


def failure_text(result: speechsdk.SpeechSynthesisResult) -> str:
    """Return a short description of a failed synthesis result.

    A canceled result carries cancellation details with a reason, an
    error code and the service's message. Any other result has none,
    and its own reason name is used instead. The message follows the
    rule of `label_with_message`, so a message of None, which the SDK
    can return for a missing message, counts as empty.
    """
    details = result.cancellation_details
    if details is None:
        return result.reason.name
    reason_and_code = f"{details.reason.name}, {details.error_code.name}"
    return label_with_message(reason_and_code, details.error_details)


def label_with_message(label: str, message: str | None) -> str:
    """Return `label`, then ": " and the message, if there is one.

    The message is trimmed of surrounding whitespace. A message that
    is None, or empty after trimming, is left out with its colon.
    """
    trimmed = message.strip() if message is not None else ""
    if not trimmed:
        return label
    return f"{label}: {trimmed}"
