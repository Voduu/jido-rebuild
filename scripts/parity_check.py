r"""Run the deck's expressions through the lookup chain (design 14.4).

A one-time developer script. It reads an Anki "Notes in Plain Text"
export of the main vocab deck (with HTML, media references, note type
and deck included), runs every expression through the real lookup
chain (find_word_matches) against the full JMdict file, and reports:

- the lookup check: whether a match returns, and from which step;
- the reading check (vocab note types): whether the card's reading
  is one the chain offers;
- the meaning check (Jido-made vocab notes): whether the card's
  Meaning is made of JMdict senses of any match the chain returns,
  parsed by the duplicate check's own parser. The card's reading
  plays no part; reading problems have their own report lines.

The card's Reading field is turned into plain kana by a small helper
in this script (furigana_to_kana). Slice 2 replaces it with the real
reading conversion (design doc 6.5).

The script changes nothing. It prints a summary and writes the full
lists to parity_report.txt in the data folder ($JIDO_DATA_DIR, with
./data as the development default). The export and the report are
personal data and stay out of git (data/ is ignored).

Usage:
    python scripts/parity_check.py
    python scripts/parity_check.py EXPORT_FILE DICTIONARY_FILE
"""

import argparse
import csv
import html
import io
import os
import re
import resource
import sys
import time
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from jido.kana import katakana_to_hiragana
from jido.lookup.chain import find_word_matches
from jido.lookup.index import LookupIndexes, build_indexes
from jido.lookup.jmdict import load_jmdict
from jido.lookup.matching import Match, MatchType, readings_for
from jido.lookup.readings import offered_readings
from jido.resolution.decisions import GLOSS_SEPARATOR
from jido.resolution.duplicates import (
    ExistingNote,
    senses_in_meaning,
    stored_meaning,
)

# ---------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------

DATA_DIR_VARIABLE = "JIDO_DATA_DIR"
DEFAULT_DATA_DIR = Path("data")
DICTIONARY_FILE_NAME = "jmdict-eng-3.6.2.json"
REPORT_FILE_NAME = "parity_report.txt"

# An Anki plain-text export starts with header lines like this one.
EXPORT_FIRST_LINE_PREFIX = "#separator:"

# ---------------------------------------------------------------------
# The export format
# ---------------------------------------------------------------------

HEADER_PREFIX = "#"
HEADER_KEY_SEPARATOR = ":"

# Header keys Anki writes, and the names it uses for separators.
SEPARATOR_KEY = "separator"
HTML_KEY = "html"
NOTETYPE_COLUMN_KEY = "notetype column"
DECK_COLUMN_KEY = "deck column"
GUID_COLUMN_KEY = "guid column"
TAGS_COLUMN_KEY = "tags column"
SEPARATOR_NAMES = {
    "tab": "\t",
    "comma": ",",
    "semicolon": ";",
    "space": " ",
    "pipe": "|",
    "colon": ":",
}
HTML_TRUE = "true"

# Anki counts columns from 1.
FIRST_COLUMN = 1
# File lines count from 1, as an editor shows them.
FIRST_LINE = 1

# The two vocab note types (design doc 5.1 and 6.5) and the export
# columns this script reads, confirmed against the export on
# 2026-12-09. Columns 3 to 11 are Expression, Meaning, Reading,
# Sentence, Sentence Meaning, Pitch Accent, Pitch Type, Audio and
# Sentence Audio in both. Column 12 is Notes in Jido Model and the
# extra Screenshot field in Japanese Vocab, whose Notes is column 13.
# Card 2 is a card template, not a field, so it has no column.
EXPRESSION = "Expression"
MEANING = "Meaning"
READING = "Reading"
AUDIO = "Audio"
VOCAB_FIELD_COLUMNS: dict[str, dict[str, int]] = {
    "Jido Model": {EXPRESSION: 3, MEANING: 4, READING: 5, AUDIO: 10},
    "Japanese Vocab": {EXPRESSION: 3, MEANING: 4, READING: 5, AUDIO: 10},
}

# The export layout those column numbers assume, checked before any
# note is read (check_layout). Anki pads every row to the same width,
# and the tags are the last column.
EXPECTED_NOTETYPE_COLUMN = 1
EXPECTED_DECK_COLUMN = 2
EXPECTED_COLUMN_COUNT = 14
EXPECTED_TAGS_COLUMN = EXPECTED_COLUMN_COUNT

# Notes made by Jido have expression audio with this name prefix.
JIDO_AUDIO_PREFIX = "[sound:jido-"

# ---------------------------------------------------------------------
# Text cleanup
# ---------------------------------------------------------------------

HTML_TAG = re.compile(r"<[^>]*>")
HTML_ENTITY = re.compile(r"&(?:#[0-9]+|#[xX][0-9a-fA-F]+|[A-Za-z0-9]+);")
FURIGANA_BRACKETS = re.compile(r"\[[^\]]*\]")
NON_BREAKING_SPACE = " "
BRACKET_CHARACTERS = ("[", "]")

# A run of characters that are not kana, space or a bracket, followed
# by a bracket: the kanji a furigana bracket reads. The kana block
# U+3040 to U+30FF includes ー and the katakana middle dot.
KANJI_RUN_WITH_FURIGANA = re.compile(r"[^\s\[\]぀-ヿ]+\[([^\]]*)\]")
WHITESPACE = re.compile(r"\s+")

# ---------------------------------------------------------------------
# Report sizes
# ---------------------------------------------------------------------

MARKUP_SAMPLE_LIMIT = 20
SUMMARY_SAMPLE_LIMIT = 10
SENSES_SHOWN_PER_MATCH = 3
KIBIBYTES_PER_MEBIBYTE = 1024

# The duplicate check's note needs an Anki note id. The export has
# none, and the parser never reads it.
PLACEHOLDER_NOTE_ID = 0


class ExportFormatError(ValueError):
    """The export does not have the shape this script needs."""


class SetupError(Exception):
    """A file or folder the run needs is missing or unusable."""


# ---------------------------------------------------------------------
# Reading the export
# ---------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ExportHeader:
    """The `#` header lines of an export.

    Column numbers count from 1. A column the header does not name is
    None, except the note type column, which is required.
    """

    separator: str
    html: bool
    notetype_column: int
    deck_column: int | None
    guid_column: int | None
    tags_column: int | None

    def metadata_columns(self) -> set[int]:
        """Return the columns that hold no field."""
        columns = {
            self.notetype_column,
            self.deck_column,
            self.guid_column,
            self.tags_column,
        }
        columns.discard(None)
        return columns


@dataclass(frozen=True, slots=True)
class ExportNote:
    """One row of the export.

    `columns` holds every column of the row, so `columns[0]` is
    column 1. `line_number` is the line of the file the row starts
    on, counted from 1 with the header lines included.
    """

    columns: tuple[str, ...]
    header: ExportHeader
    line_number: int

    def column(self, number: int) -> str:
        """Return a column by number, or "" when the row is shorter."""
        index = number - FIRST_COLUMN
        if index < len(self.columns):
            return self.columns[index]
        return ""

    @property
    def note_type(self) -> str:
        """Return the note type name."""
        return self.column(self.header.notetype_column)

    @property
    def deck(self) -> str:
        """Return the deck name, or "" when the export has none."""
        if self.header.deck_column is None:
            return ""
        return self.column(self.header.deck_column)

    def field_columns(self) -> list[int]:
        """Return the column numbers of the fields, in order."""
        metadata = self.header.metadata_columns()
        last_column = len(self.columns) + FIRST_COLUMN
        return [
            number
            for number in range(FIRST_COLUMN, last_column)
            if number not in metadata
        ]


def parse_header(lines: Sequence[str]) -> ExportHeader:
    """Read the header lines (each starts with `#`).

    Raises ExportFormatError when the separator or the note type
    column is missing, or a column number is not a number.
    """
    values: dict[str, str] = {}
    for line in lines:
        key, _, value = line.removeprefix(HEADER_PREFIX).partition(
            HEADER_KEY_SEPARATOR
        )
        values[key.strip()] = value.strip()
    if SEPARATOR_KEY not in values:
        message = "the export header has no '#separator:' line"
        raise ExportFormatError(message)
    if NOTETYPE_COLUMN_KEY not in values:
        message = (
            "the export header has no notetype column; export again "
            "with 'Include notetype name' ticked"
        )
        raise ExportFormatError(message)
    return ExportHeader(
        separator=separator_character(values[SEPARATOR_KEY]),
        html=values.get(HTML_KEY, "").lower() == HTML_TRUE,
        notetype_column=column_number(values, NOTETYPE_COLUMN_KEY),
        deck_column=optional_column_number(values, DECK_COLUMN_KEY),
        guid_column=optional_column_number(values, GUID_COLUMN_KEY),
        tags_column=optional_column_number(values, TAGS_COLUMN_KEY),
    )


def separator_character(value: str) -> str:
    """Return the separator for a header value such as `tab`.

    Anki writes a name for the usual separators and the character
    itself otherwise.
    """
    if value.lower() in SEPARATOR_NAMES:
        return SEPARATOR_NAMES[value.lower()]
    if len(value) == 1:
        return value
    message = f"unknown separator {value!r} in the export header"
    raise ExportFormatError(message)


def column_number(values: dict[str, str], key: str) -> int:
    """Return a column number from the header values."""
    text = values[key]
    if not text.isdigit() or int(text) < FIRST_COLUMN:
        message = f"the header's {key} is not a column number: {text!r}"
        raise ExportFormatError(message)
    return int(text)


def optional_column_number(values: dict[str, str], key: str) -> int | None:
    """Return a column number, or None when the header lacks it."""
    if key not in values:
        return None
    return column_number(values, key)


def split_header(text: str) -> tuple[list[str], str]:
    """Split the export into its header lines and its body.

    Only the leading `#` lines are header. A line further down that
    starts with `#` can be part of a quoted multi-line field, so it
    stays in the body.
    """
    lines = text.splitlines(keepends=True)
    header_count = 0
    while header_count < len(lines) and lines[header_count].startswith(
        HEADER_PREFIX
    ):
        header_count += 1
    header = [line.rstrip("\r\n") for line in lines[:header_count]]
    return header, "".join(lines[header_count:])


def parse_export(text: str) -> list[ExportNote]:
    """Parse the text of an export into its notes.

    Fields can hold quoted newlines, so the body is read with the
    csv module, never line by line. Empty rows are skipped, but
    they still count as file lines.
    """
    header_lines, body = split_header(text)
    header = parse_header(header_lines)
    reader = csv.reader(io.StringIO(body), delimiter=header.separator)
    notes = []
    # reader.line_num is the number of body lines read so far, so a
    # row starts on the line after the previous row ended.
    lines_before_row = len(header_lines)
    for row in reader:
        first_line = lines_before_row + FIRST_LINE
        lines_before_row = len(header_lines) + reader.line_num
        if any(row):
            notes.append(ExportNote(tuple(row), header, first_line))
    return notes


def find_export_file(data_dir: Path) -> Path:
    """Return the one file in the folder that is an Anki export.

    Raises ExportFormatError when there is none or more than one.
    """
    found = [
        path
        for path in sorted(data_dir.iterdir())
        if path.is_file() and starts_like_export(path)
    ]
    if len(found) != 1:
        names = ", ".join(path.name for path in found) or "none"
        message = (
            f"expected one Anki export in {data_dir}, found {len(found)}"
            f" ({names})"
        )
        raise ExportFormatError(message)
    return found[0]


def starts_like_export(path: Path) -> bool:
    """Return True when the file's first line starts like an export.

    The first bytes are compared in binary, so an audio file or
    another file that is not UTF-8 is no problem. A file that cannot
    be read (for example a backup owned by root) is not the export,
    so it is skipped instead of ending the run.
    """
    try:
        with path.open("rb") as source:
            first_bytes = source.read(len(EXPORT_FIRST_LINE_PREFIX))
    except OSError:
        return False
    return first_bytes == EXPORT_FIRST_LINE_PREFIX.encode("ascii")


# The header columns check_layout compares, in message order.
LAYOUT_COLUMN_NAMES = ("notetype", "deck", "guid", "tags")
EXPECTED_HEADER_LAYOUT = (
    EXPECTED_NOTETYPE_COLUMN,
    EXPECTED_DECK_COLUMN,
    None,
    EXPECTED_TAGS_COLUMN,
)


def check_layout(notes: Sequence[ExportNote]) -> None:
    """Check that the export has the layout this script reads.

    VOCAB_FIELD_COLUMNS holds fixed column numbers, so an export
    with another layout (for example with "Include unique
    identifier" ticked) would be read from the wrong columns. The
    field cleanup expects HTML-escaped fields, so the export must
    also say `#html:true`. Raises ExportFormatError when the header
    columns, the html setting or the width of any row differ from
    the expected layout. An export with no rows has nothing to
    misread.
    """
    if not notes:
        return
    header = notes[0].header
    found = (
        header.notetype_column,
        header.deck_column,
        header.guid_column,
        header.tags_column,
    )
    if found != EXPECTED_HEADER_LAYOUT:
        message = (
            f"{expected_layout_text()}; the file has "
            f"{header_layout_text(found)}"
        )
        raise ExportFormatError(message)
    if not header.html:
        message = (
            "the export header does not say '#html:true'; this script "
            "needs HTML-escaped fields (export again with 'Include "
            "HTML and media references' ticked)"
        )
        raise ExportFormatError(message)
    check_row_widths(notes)


def check_row_widths(notes: Sequence[ExportNote]) -> None:
    """Raise ExportFormatError when a row has another width."""
    wrong = [
        (note.line_number, len(note.columns))
        for note in notes
        if len(note.columns) != EXPECTED_COLUMN_COUNT
    ]
    if not wrong:
        return
    first_line, first_width = wrong[0]
    if len(wrong) == 1:
        counted = "1 row has another number of columns"
    else:
        counted = f"{len(wrong)} rows have another number of columns"
    message = (
        f"{expected_layout_text()}; {counted} "
        f"(the row on line {first_line} of the file has {first_width} "
        "columns)"
    )
    raise ExportFormatError(message)


def expected_layout_text() -> str:
    """Return the start of a layout error: the layout expected."""
    return (
        "the export layout differs from the one this script reads: "
        f"expected {header_layout_text(EXPECTED_HEADER_LAYOUT)}, "
        f"{EXPECTED_COLUMN_COUNT} columns per row (export again as "
        "Notes in Plain Text with HTML, notetype and deck included "
        "and the unique identifier left out)"
    )


def header_layout_text(columns: Sequence[int | None]) -> str:
    """Describe header columns, such as "notetype column 1"."""
    parts = []
    for name, number in zip(LAYOUT_COLUMN_NAMES, columns, strict=True):
        if number is None:
            parts.append(f"no {name} column")
        else:
            parts.append(f"{name} column {number}")
    return ", ".join(parts)


# ---------------------------------------------------------------------
# Field text
# ---------------------------------------------------------------------


def plain_text(raw: str, is_html: bool = True) -> str:
    """Return a field as plain text.

    Tags are removed and entities unescaped (only for an HTML
    export), non-breaking spaces become spaces, and the outer spaces
    are trimmed.
    """
    text = raw
    if is_html:
        text = html.unescape(HTML_TAG.sub("", text))
    return text.replace(NON_BREAKING_SPACE, " ").strip()


def has_markup(raw: str) -> bool:
    """Return True when the raw field holds a tag or an entity."""
    return bool(HTML_TAG.search(raw) or HTML_ENTITY.search(raw))


def has_furigana_brackets(raw: str) -> bool:
    """Return True when the raw field holds a `[...]` bracket."""
    return bool(FURIGANA_BRACKETS.search(raw))


def needs_cleanup(plain: str) -> bool:
    """Return True when the plain expression still has a bracket."""
    return any(character in plain for character in BRACKET_CHARACTERS)


def furigana_to_kana(reading_field: str) -> str:
    """Return a Reading field as plain kana.

    Each kanji run followed by a bracket becomes the bracket's
    contents, kana outside brackets stays, and spaces are removed:
    `食[た]べる` gives たべる and `漢[かん]字[じ]` gives かんじ.
    A placeholder until slice 2 brings the real conversion (6.5).
    """
    plain = plain_text(reading_field)
    kana = KANJI_RUN_WITH_FURIGANA.sub(r"\1", plain)
    return WHITESPACE.sub("", kana)


def is_jido_made(audio_field: str) -> bool:
    """Return True when the Audio field was made by Jido (14.4)."""
    return audio_field.strip().startswith(JIDO_AUDIO_PREFIX)


# ---------------------------------------------------------------------
# The checks
# ---------------------------------------------------------------------


class LookupStatus(Enum):
    """The result of the lookup check for one note."""

    FOUND = "found"
    NO_ENTRY = "no entry"
    NEEDS_CLEANUP = "needs cleanup"
    EMPTY = "empty expression"


class LookupStep(Enum):
    """The step of the chain (design doc 4.2) that found the matches."""

    AS_TYPED = "as typed"
    SUFFIX = "suffix (stem without する/な)"
    KANA_FALLBACK = "kana fallback"
    SUFFIX_KANA_FALLBACK = "kana fallback on the stem"


class ReadingClass(Enum):
    """How the card's reading relates to the matches' readings."""

    EXACT = "exact match with an offered reading"
    KATAKANA_ONLY = "match only after katakana to hiragana"
    HIDDEN_RAW = "match only with a hidden or dropped raw reading"
    NO_MATCH = "no match"
    EMPTY = "no reading on the card"
    NOT_CHECKED = "not checked (no lookup match)"


class MeaningClass(Enum):
    """How the card's Meaning relates to the matches' senses."""

    MATCH = "meaning matches"
    FREE_TEXT = "meaning difference: free text"
    NOT_CHECKED = "not checked (no entry or needs cleanup)"


def lookup_step(plain: str, matches: Sequence[Match]) -> LookupStep:
    """Return the chain step that produced the matches.

    Every match of one call comes from the same step. A suffix step
    gives the stem as typed form, so the typed form differs from the
    input exactly when a suffix was removed (suffix.py).
    """
    first = matches[0]
    suffix_removed = first.typed_form != plain
    is_fallback = first.match_type is MatchType.KANA_FALLBACK
    if is_fallback and suffix_removed:
        return LookupStep.SUFFIX_KANA_FALLBACK
    if is_fallback:
        return LookupStep.KANA_FALLBACK
    if suffix_removed:
        return LookupStep.SUFFIX
    return LookupStep.AS_TYPED


def offered_texts(match: Match) -> list[str]:
    """Return the texts of the readings the chain offers a match."""
    return [form.text for form in offered_readings(match)]


def classify_reading(
    card_reading: str, matches: Sequence[Match]
) -> ReadingClass:
    """Return the reading class of one note.

    A note counts as matching when any match has the reading. The
    classes are tried in order: exact with an offered reading, then
    equal after katakana_to_hiragana on both sides, then exact with
    a raw reading of the typed form (readings_for) that
    offered_readings hides or drops. A reading of the entry that
    does not apply to the typed form (restr limits it to another
    spelling, or kana input typed another reading) is no match.
    """
    if not card_reading:
        return ReadingClass.EMPTY
    if not matches:
        return ReadingClass.NOT_CHECKED
    offered = [text for match in matches for text in offered_texts(match)]
    if card_reading in offered:
        return ReadingClass.EXACT
    card_hiragana = katakana_to_hiragana(card_reading)
    if any(katakana_to_hiragana(text) == card_hiragana for text in offered):
        return ReadingClass.KATAKANA_ONLY
    raw = [form.text for match in matches for form in readings_for(match)]
    if card_reading in raw:
        return ReadingClass.HIDDEN_RAW
    return ReadingClass.NO_MATCH


def meaning_as_stored(
    meaning_field: str, expression: str, reading: str
) -> str:
    """Return the Meaning as the duplicate check reads a deck note.

    The duplicate check's own stored_meaning does the work, so the
    script measures what that check really compares.
    """
    note = ExistingNote(
        note_id=PLACEHOLDER_NOTE_ID,
        expression=expression,
        reading=reading,
        meaning=meaning_field,
        this_run=False,
    )
    return stored_meaning(note)


def classify_meaning(meaning: str, matches: Sequence[Match]) -> MeaningClass:
    """Return the meaning class of one Jido-made note.

    `meaning` is the stored meaning (meaning_as_stored). It matches
    when the duplicate check's parser resolves it to senses of any
    of the matches; the card's reading is not used. The parser is
    given all senses of the entry, as the resolver gives the
    duplicate check. A meaning the parser resolves for no match is
    free text. With no matches (no entry, or an expression that
    needs cleanup) there is nothing to compare, so it is not
    checked.
    """
    if not matches:
        return MeaningClass.NOT_CHECKED
    for match in matches:
        if senses_in_meaning(meaning, match.entry.senses) is not None:
            return MeaningClass.MATCH
    return MeaningClass.FREE_TEXT


def first_sense_texts(match: Match) -> list[str]:
    """Return the full texts of the entry's first senses."""
    senses = match.entry.senses[:SENSES_SHOWN_PER_MATCH]
    return [GLOSS_SEPARATOR.join(sense.glosses) for sense in senses]


# ---------------------------------------------------------------------
# Checking every note
# ---------------------------------------------------------------------


@dataclass(slots=True)
class NoteResult:
    """The results of every check for one note."""

    note_type: str
    deck: str
    raw_expression: str
    expression: str
    lookup: LookupStatus
    step: LookupStep | None = None
    matches: tuple[Match, ...] = ()
    raw_reading: str = ""
    card_reading: str = ""
    reading: ReadingClass | None = None
    jido_made: bool = False
    meaning: str = ""
    meaning_class: MeaningClass | None = None


def check_note(note: ExportNote, indexes: LookupIndexes) -> NoteResult:
    """Run the checks that apply to one note."""
    columns = VOCAB_FIELD_COLUMNS.get(note.note_type)
    if columns is None:
        expression_column = first_field_column(note)
    else:
        expression_column = columns[EXPRESSION]
    raw_expression = note.column(expression_column)
    result = run_lookup(note, raw_expression, indexes)
    if columns is not None:
        check_vocab_fields(note, columns, result)
    return result


def first_field_column(note: ExportNote) -> int:
    """Return the first field column of an old-type note."""
    field_columns = note.field_columns()
    if not field_columns:
        message = f"a {note.note_type!r} row has no field columns"
        raise ExportFormatError(message)
    return field_columns[0]


def run_lookup(
    note: ExportNote, raw_expression: str, indexes: LookupIndexes
) -> NoteResult:
    """Return a result with the lookup check done."""
    expression = plain_text(raw_expression, note.header.html)
    result = NoteResult(
        note_type=note.note_type,
        deck=note.deck,
        raw_expression=raw_expression,
        expression=expression,
        lookup=LookupStatus.NO_ENTRY,
    )
    if not expression:
        result.lookup = LookupStatus.EMPTY
    elif needs_cleanup(expression):
        result.lookup = LookupStatus.NEEDS_CLEANUP
    else:
        result.matches = find_word_matches(expression, indexes)
        if result.matches:
            result.lookup = LookupStatus.FOUND
            result.step = lookup_step(expression, result.matches)
    return result


def check_vocab_fields(
    note: ExportNote, columns: dict[str, int], result: NoteResult
) -> None:
    """Add the reading check, and the meaning check when Jido-made."""
    result.raw_reading = note.column(columns[READING])
    result.card_reading = furigana_to_kana(result.raw_reading)
    result.reading = classify_reading(result.card_reading, result.matches)
    result.jido_made = is_jido_made(note.column(columns[AUDIO]))
    if not result.jido_made:
        return
    result.meaning = meaning_as_stored(
        note.column(columns[MEANING]), result.expression, result.card_reading
    )
    result.meaning_class = classify_meaning(result.meaning, result.matches)


# ---------------------------------------------------------------------
# The report
# ---------------------------------------------------------------------


def count_by(results: Sequence[NoteResult], key: str) -> Counter[str]:
    """Count the results by one attribute, as text."""
    counts: Counter[str] = Counter()
    for result in results:
        value = getattr(result, key)
        counts[value.value if isinstance(value, Enum) else str(value)] += 1
    return counts


def describe_matches(result: NoteResult) -> str:
    """Return the offered readings of every match, for a list line."""
    parts = []
    for match in result.matches:
        readings = "・".join(offered_texts(match)) or "-"
        parts.append(f"{match.entry.id}:{readings}")
    return ", ".join(parts) or "no match"


def note_label(result: NoteResult) -> str:
    """Return the start of a list line for one note."""
    return f"[{result.note_type}] {result.expression!r}"


def no_entry_lines(results: Sequence[NoteResult]) -> list[str]:
    """Return one line per note the chain found nothing for."""
    return [
        note_label(result)
        for result in results
        if result.lookup in (LookupStatus.NO_ENTRY, LookupStatus.EMPTY)
    ]


def cleanup_lines(results: Sequence[NoteResult]) -> list[str]:
    """Return one line per note whose expression needs cleanup."""
    return [
        f"[{result.note_type}] raw {result.raw_expression!r}"
        for result in results
        if result.lookup is LookupStatus.NEEDS_CLEANUP
    ]


def reading_mismatch_lines(results: Sequence[NoteResult]) -> list[str]:
    """Return one line per note whose reading is not exact."""
    flagged = (
        ReadingClass.KATAKANA_ONLY,
        ReadingClass.HIDDEN_RAW,
        ReadingClass.NO_MATCH,
    )
    return [
        f"{note_label(result)} card {result.card_reading!r} "
        f"(raw {result.raw_reading!r}) -> {result.reading.value}; "
        f"chain offers {describe_matches(result)}"
        for result in results
        if result.reading in flagged
    ]


def meaning_difference_lines(results: Sequence[NoteResult]) -> list[str]:
    """Return one item per Jido-made note whose meaning differs.

    Each item is a block of several lines, so a list header that
    counts items counts notes.
    """
    return [
        meaning_difference_block(result)
        for result in results
        if result.meaning_class is MeaningClass.FREE_TEXT
    ]


def meaning_difference_block(result: NoteResult) -> str:
    """Return the lines of one meaning difference, joined."""
    lines = [
        f"{note_label(result)} reading {result.card_reading!r} "
        f"({result.meaning_class.value})",
        f"    card:  {result.meaning!r}",
    ]
    for match in result.matches:
        senses = " | ".join(first_sense_texts(match))
        lines.append(f"    {match.entry.id}: {senses}")
    return "\n".join(lines)


def markup_samples(results: Sequence[NoteResult]) -> list[str]:
    """Return raw expressions that hold tags or entities."""
    return [
        repr(result.raw_expression)
        for result in results
        if has_markup(result.raw_expression)
    ]


def furigana_samples(results: Sequence[NoteResult]) -> list[str]:
    """Return raw expressions that hold furigana brackets."""
    return [
        repr(result.raw_expression)
        for result in results
        if has_furigana_brackets(result.raw_expression)
    ]


def count_lines(title: str, counts: Counter[str]) -> list[str]:
    """Return a titled block of counts, largest first."""
    lines = [title]
    lines.extend(
        f"  {count:6}  {name}" for name, count in counts.most_common()
    )
    return lines


def summary_counts(results: Sequence[NoteResult]) -> list[str]:
    """Return the count blocks of the summary."""
    found = [r for r in results if r.lookup is LookupStatus.FOUND]
    lines = count_lines("Notes per note type", count_by(results, "note_type"))
    lines += count_lines("Notes per deck", count_by(results, "deck"))
    lines += count_lines("Lookup check", count_by(results, "lookup"))
    lines += count_lines("Found, per step", count_by(found, "step"))
    for note_type in VOCAB_FIELD_COLUMNS:
        typed = [r for r in results if r.note_type == note_type]
        lines += count_lines(
            f"Reading check: {note_type}", count_by(typed, "reading")
        )
    jido_made = [r for r in results if r.jido_made]
    lines += count_lines(
        "Jido-made notes per note type", count_by(jido_made, "note_type")
    )
    lines += count_lines(
        "Meaning check (Jido-made)", count_by(jido_made, "meaning_class")
    )
    lines.append(
        "  (not checked is not a meaning difference: the lookup "
        "returned no match to compare with)"
    )
    return lines


def list_sections(
    results: Sequence[NoteResult],
) -> list[tuple[str, list[str]]]:
    """Return the titled lists of the report."""
    return [
        ("No entry", no_entry_lines(results)),
        ("Needs cleanup (bracket left after cleanup)", cleanup_lines(results)),
        ("Reading mismatches", reading_mismatch_lines(results)),
        ("Meaning differences (Jido-made)", meaning_difference_lines(results)),
        ("Expression fields with tags or entities", markup_samples(results)),
        (
            "Expression fields with furigana brackets",
            furigana_samples(results),
        ),
    ]


def section_lines(
    title: str, items: Sequence[str], limit: int | None
) -> list[str]:
    """Return a titled list, cut to `limit` items when one is given.

    One item is one note. An item of several lines (a meaning
    difference) has every line indented.
    """
    shown = items if limit is None else items[:limit]
    lines = [f"{title}: {len(items)}"]
    for item in shown:
        lines.extend(f"  {line}" for line in item.split("\n"))
    if len(shown) < len(items):
        lines.append(f"  ... {len(items) - len(shown)} more in the report")
    return lines


def summary_text(results: Sequence[NoteResult], load_line: str) -> str:
    """Return the printed summary: counts and up to ten samples."""
    lines = [load_line, ""]
    lines += summary_counts(results)
    lines.append(
        "Reading check note: the card's furigana is turned into kana by "
        "this script's helper; slice 2 replaces it with the real "
        "conversion (6.5)."
    )
    for title, items in list_sections(results):
        lines.append("")
        lines += section_lines(title, items, SUMMARY_SAMPLE_LIMIT)
    return "\n".join(lines)


def report_text(results: Sequence[NoteResult], load_line: str) -> str:
    """Return the full report: counts and every list."""
    lines = [load_line, ""]
    lines += summary_counts(results)
    for title, items in list_sections(results):
        lines.append("")
        if title.startswith("Expression fields"):
            lines += section_lines(title, items, MARKUP_SAMPLE_LIMIT)
        else:
            lines += section_lines(title, items, None)
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------
# Running
# ---------------------------------------------------------------------


def data_dir() -> Path:
    """Return the data folder ($JIDO_DATA_DIR, default ./data)."""
    return Path(os.environ.get(DATA_DIR_VARIABLE, DEFAULT_DATA_DIR))


def peak_memory_mebibytes() -> float:
    """Return the process's peak resident memory in MiB (Linux)."""
    peak_kibibytes = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak_kibibytes / KIBIBYTES_PER_MEBIBYTE


def load_indexes(path: Path) -> tuple[LookupIndexes, str]:
    """Load the dictionary, build the indexes, and time both."""
    started = time.perf_counter()
    dictionary = load_jmdict(path)
    indexes = build_indexes(dictionary)
    seconds = time.perf_counter() - started
    line = (
        f"JMdict {dictionary.version} (dictDate {dictionary.dict_date}, "
        f"{len(dictionary.entries)} entries): load and index "
        f"{seconds:.1f} s, peak memory {peak_memory_mebibytes():.0f} MiB"
    )
    return indexes, line


def parse_arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    """Read the optional export and dictionary paths."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("export", nargs="?", type=Path)
    parser.add_argument("dictionary", nargs="?", type=Path)
    return parser.parse_args(argv)


def prepare_run(
    arguments: argparse.Namespace, folder: Path
) -> tuple[list[ExportNote], Path, Path]:
    """Check every input before the slow dictionary load.

    Returns the notes, the dictionary path and the report path.
    Raises SetupError or ExportFormatError on a setup mistake.
    """
    check_data_folder(folder)
    export_path = arguments.export or find_export_file(folder)
    notes = parse_export(read_export(export_path))
    check_layout(notes)
    dictionary_path = arguments.dictionary or folder / DICTIONARY_FILE_NAME
    if not dictionary_path.is_file():
        message = f"the dictionary file {dictionary_path} does not exist"
        raise SetupError(message)
    return notes, dictionary_path, folder / REPORT_FILE_NAME


def check_data_folder(folder: Path) -> None:
    """Check that the data folder exists and takes the report."""
    if not folder.is_dir():
        message = (
            f"the data folder {folder} does not exist or is not a "
            f"folder (set {DATA_DIR_VARIABLE} or create it)"
        )
        raise SetupError(message)
    if not os.access(folder, os.W_OK | os.X_OK):
        message = f"cannot write the report to the data folder {folder}"
        raise SetupError(message)


def read_export(path: Path) -> str:
    """Return the export's text, read as UTF-8."""
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        message = f"the export {path} is not UTF-8 text ({error.reason})"
        raise SetupError(message) from error
    except OSError as error:
        message = f"cannot read the export {path}: {error.strerror}"
        raise SetupError(message) from error


def write_report(path: Path, text: str) -> None:
    """Write the full report."""
    try:
        path.write_text(text, encoding="utf-8")
    except OSError as error:
        message = f"cannot write the report {path}: {error.strerror}"
        raise SetupError(message) from error


def main(argv: Sequence[str] | None = None) -> int:
    """Run the parity check and write the report."""
    arguments = parse_arguments(argv)
    try:
        notes, dictionary_path, report_path = prepare_run(
            arguments, data_dir()
        )
        indexes, load_line = load_indexes(dictionary_path)
        results = [check_note(note, indexes) for note in notes]
        # Peak memory after the checks too, since the checks add
        # little.
        load_line += f" (after checks {peak_memory_mebibytes():.0f} MiB)"
        write_report(report_path, report_text(results, load_line))
    except (SetupError, ExportFormatError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(summary_text(results, load_line))
    print(f"\nFull lists written to {report_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
