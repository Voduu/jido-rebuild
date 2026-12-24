"""Tests for the detailed log (design doc 12.3)."""

from jido.runlog.detailed import detailed_log
from jido.runlog.records import StepRecord, WordOutcome, WordRecord

NOBORU = WordRecord(
    word="登る",
    outcome=WordOutcome.CREATED,
    meaning="to ascend; to go up; to climb",
    steps=(
        StepRecord("Furigana", "✓"),
        StepRecord("Pitch accent", "✓"),
        StepRecord("Sentence generation", "✓"),
        StepRecord("Expression audio", "✓"),
        StepRecord("Sentence audio", "✓"),
    ),
    has_sentence=True,
)
TOZANKYAKU = WordRecord(
    word="登山客",
    outcome=WordOutcome.CREATED,
    meaning="mountain climber",
    steps=(
        StepRecord("Furigana", "✗", "no data found"),
        StepRecord("Pitch accent", "✓"),
        StepRecord("Sentence generation", "✗", "API error: Connection error."),
        StepRecord("Expression audio", "✓"),
        StepRecord("Sentence audio", "–", "no sentence"),
    ),
)
MEZASU = WordRecord(
    word="目指す",
    outcome=WordOutcome.CREATED,
    meaning="to aim at; to aim for",
    steps=(
        StepRecord("Furigana", "✓"),
        StepRecord("Pitch accent", "✓"),
        StepRecord(
            "Sentence generation",
            "✗",
            "kept attempt 1 with a highlight problem: no colored span",
        ),
        StepRecord("Expression audio", "✓"),
        StepRecord("Sentence audio", "✓"),
    ),
    has_sentence=True,
)

THREE_WORD_LOG = """\
=== Detailed Log ===
1. 登る: to ascend; to go up; to climb
    ✓ Dictionary lookup
    ✓ Furigana
    ✓ Pitch accent
    ✓ Sentence generation
    ✓ Expression audio
    ✓ Sentence audio
2. 登山客: mountain climber
    ✓ Dictionary lookup
    ✗ Furigana (no data found)
    ✓ Pitch accent
    ✗ Sentence generation (API error: Connection error.)
    ✓ Expression audio
    – Sentence audio (no sentence)
3. 目指す: to aim at; to aim for
    ✓ Dictionary lookup
    ✓ Furigana
    ✓ Pitch accent
    ✗ Sentence generation (kept attempt 1 with a highlight problem: \
no colored span)
    ✓ Expression audio
    ✓ Sentence audio
"""


def test_three_created_words() -> None:
    assert detailed_log([NOBORU, TOZANKYAKU, MEZASU]) == THREE_WORD_LOG


def test_words_without_a_card() -> None:
    words = [
        WordRecord("吉田ルート", WordOutcome.NO_MATCH),
        WordRecord(
            "登山",
            WordOutcome.SKIPPED,
            skip_reason="duplicate, existing card kept",
        ),
    ]
    assert detailed_log(words) == (
        "=== Detailed Log ===\n"
        "1. 吉田ルート\n"
        "    ✗ Dictionary lookup (no match found)\n"
        "    Remaining steps not run\n"
        "2. 登山\n"
        "    – Dictionary lookup (duplicate, existing card kept)\n"
        "    Remaining steps not run\n"
    )


def test_wording_with_a_line_break_stays_on_one_line() -> None:
    word = WordRecord(
        "登る",
        WordOutcome.CREATED,
        meaning="to climb",
        steps=(StepRecord("Expression audio", "✗", "a\n  b"),),
    )
    assert detailed_log([word]) == (
        "=== Detailed Log ===\n"
        "1. 登る: to climb\n"
        "    ✓ Dictionary lookup\n"
        "    ✗ Expression audio (a b)\n"
    )
