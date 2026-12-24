"""Fakes for the Azure speech SDK (design doc 14.6).

A fake synthesizer hands out prepared results that look like the
SDK's: the same attribute names, and reason values from the real
enums. A fake sleep records each wait instead of waiting. No fake
reaches Azure.
"""

from dataclasses import dataclass, field

import azure.cognitiveservices.speech as speechsdk

COMPLETED = speechsdk.ResultReason.SynthesizingAudioCompleted
CANCELED = speechsdk.ResultReason.Canceled
CANCEL_ERROR = speechsdk.CancellationReason.Error
TOO_MANY_REQUESTS = speechsdk.CancellationErrorCode.TooManyRequests
SERVICE_TIMEOUT = speechsdk.CancellationErrorCode.ServiceTimeout

CLIP = b"ID3\x04\x00fake mp3 bytes\xff\xfb"
# The error text synthesize gives for a rate_limited() result.
RATE_LIMIT_TEXT = "Error, TooManyRequests: Too many requests"
# The error text synthesize gives for a timed_out() result.
TIMEOUT_TEXT = "Error, ServiceTimeout: Timeout while synthesizing"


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
    result: FakeResult | Exception

    def get(self) -> FakeResult:
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


@dataclass
class FakeSynthesizer:
    """Returns the prepared results in order, one per call."""

    results: list[FakeResult | Exception]
    texts: list[str] = field(default_factory=list)

    def speak_text_async(self, text: str) -> FakeFuture:
        self.texts.append(text)
        return FakeFuture(self.results[len(self.texts) - 1])


@dataclass(frozen=True)
class SameResultSynthesizer:
    """Returns the same result for every call.

    It keeps no count of the calls, so several threads can share it.
    FakeSynthesizer picks a result by counting, and two threads that
    call at once can both get the same one.
    """

    result: FakeResult

    def speak_text_async(self, text: str) -> FakeFuture:
        return FakeFuture(self.result)


@dataclass
class FakeSleep:
    waits: list[float] = field(default_factory=list)

    def __call__(self, seconds: float) -> None:
        self.waits.append(seconds)


def success(audio: bytes = CLIP) -> FakeResult:
    return FakeResult(reason=COMPLETED, audio_data=audio)


def rate_limited() -> FakeResult:
    # The shape of a 429: a canceled result with TooManyRequests.
    details = FakeCancellationDetails(
        CANCEL_ERROR, TOO_MANY_REQUESTS, "Too many requests"
    )
    return FakeResult(reason=CANCELED, cancellation_details=details)


def timed_out() -> FakeResult:
    details = FakeCancellationDetails(
        CANCEL_ERROR, SERVICE_TIMEOUT, "Timeout while synthesizing"
    )
    return FakeResult(reason=CANCELED, cancellation_details=details)
