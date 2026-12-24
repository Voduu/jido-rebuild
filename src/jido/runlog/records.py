"""The records the run log is built from (design doc 12, 14.3).

The records are the run log's own and name no other jido type. The
pipeline and the front end fill them from their results; the
docstrings name the source of each field.
"""

from dataclasses import dataclass
from enum import Enum


class SummaryGroup(Enum):
    """The summary group that lists a step (design doc 12.2).

    The mark alone does not give the group: "–" stands for a step the
    user skipped and for a step that does not apply, and only the
    first is listed.
    """

    NEEDED_INPUT = "needed input"
    SKIPPED_BY_USER = "skipped by user"
    DATA_GAP = "data gap"
    HIGHLIGHT_PROBLEM = "highlight problem"
    NO_SENTENCE = "no sentence"
    AUDIO_FAILED = "audio failed"


class WordOutcome(Enum):
    """Whether a word became a card, and if not, why."""

    CREATED = "created"
    NO_MATCH = "no match"
    SKIPPED = "skipped"


@dataclass(frozen=True, slots=True)
class StepRecord:
    """One step of a created card, as the logs show it.

    `name` is the step name, such as "Pitch accent". `mark` is a mark
    of design doc 12.1, and `wording` is the text in parentheses
    after the name, empty when there is none.

    For furigana and pitch, both come from the StepOutcome in
    CardData.furigana_step and CardData.pitch_step. For the sentence
    they come from ParsedReply.problem or the text of the
    anthropic.APIError, and for the two audio steps from
    SynthesisResult.audio and SynthesisResult.error.

    `group` is the summary group that lists the step, or None when
    the summary leaves it out, and `summary` is the text after
    "word: " there. The pipeline sets both.
    """

    name: str
    mark: str
    wording: str = ""
    group: SummaryGroup | None = None
    summary: str = ""


@dataclass(frozen=True, slots=True)
class WordRecord:
    """One word of the run, in the order it was entered.

    `word` is the word as typed. `outcome` comes from
    ResolveResult.status, and `skip_reason` from ResolveResult.stage,
    in words such as "skipped at the sense prompt"; it is empty
    unless the word was skipped. `meaning` is Resolved.meaning, and
    empty when the word was not resolved.

    `steps` holds the steps after the dictionary lookup, in the order
    the log prints them, and is empty unless the card was created.
    `has_sentence` is True when the card holds a sentence, one with a
    highlight problem included.
    """

    word: str
    outcome: WordOutcome
    meaning: str = ""
    skip_reason: str = ""
    steps: tuple[StepRecord, ...] = ()
    has_sentence: bool = False


@dataclass(frozen=True, slots=True)
class RunRecord:
    """One run: the values of the log header, and its words.

    The front end fills it when the log is written. `deck_name` is
    the deck name used for the export. `created_at` is the time of
    the run in UTC Unix seconds; the run log never reads the clock.
    `timezone` (a zoneinfo key), `model` and `window_days` come from
    Settings. `prompt_version` is PROMPT_VERSION, and
    `jmdict_version` is the finished text of format_jmdict_version.
    `words` keeps the input order.
    """

    deck_name: str
    created_at: int
    timezone: str
    model: str
    prompt_version: str
    jmdict_version: str
    window_days: int
    words: tuple[WordRecord, ...]
