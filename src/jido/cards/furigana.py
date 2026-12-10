"""Furigana for the Reading field (design doc 7, 5.1 and 12.1).

The furigana data is JmdictFurigana: a JSON array with a row for
each written form and reading. Each row has `text`, `reading` and
`furigana`, a list of parts. A part has a `ruby` (the text it
covers) and, when the ruby holds kanji, an `rt` (the kana written
above it). A part without `rt` is plain kana.

The lookup uses the Expression on the card (the typed form) and the
resolved reading, with no fallback to other written forms (decided
in Draft 15). The Reading field gets the bracket format when a row
is found and the plain reading otherwise. The bracket format and
the first-row rule come from the reference (jisho.py,
fetch_furigana_data).
"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from types import MappingProxyType

from ..kana import CharacterRange, is_in_ranges

# ---------------------------------------------------------------------
# Data types
# ---------------------------------------------------------------------


class FuriganaFormatError(ValueError):
    """The furigana file does not have the shape described above."""


@dataclass(frozen=True, slots=True)
class FuriganaSegment:
    """One part of a row: its text and, for kanji, its kana.

    `rt` is None for a part of plain kana.
    """

    ruby: str
    rt: str | None


# The segments of one row, in the order they appear in the text.
Segments = tuple[FuriganaSegment, ...]


@dataclass(frozen=True, slots=True)
class DuplicateKey:
    """A text and reading pair found on more than one row.

    Row numbers count from 1, in file order. The first row is the
    one kept, as the reference used the first row that matched.
    """

    text: str
    reading: str
    kept_row: int
    ignored_row: int


@dataclass(frozen=True, slots=True)
class FuriganaIndex:
    """The furigana rows, keyed by text and then by reading.

    `rows_by_text` maps a text to its readings, and each reading to
    its segments. `row_count` is the number of rows in the file,
    duplicates included. The mappings are read-only.
    """

    rows_by_text: Mapping[str, Mapping[str, Segments]]
    row_count: int
    duplicate_keys: tuple[DuplicateKey, ...]

    @property
    def text_count(self) -> int:
        """Return the number of distinct texts."""
        return len(self.rows_by_text)


class FuriganaStatus(Enum):
    """The outcome of a furigana lookup (design doc 7 and 12.1)."""

    # A row matched the Expression and the reading.
    FOUND = "found"
    # The Expression has no kanji, so it needs no furigana.
    NOT_APPLICABLE = "not applicable"
    # The Expression has kanji and the file has no row for it.
    NO_DATA = "no data"
    # The file has rows for the Expression, none with the reading.
    MISMATCHED_READING = "mismatched reading"


@dataclass(frozen=True, slots=True)
class FuriganaResult:
    """A lookup's status and, for FOUND only, the segments.

    `segments` is empty for every status except FOUND.
    """

    status: FuriganaStatus
    segments: Segments = ()


@dataclass(frozen=True, slots=True)
class StepOutcome:
    """How the furigana step shows in the summary and the log.

    `mark` is a mark from design doc 12.1. `wording` is the text the
    log puts after the step name; it is empty for FOUND, as in the
    reference, whose log showed a bare "✓ Furigana".
    """

    mark: str
    wording: str


# ---------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------

# A byte order mark at the start of the file is accepted.
FILE_ENCODING = "utf-8-sig"

TEXT_KEY = "text"
READING_KEY = "reading"
FURIGANA_KEY = "furigana"
RUBY_KEY = "ruby"
RT_KEY = "rt"

# Rows and parts are numbered from 1 in error messages and in
# DuplicateKey, so they match a person's counting.
FIRST_NUMBER = 1


def load_furigana(path: Path) -> FuriganaIndex:
    """Read a JmdictFurigana file and return its index.

    Raises FuriganaFormatError when the file is not valid JSON, is
    not a JSON array, or holds a row that is not an object, lacks a
    field, or has a field of the wrong type. The message names the
    row number (from 1). Raises OSError when the file cannot be read.
    """
    with path.open(encoding=FILE_ENCODING) as furigana_file:
        try:
            raw_rows = json.load(furigana_file)
        except json.JSONDecodeError as error:
            message = f"{path}: not valid JSON: {error}"
            raise FuriganaFormatError(message) from error
    if not isinstance(raw_rows, list):
        found = type(raw_rows).__name__
        message = f"{path}: expected a JSON array of rows, found {found}"
        raise FuriganaFormatError(message)
    return build_index(path, raw_rows)


def build_index(path: Path, raw_rows: Sequence[object]) -> FuriganaIndex:
    """Return the index of the rows, checking each one.

    When a text and reading pair occurs twice, the first row is kept
    and the pair is recorded in `duplicate_keys`.
    """
    rows_by_text: dict[str, dict[str, Segments]] = {}
    # The row number that supplied each kept pair, for the report.
    kept_rows: dict[tuple[str, str], int] = {}
    duplicates: list[DuplicateKey] = []
    for row_number, raw_row in enumerate(raw_rows, start=FIRST_NUMBER):
        text, reading, segments = parse_row(path, row_number, raw_row)
        readings = rows_by_text.setdefault(text, {})
        if reading in readings:
            kept_row = kept_rows[(text, reading)]
            duplicates.append(
                DuplicateKey(text, reading, kept_row, row_number)
            )
            continue
        readings[reading] = segments
        kept_rows[(text, reading)] = row_number
    read_only = {
        text: MappingProxyType(readings)
        for text, readings in rows_by_text.items()
    }
    return FuriganaIndex(
        rows_by_text=MappingProxyType(read_only),
        row_count=len(raw_rows),
        duplicate_keys=tuple(duplicates),
    )


def parse_row(
    path: Path, row_number: int, raw_row: object
) -> tuple[str, str, Segments]:
    """Return the text, reading and segments of one row."""
    place = f"{path}: row {row_number}"
    if not isinstance(raw_row, dict):
        found = type(raw_row).__name__
        message = f"{place}: expected an object, found {found}"
        raise FuriganaFormatError(message)
    text = required_string(place, raw_row, TEXT_KEY)
    reading = required_string(place, raw_row, READING_KEY)
    raw_parts = required_field(place, raw_row, FURIGANA_KEY)
    if not isinstance(raw_parts, list):
        raise wrong_type_error(place, FURIGANA_KEY, "a list", raw_parts)
    segments = tuple(
        parse_part(f"{place}, part {part_number}", raw_part)
        for part_number, raw_part in enumerate(raw_parts, start=FIRST_NUMBER)
    )
    return text, reading, segments


def parse_part(place: str, raw_part: object) -> FuriganaSegment:
    """Return one part of a row as a segment."""
    if not isinstance(raw_part, dict):
        found = type(raw_part).__name__
        message = f"{place}: expected an object, found {found}"
        raise FuriganaFormatError(message)
    ruby = required_string(place, raw_part, RUBY_KEY)
    # rt is optional: a part without it is plain kana.
    if RT_KEY not in raw_part:
        return FuriganaSegment(ruby=ruby, rt=None)
    rt = raw_part[RT_KEY]
    if not isinstance(rt, str):
        raise wrong_type_error(place, RT_KEY, "a string", rt)
    return FuriganaSegment(ruby=ruby, rt=rt)


def required_field(place: str, raw: dict[str, object], key: str) -> object:
    """Return a field that must be present."""
    if key not in raw:
        message = f"{place}: missing field {key!r}"
        raise FuriganaFormatError(message)
    return raw[key]


def required_string(place: str, raw: dict[str, object], key: str) -> str:
    """Return a field that must be present and a string."""
    value = required_field(place, raw, key)
    if not isinstance(value, str):
        raise wrong_type_error(place, key, "a string", value)
    return value


def wrong_type_error(
    place: str, key: str, expected: str, value: object
) -> FuriganaFormatError:
    """Return the error for a field of the wrong type."""
    found = type(value).__name__
    message = f"{place}: field {key!r} must be {expected}, found {found}"
    return FuriganaFormatError(message)


# ---------------------------------------------------------------------
# Kanji test
# ---------------------------------------------------------------------

# The characters that count as kanji when deciding whether an
# Expression needs furigana. kana.py has no kanji test, so this one
# is new. It covers the CJK ideograph blocks and the iteration mark
# 々, which repeats the kanji before it (人々). 〆, 〇 and 〃 are not
# counted.
KANJI_RANGES: tuple[CharacterRange, ...] = (
    # The kanji iteration mark 々 (U+3005).
    ("々", "々"),
    # CJK Unified Ideographs Extension A.
    ("㐀", "䶿"),
    # CJK Unified Ideographs.
    ("一", "鿿"),
    # CJK Compatibility Ideographs.
    ("豈", "﫿"),
    # Extensions B to F and the Compatibility Ideographs Supplement
    # (plane 2), then Extensions G and H (plane 3).
    ("\U00020000", "\U0002fa1f"),
    ("\U00030000", "\U000323af"),
)


def is_kanji(character: str) -> bool:
    """Return True when one character counts as a kanji.

    A string that is not exactly one character returns False.
    """
    return is_in_ranges(character, KANJI_RANGES)


def contains_kanji(text: str) -> bool:
    """Return True when a character of the text counts as a kanji."""
    return any(is_kanji(character) for character in text)


# ---------------------------------------------------------------------
# Lookup
# ---------------------------------------------------------------------


def lookup_furigana(
    index: FuriganaIndex, expression: str, reading: str
) -> FuriganaResult:
    """Return the furigana for the Expression and its reading.

    The Expression is the typed form on the card and the reading is
    the resolved one; both must match a row exactly. An Expression
    without kanji is NOT_APPLICABLE whatever the file holds, since
    the rule depends on the Expression (design doc 7).
    """
    if not contains_kanji(expression):
        return FuriganaResult(FuriganaStatus.NOT_APPLICABLE)
    readings = index.rows_by_text.get(expression)
    if readings is None:
        return FuriganaResult(FuriganaStatus.NO_DATA)
    segments = readings.get(reading)
    if segments is None:
        return FuriganaResult(FuriganaStatus.MISMATCHED_READING)
    return FuriganaResult(FuriganaStatus.FOUND, segments)


# ---------------------------------------------------------------------
# The Reading field
# ---------------------------------------------------------------------

OPEN_BRACKET = "["
CLOSE_BRACKET = "]"
SEGMENT_SEPARATOR = " "


def reading_field(reading: str, result: FuriganaResult) -> str:
    """Return the text of the Reading field.

    For FOUND the segments are written in bracket format; every
    other status gives the reading as it was passed in.
    """
    if result.status is not FuriganaStatus.FOUND:
        return reading
    return bracket_format(result.segments)


def bracket_format(segments: Sequence[FuriganaSegment]) -> str:
    """Return the segments in the reference's bracket format.

    A segment with `rt` is written `ruby[rt]`, and a kana segment
    as its ruby. A space goes before a bracketed segment unless the
    text so far is empty or ends with a bracket, so 食[た]べる and
    漢[かん]字[じ] have no space and お 風呂[ふろ] has one. The
    space keeps the kana from being read as part of the base.
    """
    field = ""
    for segment in segments:
        if segment.rt is None:
            field += segment.ruby
            continue
        if field and not field.endswith(CLOSE_BRACKET):
            field += SEGMENT_SEPARATOR
        field += segment.ruby + OPEN_BRACKET + segment.rt + CLOSE_BRACKET
    return field


# ---------------------------------------------------------------------
# Step status for the summary and the log (design doc 12.1)
# ---------------------------------------------------------------------

DONE_MARK = "✓"
NOT_APPLICABLE_MARK = "–"
FAILED_MARK = "✗"

STEP_OUTCOMES: Mapping[FuriganaStatus, StepOutcome] = MappingProxyType(
    {
        FuriganaStatus.FOUND: StepOutcome(DONE_MARK, ""),
        FuriganaStatus.NOT_APPLICABLE: StepOutcome(
            NOT_APPLICABLE_MARK, "not applicable"
        ),
        FuriganaStatus.NO_DATA: StepOutcome(FAILED_MARK, "no data found"),
        FuriganaStatus.MISMATCHED_READING: StepOutcome(
            FAILED_MARK, "mismatched reading"
        ),
    }
)


def step_outcome(status: FuriganaStatus) -> StepOutcome:
    """Return the step mark and log wording for a status."""
    return STEP_OUTCOMES[status]
