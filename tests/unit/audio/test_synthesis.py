"""Tests for the Azure speech synthesis wrapper (8).

No test reaches Azure and no test sleeps. The fakes come from
tests/support/fake_speech.py: a fake synthesizer hands out prepared
results that look like the SDK's, and a fake sleep records each wait
instead of waiting.
"""

from dataclasses import FrozenInstanceError

import azure.cognitiveservices.speech as speechsdk
import pytest
from support.fake_speech import (
    CANCEL_ERROR,
    CANCELED,
    CLIP,
    RATE_LIMIT_TEXT,
    SERVICE_TIMEOUT,
    TIMEOUT_TEXT,
    FakeCancellationDetails,
    FakeFuture,
    FakeResult,
    FakeSleep,
    FakeSynthesizer,
    rate_limited,
    success,
    timed_out,
)

from jido.audio.synthesis import (
    BACKOFF_FACTOR,
    EMPTY_AUDIO_TEXT,
    OUTPUT_FORMAT,
    SynthesisResult,
    make_synthesizer,
    synthesize,
)

TEXT = "晩ご飯を食べたいです。"

DUMMY_KEY = "dummy-key-for-tests"
DUMMY_ENDPOINT = "https://example.invalid/"
VOICE = "ja-JP-NanamiNeural"


def run(
    results: list[FakeResult | Exception],
    retries: int = 3,
    first_wait_seconds: float = 1.0,
) -> tuple[SynthesisResult, FakeSynthesizer, FakeSleep]:
    synthesizer = FakeSynthesizer(results)
    sleep = FakeSleep()
    outcome = synthesize(
        synthesizer,  # type: ignore[arg-type]
        TEXT,
        retries,
        first_wait_seconds,
        sleep,
    )
    return outcome, synthesizer, sleep


# ---------------------------------------------------------------------
# First attempt succeeds
# ---------------------------------------------------------------------


def test_first_attempt_success_returns_the_audio_unchanged() -> None:
    outcome, _, _ = run([success()])
    assert outcome.audio == CLIP


def test_first_attempt_success_counts_one_attempt() -> None:
    outcome, _, _ = run([success()])
    assert outcome == SynthesisResult(audio=CLIP, attempts=1, error=None)


def test_first_attempt_success_never_sleeps() -> None:
    _, _, sleep = run([success()])
    assert sleep.waits == []


def test_text_reaches_speak_text_async_unchanged() -> None:
    # Plain text, no SSML wrapping, no trimming.
    text = "  <b>食べる</b> & 飲む  "
    synthesizer = FakeSynthesizer([success()])
    synthesize(
        synthesizer,  # type: ignore[arg-type]
        text,
        3,
        1.0,
        FakeSleep(),
    )
    assert synthesizer.texts == [text]


def test_audio_is_returned_as_bytes() -> None:
    outcome, _, _ = run([success(bytearray(CLIP))])  # type: ignore[arg-type]
    assert type(outcome.audio) is bytes
    assert outcome.audio == CLIP


# ---------------------------------------------------------------------
# A completed result without audio
# ---------------------------------------------------------------------


def test_empty_completed_result_then_success() -> None:
    outcome, synthesizer, sleep = run(
        [success(b""), success()], first_wait_seconds=1.5
    )
    assert outcome == SynthesisResult(audio=CLIP, attempts=2, error=None)
    assert sleep.waits == [1.5]
    assert synthesizer.texts == [TEXT, TEXT]


def test_empty_audio_on_every_attempt() -> None:
    outcome, synthesizer, sleep = run(
        [success(b"")] * 4, retries=3, first_wait_seconds=1.0
    )
    assert outcome == SynthesisResult(
        audio=None, attempts=4, error=EMPTY_AUDIO_TEXT
    )
    assert len(synthesizer.texts) == 4
    # Three sleeps, before retries 1, 2 and 3; none after the last.
    assert sleep.waits == [1.0, 2.0, 4.0]


def test_empty_audio_with_zero_retries_makes_one_attempt() -> None:
    outcome, synthesizer, sleep = run([success(b"")], retries=0)
    assert outcome == SynthesisResult(
        audio=None, attempts=1, error=EMPTY_AUDIO_TEXT
    )
    assert len(synthesizer.texts) == 1
    assert sleep.waits == []


# ---------------------------------------------------------------------
# Retries
# ---------------------------------------------------------------------


def test_one_failure_then_success() -> None:
    outcome, synthesizer, sleep = run(
        [rate_limited(), success()], first_wait_seconds=1.5
    )
    assert outcome == SynthesisResult(audio=CLIP, attempts=2, error=None)
    assert sleep.waits == [1.5]
    assert synthesizer.texts == [TEXT, TEXT]


def test_success_after_two_failures_stops_retrying() -> None:
    # Two more results are prepared; they must never be asked for.
    outcome, synthesizer, sleep = run(
        [rate_limited(), timed_out(), success(), rate_limited(), success()]
    )
    assert outcome == SynthesisResult(audio=CLIP, attempts=3, error=None)
    assert len(synthesizer.texts) == 3
    assert sleep.waits == [1.0, 2.0]


def test_all_attempts_fail_with_three_retries() -> None:
    outcome, synthesizer, sleep = run(
        [rate_limited(), rate_limited(), rate_limited(), timed_out()],
        retries=3,
        first_wait_seconds=1.0,
    )
    assert outcome.audio is None
    assert outcome.attempts == 4
    assert len(synthesizer.texts) == 4
    # Three sleeps, before retries 1, 2 and 3; none after the last.
    assert sleep.waits == [1.0, 2.0, 4.0]


def test_all_attempts_fail_error_holds_the_last_failure() -> None:
    outcome, _, _ = run(
        [rate_limited(), rate_limited(), rate_limited(), timed_out()],
        retries=3,
    )
    assert outcome.error == TIMEOUT_TEXT


def test_waits_scale_with_the_first_wait() -> None:
    _, _, sleep = run([rate_limited()] * 4, first_wait_seconds=3.0)
    assert sleep.waits == [3.0, 6.0, 12.0]


def test_waits_double_from_half_a_second() -> None:
    _, _, sleep = run([rate_limited()] * 5, retries=4, first_wait_seconds=0.5)
    assert sleep.waits == [0.5, 1.0, 2.0, 4.0]


def test_each_wait_is_the_backoff_factor_times_the_one_before() -> None:
    assert BACKOFF_FACTOR == 2
    _, _, sleep = run([rate_limited()] * 6, retries=5, first_wait_seconds=0.5)
    for before, after in zip(sleep.waits, sleep.waits[1:], strict=False):
        assert after == before * BACKOFF_FACTOR


def test_zero_retries_makes_one_attempt_and_never_sleeps() -> None:
    outcome, synthesizer, sleep = run([rate_limited()], retries=0)
    assert outcome == SynthesisResult(
        audio=None, attempts=1, error=RATE_LIMIT_TEXT
    )
    assert len(synthesizer.texts) == 1
    assert sleep.waits == []


def test_zero_retries_success_is_returned() -> None:
    outcome, _, sleep = run([success()], retries=0)
    assert outcome == SynthesisResult(audio=CLIP, attempts=1, error=None)
    assert sleep.waits == []


def test_one_retry_fails_twice_with_one_sleep() -> None:
    outcome, synthesizer, sleep = run(
        [rate_limited(), rate_limited()], retries=1, first_wait_seconds=2.0
    )
    assert outcome.audio is None
    assert outcome.attempts == 2
    assert len(synthesizer.texts) == 2
    assert sleep.waits == [2.0]


def test_success_on_the_last_allowed_attempt() -> None:
    outcome, _, sleep = run(
        [rate_limited(), rate_limited(), rate_limited(), success()],
        retries=3,
    )
    assert outcome == SynthesisResult(audio=CLIP, attempts=4, error=None)
    assert sleep.waits == [1.0, 2.0, 4.0]


@pytest.mark.parametrize(
    "reason",
    [
        speechsdk.ResultReason.SynthesizingAudio,
        speechsdk.ResultReason.SynthesizingAudioStarted,
        CANCELED,
    ],
    ids=["synthesizing-audio", "audio-started", "canceled"],
)
def test_any_reason_but_completed_is_retried(
    reason: speechsdk.ResultReason,
) -> None:
    outcome, synthesizer, _ = run([FakeResult(reason=reason), success()])
    assert outcome.attempts == 2
    assert outcome.audio == CLIP
    assert len(synthesizer.texts) == 2


def test_audio_on_a_failed_result_is_not_returned() -> None:
    # Only the reason decides success, not the presence of bytes.
    partial = FakeResult(
        reason=speechsdk.ResultReason.SynthesizingAudio, audio_data=CLIP
    )
    outcome, _, _ = run([partial], retries=0)
    assert outcome.audio is None


# ---------------------------------------------------------------------
# Error text
# ---------------------------------------------------------------------


def test_error_text_uses_the_cancellation_details() -> None:
    outcome, _, _ = run([rate_limited()], retries=0)
    assert outcome.error == RATE_LIMIT_TEXT


def test_error_text_names_reason_code_and_details() -> None:
    details = FakeCancellationDetails(
        CANCEL_ERROR,
        speechsdk.CancellationErrorCode.AuthenticationFailure,
        "WebSocket upgrade failed: Authentication error (401)",
    )
    failed = FakeResult(reason=CANCELED, cancellation_details=details)
    outcome, _, _ = run([failed], retries=0)
    assert outcome.error == (
        "Error, AuthenticationFailure: "
        "WebSocket upgrade failed: Authentication error (401)"
    )


def test_error_text_uses_the_reason_name_without_details() -> None:
    failed = FakeResult(reason=speechsdk.ResultReason.SynthesizingAudio)
    outcome, _, _ = run([failed], retries=0)
    assert outcome.error == "SynthesizingAudio"


def test_canceled_result_without_details_uses_the_reason_name() -> None:
    outcome, _, _ = run([FakeResult(reason=CANCELED)], retries=0)
    assert outcome.error == "Canceled"


def test_error_text_with_empty_service_details() -> None:
    details = FakeCancellationDetails(CANCEL_ERROR, SERVICE_TIMEOUT, "")
    failed = FakeResult(reason=CANCELED, cancellation_details=details)
    outcome, _, _ = run([failed], retries=0)
    assert outcome.error == "Error, ServiceTimeout"


def test_error_text_with_none_service_details() -> None:
    # The SDK returns None for a null pointer (Task 83).
    details = FakeCancellationDetails(
        CANCEL_ERROR,
        SERVICE_TIMEOUT,
        None,  # type: ignore[arg-type]
    )
    failed = FakeResult(reason=CANCELED, cancellation_details=details)
    outcome, _, _ = run([failed], retries=0)
    assert outcome.error == "Error, ServiceTimeout"


def test_error_text_with_whitespace_only_service_details() -> None:
    details = FakeCancellationDetails(CANCEL_ERROR, SERVICE_TIMEOUT, " \t\n")
    failed = FakeResult(reason=CANCELED, cancellation_details=details)
    outcome, _, _ = run([failed], retries=0)
    assert outcome.error == "Error, ServiceTimeout"


def test_error_text_trims_whitespace_around_the_service_details() -> None:
    details = FakeCancellationDetails(
        CANCEL_ERROR, SERVICE_TIMEOUT, "  timeout\n"
    )
    failed = FakeResult(reason=CANCELED, cancellation_details=details)
    outcome, _, _ = run([failed], retries=0)
    assert outcome.error == "Error, ServiceTimeout: timeout"


def test_error_is_from_the_last_attempt_not_the_first() -> None:
    outcome, _, _ = run([timed_out(), rate_limited()], retries=1)
    assert outcome.error == RATE_LIMIT_TEXT


def test_success_after_a_failure_has_no_error() -> None:
    outcome, _, _ = run([timed_out(), success()])
    assert outcome.error is None


# ---------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------


def test_value_error_from_the_sdk_propagates() -> None:
    error = ValueError("unknown enum value")
    with pytest.raises(ValueError) as raised:
        run([error])
    assert raised.value is error


def test_value_error_is_not_retried() -> None:
    synthesizer = FakeSynthesizer([ValueError("unknown"), success()])
    sleep = FakeSleep()
    with pytest.raises(ValueError):
        synthesize(
            synthesizer,  # type: ignore[arg-type]
            TEXT,
            3,
            1.0,
            sleep,
        )
    assert len(synthesizer.texts) == 1
    assert sleep.waits == []


def test_value_error_on_a_retry_propagates_without_more_calls() -> None:
    error = ValueError("unknown enum value on retry")
    synthesizer = FakeSynthesizer([rate_limited(), error, success()])
    sleep = FakeSleep()
    with pytest.raises(ValueError):
        synthesize(
            synthesizer,  # type: ignore[arg-type]
            TEXT,
            3,
            1.0,
            sleep,
        )
    assert len(synthesizer.texts) == 2
    assert sleep.waits == [1.0]


def test_value_error_from_speak_text_async_itself_propagates() -> None:
    class BrokenSynthesizer:
        def speak_text_async(self, text: str) -> FakeFuture:
            raise ValueError("bad handle")

    with pytest.raises(ValueError, match="bad handle"):
        synthesize(
            BrokenSynthesizer(),  # type: ignore[arg-type]
            TEXT,
            3,
            1.0,
            FakeSleep(),
        )


def test_exception_from_sleep_propagates() -> None:
    def broken_sleep(seconds: float) -> None:
        raise KeyboardInterrupt

    synthesizer = FakeSynthesizer([rate_limited(), success()])
    with pytest.raises(KeyboardInterrupt):
        synthesize(
            synthesizer,  # type: ignore[arg-type]
            TEXT,
            3,
            1.0,
            broken_sleep,
        )


# ---------------------------------------------------------------------
# RuntimeError from the SDK counts as a failed attempt
# ---------------------------------------------------------------------

SDK_MESSAGE = "Exception with error code: SPXERR_RUNTIME_ERROR"


class RaisingOnceSynthesizer:
    """Raises from speak_text_async itself on the first call only."""

    def __init__(self, error: Exception, then: FakeResult) -> None:
        self.error = error
        self.then = then
        self.texts: list[str] = []

    def speak_text_async(self, text: str) -> FakeFuture:
        self.texts.append(text)
        if len(self.texts) == 1:
            raise self.error
        return FakeFuture(self.then)


def test_runtime_error_from_get_then_success() -> None:
    outcome, synthesizer, sleep = run(
        [RuntimeError(SDK_MESSAGE), success()], first_wait_seconds=1.5
    )
    assert outcome == SynthesisResult(audio=CLIP, attempts=2, error=None)
    assert sleep.waits == [1.5]
    assert synthesizer.texts == [TEXT, TEXT]


def test_runtime_error_from_speak_text_async_then_success() -> None:
    synthesizer = RaisingOnceSynthesizer(RuntimeError(SDK_MESSAGE), success())
    sleep = FakeSleep()
    outcome = synthesize(
        synthesizer,  # type: ignore[arg-type]
        TEXT,
        3,
        1.5,
        sleep,
    )
    assert outcome == SynthesisResult(audio=CLIP, attempts=2, error=None)
    assert sleep.waits == [1.5]
    assert synthesizer.texts == [TEXT, TEXT]


def test_runtime_error_on_every_attempt() -> None:
    outcome, synthesizer, sleep = run(
        [RuntimeError(SDK_MESSAGE)] * 4, retries=3, first_wait_seconds=1.0
    )
    assert outcome == SynthesisResult(
        audio=None, attempts=4, error=f"RuntimeError: {SDK_MESSAGE}"
    )
    assert len(synthesizer.texts) == 4
    # Three sleeps, before retries 1, 2 and 3; none after the last.
    assert sleep.waits == [1.0, 2.0, 4.0]


def test_runtime_error_with_zero_retries_makes_one_attempt() -> None:
    outcome, synthesizer, sleep = run([RuntimeError(SDK_MESSAGE)], retries=0)
    assert outcome == SynthesisResult(
        audio=None, attempts=1, error=f"RuntimeError: {SDK_MESSAGE}"
    )
    assert len(synthesizer.texts) == 1
    assert sleep.waits == []


def test_runtime_error_text_trims_the_message() -> None:
    error = RuntimeError(f"  {SDK_MESSAGE}\n")
    outcome, _, _ = run([error], retries=0)
    assert outcome.error == f"RuntimeError: {SDK_MESSAGE}"


@pytest.mark.parametrize(
    "message", ["", " \t\n"], ids=["empty", "whitespace-only"]
)
def test_runtime_error_without_a_message_gives_the_label(
    message: str,
) -> None:
    outcome, _, _ = run([RuntimeError(message)], retries=0)
    assert outcome.error == "RuntimeError"


def test_runtime_error_with_a_numeric_code() -> None:
    # interop.py:56 raises RuntimeError(hr) when no message exists.
    outcome, _, _ = run([RuntimeError(21)], retries=0)
    assert outcome.error == "RuntimeError: 21"


def test_runtime_error_then_canceled_then_success() -> None:
    outcome, synthesizer, sleep = run(
        [RuntimeError(SDK_MESSAGE), rate_limited(), success()]
    )
    assert outcome == SynthesisResult(audio=CLIP, attempts=3, error=None)
    assert len(synthesizer.texts) == 3
    assert sleep.waits == [1.0, 2.0]


# ---------------------------------------------------------------------
# SynthesisResult
# ---------------------------------------------------------------------


def test_synthesis_result_is_frozen() -> None:
    outcome = SynthesisResult(audio=CLIP, attempts=1, error=None)
    with pytest.raises(FrozenInstanceError):
        outcome.attempts = 2  # type: ignore[misc]


# ---------------------------------------------------------------------
# make_synthesizer
# ---------------------------------------------------------------------


def test_output_format_is_24khz_160kbps_mono_mp3() -> None:
    assert OUTPUT_FORMAT is (
        speechsdk.SpeechSynthesisOutputFormat.Audio24Khz160KBitRateMonoMp3
    )


def test_make_synthesizer_returns_a_speech_synthesizer() -> None:
    # Building the object makes no network call; only speaking does.
    synthesizer = make_synthesizer(DUMMY_KEY, DUMMY_ENDPOINT, VOICE)
    assert isinstance(synthesizer, speechsdk.SpeechSynthesizer)


def property_of(
    synthesizer: speechsdk.SpeechSynthesizer, property_id: speechsdk.PropertyId
) -> str:
    return synthesizer.properties.get_property(property_id)


def test_make_synthesizer_uses_the_key_and_endpoint() -> None:
    synthesizer = make_synthesizer(DUMMY_KEY, DUMMY_ENDPOINT, VOICE)
    key_id = speechsdk.PropertyId.SpeechServiceConnection_Key
    endpoint_id = speechsdk.PropertyId.SpeechServiceConnection_Endpoint
    assert property_of(synthesizer, key_id) == DUMMY_KEY
    assert property_of(synthesizer, endpoint_id) == DUMMY_ENDPOINT


def test_make_synthesizer_uses_the_voice() -> None:
    synthesizer = make_synthesizer(DUMMY_KEY, DUMMY_ENDPOINT, VOICE)
    voice_id = speechsdk.PropertyId.SpeechServiceConnection_SynthVoice
    assert property_of(synthesizer, voice_id) == VOICE


def test_make_synthesizer_passes_another_voice_through() -> None:
    synthesizer = make_synthesizer(
        DUMMY_KEY, DUMMY_ENDPOINT, "ja-JP-KeitaNeural"
    )
    voice_id = speechsdk.PropertyId.SpeechServiceConnection_SynthVoice
    assert property_of(synthesizer, voice_id) == "ja-JP-KeitaNeural"


def test_make_synthesizer_uses_the_mp3_format() -> None:
    synthesizer = make_synthesizer(DUMMY_KEY, DUMMY_ENDPOINT, VOICE)
    format_id = speechsdk.PropertyId.SpeechServiceConnection_SynthOutputFormat
    assert (
        property_of(synthesizer, format_id)
        == "audio-24khz-160kbitrate-mono-mp3"
    )


def test_make_synthesizer_reads_no_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The reference's variable names, and the rebuild's, are set to
    # other values; the parameters must win.
    for name in (
        "SPEECH_KEY",
        "ENDPOINT",
        "AZURE_SPEECH_KEY",
        "AZURE_SPEECH_ENDPOINT",
    ):
        monkeypatch.setenv(name, "from-environment")
    synthesizer = make_synthesizer(DUMMY_KEY, DUMMY_ENDPOINT, VOICE)
    key_id = speechsdk.PropertyId.SpeechServiceConnection_Key
    endpoint_id = speechsdk.PropertyId.SpeechServiceConnection_Endpoint
    assert property_of(synthesizer, key_id) == DUMMY_KEY
    assert property_of(synthesizer, endpoint_id) == DUMMY_ENDPOINT
