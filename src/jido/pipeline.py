"""Generate the parts of a card that need outside services (14.3).

The pipeline wires the packages together, so it may import both the
shared and the Japanese-specific code. This module holds the sentence
step of slice 6a: one attempt per word, with the structural check of
the reply and no vocabulary checker (design doc 6.6, 12.3). It also
holds the two audio steps (design doc 8).
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import anthropic
import azure.cognitiveservices.speech as speechsdk

from .audio.files import write_audio
from .audio.names import (
    clean_sentence,
    expression_audio_name,
    sentence_audio_name,
)
from .audio.synthesis import synthesize
from .db.generation_attempts import AttemptRow
from .resolution.decisions import Resolved
from .runlog.detailed import DONE_MARK, FAILED_MARK, SKIPPED_MARK
from .runlog.records import StepRecord, SummaryGroup
from .sentences.call import generate_reply
from .sentences.prompt import build_user_message
from .sentences.reply import (
    PROBLEM_INVALID_JSON,
    PROBLEM_MISSING_FIELD,
    PROBLEM_NO_SPAN,
    ParsedReply,
    empty_reply,
    first_text,
    parse_reply,
)

SENTENCE_STEP_NAME = "Sentence generation"
EXPRESSION_AUDIO_STEP_NAME = "Expression audio"
SENTENCE_AUDIO_STEP_NAME = "Sentence audio"

# How the summary names a failed audio step.
EXPRESSION_AUDIO_SUMMARY = "expression audio"
SENTENCE_AUDIO_SUMMARY = "sentence audio"

# The log wording of the sentence audio of a card with no sentence.
NO_SENTENCE_WORDING = "no sentence"

# Slice 6a makes one attempt per word (design doc 11.2).
ONLY_ATTEMPT = 1

# The fourth problem code of design doc 11.2. The reply reader has
# the other three; this one means that no reply came back.
PROBLEM_API_ERROR = "api_error"

# How the logs name a problem of the reply (design doc 12.3).
PROBLEM_TEXTS = {
    PROBLEM_INVALID_JSON: "invalid JSON",
    PROBLEM_MISSING_FIELD: "missing field",
    PROBLEM_NO_SPAN: "no colored span",
}


@dataclass(frozen=True, slots=True)
class Deps:
    """What the generation of every card in a run shares.

    `system_prompt` is the finished text of build_system_prompt, with
    the grammar and known-word lists in it. `jmdict_version` is the
    finished text of format_jmdict_version. `clock` returns the
    current time in UTC Unix seconds; tests pass a fixed one.

    `audio_dir` must exist; the audio steps do not create it. The two
    audio numbers are the settings of the same name (design doc 11.7).
    `synthesizer` is the one synthesizer that the workers share.
    """

    client: anthropic.Anthropic
    model: str
    max_tokens: int
    system_prompt: str
    prompt_version: str
    jmdict_version: str
    clock: Callable[[], int]
    audio_dir: Path
    audio_retries: int
    audio_first_wait_seconds: float
    synthesizer: speechsdk.SpeechSynthesizer


@dataclass(frozen=True, slots=True)
class SentenceResult:
    """The outcome of the sentence step of one word.

    `japanese` and `english` are the texts as the model wrote them,
    or both empty when the word has no sentence. `step` is the line
    of the logs, and `attempts` holds one row per call made.
    """

    japanese: str
    english: str
    step: StepRecord
    attempts: tuple[AttemptRow, ...]


@dataclass(frozen=True, slots=True)
class AudioResult:
    """The outcome of one audio step.

    `path` is the file that was written, or None when there is no
    audio. `step` is the line of the logs.
    """

    path: Path | None
    step: StepRecord


def generate_sentence(resolved: Resolved, deps: Deps) -> SentenceResult:
    """Ask the model for a sentence once and return the outcome.

    The prompt and the row use the raw values of Resolved, not the
    HTML-escaped fields of the card. An anthropic.APIError, which is
    what remains after the SDK's own retries, gives a result with no
    sentence. Every other exception propagates.
    """
    user_message = build_user_message(resolved.user_input, resolved.meaning)
    try:
        response = generate_reply(
            deps.client,
            deps.system_prompt,
            user_message,
            deps.model,
            deps.max_tokens,
        )
    except anthropic.APIError as error:
        created_at = deps.clock()
        reply = empty_reply(PROBLEM_API_ERROR)
        step = api_error_step(error)
    else:
        created_at = deps.clock()
        reply = parse_reply(first_text(response))
        step = reply_step(reply.problem)
    return SentenceResult(
        japanese=reply.japanese,
        english=reply.english,
        step=step,
        attempts=(attempt_row(resolved, deps, reply, created_at),),
    )


def reply_step(problem: str | None) -> StepRecord:
    """Return the log step for a reply and its structural problem."""
    if problem is None:
        return StepRecord(SENTENCE_STEP_NAME, DONE_MARK)
    problem_text = PROBLEM_TEXTS[problem]
    if problem == PROBLEM_NO_SPAN:
        # Both sentences are there, so the card keeps them.
        return StepRecord(
            SENTENCE_STEP_NAME,
            FAILED_MARK,
            f"kept attempt {ONLY_ATTEMPT} with a highlight problem: "
            f"{problem_text}",
            SummaryGroup.HIGHLIGHT_PROBLEM,
            problem_text,
        )
    return StepRecord(
        SENTENCE_STEP_NAME,
        FAILED_MARK,
        f"no sentence after {ONLY_ATTEMPT} attempt: {problem_text}",
        SummaryGroup.NO_SENTENCE,
        problem_text,
    )


def api_error_step(error: anthropic.APIError) -> StepRecord:
    """Return the log step for a call that returned no reply."""
    wording = f"API error: {error}"
    return StepRecord(
        SENTENCE_STEP_NAME,
        FAILED_MARK,
        wording,
        SummaryGroup.NO_SENTENCE,
        wording,
    )


def attempt_row(
    resolved: Resolved, deps: Deps, reply: ParsedReply, created_at: int
) -> AttemptRow:
    """Return the generation-log row of the word's one attempt.

    The attempt is always the kept one, and `unknown_words` is None
    because slice 6a has no vocabulary checker (design doc 11.2).
    """
    return AttemptRow(
        word=resolved.user_input,
        reading=resolved.reading,
        meaning=resolved.meaning,
        attempt_number=ONLY_ATTEMPT,
        japanese=reply.japanese,
        english=reply.english,
        unknown_words=None,
        kept=True,
        problem=reply.problem,
        prompt_version=deps.prompt_version,
        model=deps.model,
        jmdict_version=deps.jmdict_version,
        created_at=created_at,
    )


def expression_audio(resolved: Resolved, deps: Deps) -> AudioResult:
    """Make the audio of the Expression (design doc 8).

    The spoken text and the file name use the raw Expression, not the
    HTML-escaped field of the card.
    """
    return make_audio(
        text=resolved.user_input,
        file_name=expression_audio_name(resolved.user_input, resolved.reading),
        step_name=EXPRESSION_AUDIO_STEP_NAME,
        failure_summary=EXPRESSION_AUDIO_SUMMARY,
        deps=deps,
    )


def sentence_audio(japanese: str, deps: Deps) -> AudioResult:
    """Make the audio of the Japanese sentence (design doc 8).

    `japanese` is the sentence as the model wrote it; its tags are
    removed before it is spoken. An empty string means the card has
    no sentence, and then no synthesis call is made.
    """
    if not japanese:
        step = StepRecord(
            SENTENCE_AUDIO_STEP_NAME, SKIPPED_MARK, NO_SENTENCE_WORDING
        )
        return AudioResult(path=None, step=step)
    clean_text = clean_sentence(japanese)
    return make_audio(
        text=clean_text,
        file_name=sentence_audio_name(clean_text),
        step_name=SENTENCE_AUDIO_STEP_NAME,
        failure_summary=SENTENCE_AUDIO_SUMMARY,
        deps=deps,
    )


def make_audio(
    *,
    text: str,
    file_name: str,
    step_name: str,
    failure_summary: str,
    deps: Deps,
) -> AudioResult:
    """Synthesize the text, write the file and return the outcome.

    A failed synthesis gives a failed step and no file, and the card
    is still made. An OSError from writing the file propagates.
    """
    result = synthesize(
        deps.synthesizer,
        text,
        deps.audio_retries,
        deps.audio_first_wait_seconds,
    )
    if result.audio is None:
        step = StepRecord(
            step_name,
            FAILED_MARK,
            result.error,
            SummaryGroup.AUDIO_FAILED,
            failure_summary,
        )
        return AudioResult(path=None, step=step)
    path = write_audio(deps.audio_dir, file_name, result.audio)
    return AudioResult(path=path, step=StepRecord(step_name, DONE_MARK))
