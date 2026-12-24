"""Build the summary log and the whole log text (design doc 12.2)."""

from collections import Counter
from collections.abc import Iterable, Sequence
from datetime import datetime
from zoneinfo import ZoneInfo

from .detailed import detailed_log
from .records import RunRecord, SummaryGroup, WordOutcome, WordRecord

SUMMARY_LOG_TITLE = "=== Jido Import Log ==="
DATE_FORMAT = "%Y-%m-%d %I:%M %p"
HEADER_SEPARATOR = " · "

GROUP_INDENT = " " * 4
ENTRY_INDENT = " " * 8

# The groups of created cards, in the order the summary prints them.
CREATED_GROUP_TITLES: tuple[tuple[SummaryGroup, str], ...] = (
    (SummaryGroup.NEEDED_INPUT, "Needed your input"),
    (SummaryGroup.SKIPPED_BY_USER, "Skipped by you"),
    (SummaryGroup.DATA_GAP, "Data gap"),
    (SummaryGroup.HIGHLIGHT_PROBLEM, "Sentence highlight problem"),
    (SummaryGroup.NO_SENTENCE, "No sentence"),
    (SummaryGroup.AUDIO_FAILED, "Audio failed"),
)
NO_MATCH_TITLE = "No match found"
SKIPPED_TITLE = "Skipped"

# A word entered at least this often is listed as a repeat.
LOWEST_REPEAT_COUNT = 2


def run_log(run: RunRecord) -> str:
    """Return the text of the whole log file.

    The summary comes first, then one blank line and the detailed
    log.
    """
    return f"{summary_log(run)}\n{detailed_log(run.words)}"


def summary_log(run: RunRecord) -> str:
    """Return the header lines followed by the summary groups."""
    versions = HEADER_SEPARATOR.join(
        (
            f"Model: {run.model}",
            f"Prompt: {run.prompt_version}",
            f"JMdict: {run.jmdict_version}",
            f"Window: {run.window_days} days",
        )
    )
    header = join_lines(
        (
            SUMMARY_LOG_TITLE,
            f"Deck: {run.deck_name}",
            f"Date: {local_date(run.created_at, run.timezone)}",
            versions,
        )
    )
    return header + summary_groups(run.words)


def summary_groups(words: Sequence[WordRecord]) -> str:
    """Return the lines from "Words processed" down to "Repeats".

    There is no header, because the CLI prints the same text for
    `status` and at the end of an import (design doc 13.1). The
    counts always print; a group prints only when it has entries.
    """
    created = [word for word in words if word.outcome is WordOutcome.CREATED]
    sentence_count = sum(word.has_sentence for word in words)
    complete_count = sum(is_complete(word) for word in created)
    lines = [
        f"Words processed: {len(words)}",
        # One attempt is made per word, so both counts are the same
        # until slice 7 adds the retries.
        f"Sentences: {sentence_count} generated, "
        f"{sentence_count} on first attempt",
        f"Cards created: {len(created)}",
        f"{GROUP_INDENT}Complete: {complete_count}",
    ]
    for group, title in CREATED_GROUP_TITLES:
        lines.extend(created_group_lines(created, group, title))
    lines.append(f"Cards not created: {len(words) - len(created)}")
    lines.extend(no_match_lines(words))
    lines.extend(skipped_lines(words))
    lines.extend(repeats_lines(words))
    return join_lines(lines)


def local_date(created_at: int, timezone: str) -> str:
    """Return the date and time of a UTC timestamp in a timezone."""
    local_time = datetime.fromtimestamp(created_at, ZoneInfo(timezone))
    return local_time.strftime(DATE_FORMAT)


def is_complete(word: WordRecord) -> bool:
    """Return whether no summary group lists a step of the card."""
    return all(step.group is None for step in word.steps)


def created_group_lines(
    created: Iterable[WordRecord], group: SummaryGroup, title: str
) -> list[str]:
    """Return a group of created cards, with one line per step.

    The count is the number of cards, so a card with two steps in the
    group counts once and prints two lines.
    """
    members = [
        word
        for word in created
        if any(step.group is group for step in word.steps)
    ]
    entries = [
        f"{step.mark} {word.word}: {on_one_line(step.summary)}"
        for word in members
        for step in word.steps
        if step.group is group
    ]
    return group_lines(title, len(members), entries)


def no_match_lines(words: Iterable[WordRecord]) -> list[str]:
    """Return the no-match group: bare words, ready to copy."""
    entries = [
        word.word for word in words if word.outcome is WordOutcome.NO_MATCH
    ]
    return group_lines(NO_MATCH_TITLE, len(entries), entries)


def skipped_lines(words: Iterable[WordRecord]) -> list[str]:
    """Return the group of skipped words, each with its reason."""
    entries = [
        f"{word.word} ({on_one_line(word.skip_reason)})"
        for word in words
        if word.outcome is WordOutcome.SKIPPED
    ]
    return group_lines(SKIPPED_TITLE, len(entries), entries)


def group_lines(title: str, count: int, entries: Iterable[str]) -> list[str]:
    """Return the title line and the entries, or nothing at count 0.

    Identical entries come from a repeated word and print once, at
    the first one's place. The count still includes every entry.
    """
    if count == 0:
        return []
    unique_entries = dict.fromkeys(entries)
    return [
        f"{GROUP_INDENT}{title}: {count}",
        *(f"{ENTRY_INDENT}{entry}" for entry in unique_entries),
    ]


def repeats_lines(words: Iterable[WordRecord]) -> list[str]:
    """Return the line that counts repeated words, if there are any."""
    counts = Counter(word.word for word in words)
    repeats = [
        f"{word} ({count})"
        for word, count in counts.items()
        if count >= LOWEST_REPEAT_COUNT
    ]
    if not repeats:
        return []
    return [f"Repeats: {', '.join(repeats)}"]


def on_one_line(text: str) -> str:
    """Return the text with each run of whitespace as one space."""
    return " ".join(text.split())


def join_lines(lines: Iterable[str]) -> str:
    """Return the lines as one text, each ending with a newline."""
    return "".join(f"{line}\n" for line in lines)
