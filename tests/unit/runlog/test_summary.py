"""Tests for the summary log and the whole log (design doc 12.2)."""

from datetime import UTC, datetime

from jido.runlog.records import (
    RunRecord,
    StepRecord,
    SummaryGroup,
    WordOutcome,
    WordRecord,
)
from jido.runlog.summary import run_log, summary_groups

# 09:05 PM on the day before in Los Angeles.
CREATED_AT = int(datetime(2026, 12, 24, 5, 5, tzinfo=UTC).timestamp())

FURIGANA = StepRecord("Furigana", "✓")
PITCH = StepRecord("Pitch accent", "✓")
SENTENCE = StepRecord("Sentence generation", "✓")
EXPRESSION_AUDIO = StepRecord("Expression audio", "✓")
SENTENCE_AUDIO = StepRecord("Sentence audio", "✓")

NOBORU = WordRecord(
    word="登る",
    outcome=WordOutcome.CREATED,
    meaning="to ascend; to go up; to climb",
    steps=(FURIGANA, PITCH, SENTENCE, EXPRESSION_AUDIO, SENTENCE_AUDIO),
    has_sentence=True,
)
TOZANKYAKU = WordRecord(
    word="登山客",
    outcome=WordOutcome.CREATED,
    meaning="mountain climber",
    steps=(
        StepRecord(
            "Furigana",
            "✗",
            "no data found",
            group=SummaryGroup.DATA_GAP,
            summary="furigana (no data found)",
        ),
        PITCH,
        StepRecord(
            "Sentence generation",
            "✗",
            "API error: Connection error.",
            group=SummaryGroup.NO_SENTENCE,
            summary="API error: Connection error.",
        ),
        EXPRESSION_AUDIO,
        StepRecord("Sentence audio", "–", "no sentence"),
    ),
)
MEZASU = WordRecord(
    word="目指す",
    outcome=WordOutcome.CREATED,
    meaning="to aim at; to aim for",
    steps=(
        FURIGANA,
        PITCH,
        StepRecord(
            "Sentence generation",
            "✗",
            "kept attempt 1 with a highlight problem: no colored span",
            group=SummaryGroup.HIGHLIGHT_PROBLEM,
            summary="no colored span",
        ),
        EXPRESSION_AUDIO,
        SENTENCE_AUDIO,
    ),
    has_sentence=True,
)

THREE_WORD_RUN_LOG = """\
=== Jido Import Log ===
Deck: 日本語：単語
Date: 2026-12-23 09:05 PM
Model: claude-sonnet-5-5 · Prompt: v5 · JMdict: 3.6.2 (2026-11-23) \
· Window: 14 days
Words processed: 3
Sentences: 2 generated, 2 on first attempt
Cards created: 3
    Complete: 1
    Data gap: 1
        ✗ 登山客: furigana (no data found)
    Sentence highlight problem: 1
        ✗ 目指す: no colored span
    No sentence: 1
        ✗ 登山客: API error: Connection error.
Cards not created: 0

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


def test_run_log_of_three_words() -> None:
    run = RunRecord(
        deck_name="日本語：単語",
        created_at=CREATED_AT,
        timezone="America/Los_Angeles",
        model="claude-sonnet-5-5",
        prompt_version="v5",
        jmdict_version="3.6.2 (2026-11-23)",
        window_days=14,
        words=(NOBORU, TOZANKYAKU, MEZASU),
    )
    assert run_log(run) == THREE_WORD_RUN_LOG


def test_one_complete_word_prints_no_group() -> None:
    assert summary_groups([NOBORU]) == (
        "Words processed: 1\n"
        "Sentences: 1 generated, 1 on first attempt\n"
        "Cards created: 1\n"
        "    Complete: 1\n"
        "Cards not created: 0\n"
    )


def test_words_without_a_card() -> None:
    words = [
        WordRecord("吉田ルート", WordOutcome.NO_MATCH),
        WordRecord(
            "登山",
            WordOutcome.SKIPPED,
            skip_reason="duplicate, existing card kept",
        ),
    ]
    assert summary_groups(words) == (
        "Words processed: 2\n"
        "Sentences: 0 generated, 0 on first attempt\n"
        "Cards created: 0\n"
        "    Complete: 0\n"
        "Cards not created: 2\n"
        "    No match found: 1\n"
        "        吉田ルート\n"
        "    Skipped: 1\n"
        "        登山 (duplicate, existing card kept)\n"
    )


def test_two_failed_audio_steps_count_as_one_card() -> None:
    word = WordRecord(
        "登る",
        WordOutcome.CREATED,
        meaning="to climb",
        steps=(
            FURIGANA,
            PITCH,
            SENTENCE,
            StepRecord(
                "Expression audio",
                "✗",
                "timed out",
                group=SummaryGroup.AUDIO_FAILED,
                summary="expression audio",
            ),
            StepRecord(
                "Sentence audio",
                "✗",
                "timed out",
                group=SummaryGroup.AUDIO_FAILED,
                summary="sentence audio",
            ),
        ),
        has_sentence=True,
    )
    assert summary_groups([word]) == (
        "Words processed: 1\n"
        "Sentences: 1 generated, 1 on first attempt\n"
        "Cards created: 1\n"
        "    Complete: 0\n"
        "    Audio failed: 1\n"
        "        ✗ 登る: expression audio\n"
        "        ✗ 登る: sentence audio\n"
        "Cards not created: 0\n"
    )


def test_entered_and_skipped_pitch() -> None:
    entered = WordRecord(
        "富士山",
        WordOutcome.CREATED,
        steps=(
            StepRecord(
                "Pitch accent",
                "✎",
                "entered manually",
                group=SummaryGroup.NEEDED_INPUT,
                summary="pitch accent entered manually",
            ),
        ),
        has_sentence=True,
    )
    skipped = WordRecord(
        "山梨県",
        WordOutcome.CREATED,
        steps=(
            StepRecord(
                "Pitch accent",
                "–",
                "no data found, skipped",
                group=SummaryGroup.SKIPPED_BY_USER,
                summary="pitch accent",
            ),
        ),
        has_sentence=True,
    )
    assert summary_groups([entered, skipped]) == (
        "Words processed: 2\n"
        "Sentences: 2 generated, 2 on first attempt\n"
        "Cards created: 2\n"
        "    Complete: 0\n"
        "    Needed your input: 1\n"
        "        ✎ 富士山: pitch accent entered manually\n"
        "    Skipped by you: 1\n"
        "        – 山梨県: pitch accent\n"
        "Cards not created: 0\n"
    )


def test_repeated_word_prints_once_and_counts_twice() -> None:
    words = [
        WordRecord("ご来光", WordOutcome.NO_MATCH),
        WordRecord("ご来光", WordOutcome.NO_MATCH),
    ]
    assert summary_groups(words) == (
        "Words processed: 2\n"
        "Sentences: 0 generated, 0 on first attempt\n"
        "Cards created: 0\n"
        "    Complete: 0\n"
        "Cards not created: 2\n"
        "    No match found: 2\n"
        "        ご来光\n"
        "Repeats: ご来光 (2)\n"
    )


def test_line_breaks_in_group_text_become_single_spaces() -> None:
    words = [
        WordRecord(
            "登山客",
            WordOutcome.CREATED,
            steps=(
                StepRecord(
                    "Sentence generation",
                    "✗",
                    group=SummaryGroup.NO_SENTENCE,
                    summary="API error: first line\nsecond  line",
                ),
            ),
        ),
        WordRecord(
            "登山",
            WordOutcome.SKIPPED,
            skip_reason="duplicate,\nexisting card kept",
        ),
    ]
    assert summary_groups(words) == (
        "Words processed: 2\n"
        "Sentences: 0 generated, 0 on first attempt\n"
        "Cards created: 1\n"
        "    Complete: 0\n"
        "    No sentence: 1\n"
        "        ✗ 登山客: API error: first line second line\n"
        "Cards not created: 1\n"
        "    Skipped: 1\n"
        "        登山 (duplicate, existing card kept)\n"
    )
