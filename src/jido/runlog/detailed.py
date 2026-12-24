"""Build the detailed log: one block per word (design doc 12.3)."""

from collections.abc import Sequence

from .records import WordOutcome, WordRecord

DETAILED_LOG_TITLE = "=== Detailed Log ==="
# The words are numbered from 1, as a person counts them.
FIRST_WORD_NUMBER = 1
# Every line of a block below its first line.
INDENT = "    "

LOOKUP_STEP_NAME = "Dictionary lookup"
NO_MATCH_WORDING = "no match found"
REMAINING_STEPS_LINE = "Remaining steps not run"

# The marks of the lookup line (design doc 12.1). The marks of the
# other steps come with their records.
DONE_MARK = "✓"
SKIPPED_MARK = "–"
FAILED_MARK = "✗"


def detailed_log(words: Sequence[WordRecord]) -> str:
    """Return the title and one block per word, in the given order.

    Every line ends with a newline, the last one included.
    """
    lines = [DETAILED_LOG_TITLE]
    for number, word in enumerate(words, start=FIRST_WORD_NUMBER):
        lines.append(heading(number, word))
        lines.extend(INDENT + line for line in block_lines(word))
    return "".join(f"{line}\n" for line in lines)


def heading(number: int, word: WordRecord) -> str:
    """Return "N. word: meaning", or "N. word" without a meaning."""
    if not word.meaning:
        return f"{number}. {word.word}"
    return f"{number}. {word.word}: {word.meaning}"


def block_lines(word: WordRecord) -> list[str]:
    """Return the lines below the heading, not yet indented."""
    if word.outcome is WordOutcome.NO_MATCH:
        return [
            step_line(FAILED_MARK, LOOKUP_STEP_NAME, NO_MATCH_WORDING),
            REMAINING_STEPS_LINE,
        ]
    if word.outcome is WordOutcome.SKIPPED:
        return [
            step_line(SKIPPED_MARK, LOOKUP_STEP_NAME, word.skip_reason),
            REMAINING_STEPS_LINE,
        ]
    return [
        step_line(DONE_MARK, LOOKUP_STEP_NAME, ""),
        *(
            step_line(step.mark, step.name, step.wording)
            for step in word.steps
        ),
    ]


def step_line(mark: str, name: str, wording: str) -> str:
    """Return "mark name (wording)", or "mark name" without a wording.

    An error text can hold line breaks, so every run of whitespace in
    the wording becomes one space and the step stays on one line.
    """
    one_line_wording = " ".join(wording.split())
    if not one_line_wording:
        return f"{mark} {name}"
    return f"{mark} {name} ({one_line_wording})"
