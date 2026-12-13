"""Pitch accent lookup in Kanjium's accents.txt (design doc 7).

The pitch data is Kanjium's accents.txt: a UTF-8 text file with one
row per line and three tab-separated columns, the expression, the
reading and the pitch numbers. The reading is empty for a word
written in kana alone. The pitch column holds one or more numbers
separated by commas, and a number can carry a part-of-speech label
in brackets, as in `(副)0,(名)3`. The first number is the downstep
position (0 heiban, 1 atamadaka, and so on); its label is dropped.

The lookup uses the Expression on the card (the typed form) and the
chosen reading. When that pair has no row, the entry's other
written forms with the same reading are tried, common forms first
and the rest in the entry's listed order (the pitch fallback of
design doc 7). Rows that carry the reading rank above rows with an
empty reading (rule R1u, measured in tasks 19b and 19c; see
lookup_pitch). A row whose downstep is larger than the reading's
mora count cannot describe the reading and is skipped. The card
keeps the typed form either way; the result names the form that
supplied the row, so the log can say so.

Readings are compared in hiragana, because the file writes some
readings in katakana or in a mix of both (エーよんばん).
"""

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from ..kana import contains_kanji, katakana_to_hiragana
from ..lookup.index import LookupIndexes
from ..lookup.jmdict import Dictionary, Entry, KanaForm
from ..lookup.matching import applies_to
from .pitch_diagram import split_morae

# ---------------------------------------------------------------------
# Data types
# ---------------------------------------------------------------------


class PitchFormatError(ValueError):
    """The pitch file does not have the shape described above."""


# The key of a row: the expression and the reading in hiragana. The
# reading is the empty string for a word written in kana alone.
PitchKey = tuple[str, str]


@dataclass(frozen=True, slots=True)
class PitchIndex:
    """The first pitch number of each row, keyed by PitchKey.

    When a key occurs on more than one row, the first row is kept.
    `row_count` is the number of rows in the file, repeats included.
    The mapping is read-only.
    """

    downsteps: Mapping[PitchKey, int]
    row_count: int


@dataclass(frozen=True, slots=True)
class PitchMatch:
    """A downstep number found for a card, and where it came from.

    `source_form` is the written form whose row supplied the number:
    the typed form itself, or a sibling form when `used_fallback` is
    True. The card always keeps the typed form.
    """

    downstep: int
    source_form: str
    used_fallback: bool


# ---------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------

# A byte order mark at the start of the file is accepted.
FILE_ENCODING = "utf-8-sig"

COLUMN_SEPARATOR = "\t"
EXPECTED_COLUMNS = 3
PITCH_SEPARATOR = ","
LINE_END = "\n"

# Rows are numbered from 1 in error messages, so they match a
# person's counting and a text editor's line numbers.
FIRST_ROW_NUMBER = 1

# A pitch number: an optional bracketed label, then ASCII digits.
# The digits are captured. re.ASCII keeps \d from accepting
# full-width or other Unicode digits, which int() would accept.
PITCH_NUMBER = re.compile(r"(?:\([^()]*\))?(\d+)", re.ASCII)


def load_pitch(path: Path) -> PitchIndex:
    """Read a Kanjium accents.txt file and return its index.

    Raises PitchFormatError when a row does not have three columns,
    has an empty expression, or has a first pitch number that is not
    a whole number, with or without a bracketed label. The message
    names the row number (from 1). Raises OSError when the file
    cannot be read, and UnicodeDecodeError when it is not UTF-8.
    """
    downsteps: dict[PitchKey, int] = {}
    row_count = 0
    with path.open(encoding=FILE_ENCODING) as pitch_file:
        for row_number, line in numbered_lines(pitch_file):
            row_count += 1
            key, downstep = parse_row(path, row_number, line)
            # The first row with a key wins, so a repeat is skipped.
            if key not in downsteps:
                downsteps[key] = downstep
    return PitchIndex(
        downsteps=MappingProxyType(downsteps), row_count=row_count
    )


def numbered_lines(lines: Iterator[str]) -> Iterator[tuple[int, str]]:
    """Yield each line without its line end, numbered from 1.

    Text mode turns a Windows line end into a plain newline first.
    """
    for row_number, line in enumerate(lines, start=FIRST_ROW_NUMBER):
        yield row_number, line.removesuffix(LINE_END)


def parse_row(path: Path, row_number: int, line: str) -> tuple[PitchKey, int]:
    """Return the key and the first pitch number of one row."""
    place = f"{path}: row {row_number}"
    columns = line.split(COLUMN_SEPARATOR)
    if len(columns) != EXPECTED_COLUMNS:
        message = (
            f"{place}: expected {EXPECTED_COLUMNS} tab-separated "
            f"columns, found {len(columns)}"
        )
        raise PitchFormatError(message)
    expression, reading, pitch_numbers = columns
    if not expression:
        message = f"{place}: the expression column is empty"
        raise PitchFormatError(message)
    downstep = first_pitch_number(place, pitch_numbers)
    return pitch_key(expression, reading), downstep


def first_pitch_number(place: str, pitch_numbers: str) -> int:
    """Return the first number of a pitch column, without its label.

    Only the first number is checked, since only it is used.
    """
    first, _, _ = pitch_numbers.partition(PITCH_SEPARATOR)
    match = PITCH_NUMBER.fullmatch(first)
    if match is None:
        message = (
            f"{place}: the first pitch number {first!r} is not a whole number"
        )
        raise PitchFormatError(message)
    return int(match.group(1))


def pitch_key(expression: str, reading: str) -> PitchKey:
    """Return the index key of an expression and a reading.

    The reading is turned into hiragana, so a reading written in
    katakana or a mix of both finds the same row.
    """
    return expression, katakana_to_hiragana(reading)


# ---------------------------------------------------------------------
# Lookup
# ---------------------------------------------------------------------

# The reading column of a row for a word written in kana alone.
EMPTY_READING = ""

# Step 4 uses a kana form's empty-reading row only when the spelling
# belongs to this many entries: then the row can only be that word's.
SOLE_OWNER = 1


def lookup_pitch(
    index: PitchIndex,
    entry: Entry,
    typed_form: str,
    reading: str,
    lookup_indexes: LookupIndexes,
) -> PitchMatch | None:
    """Return the downstep for the typed form and its reading.

    A row that carries the reading ranks above a row with an empty
    reading, because an empty-reading row belongs to a spelling and
    not to one word (これ the pronoun and これ the interjection share
    one). The first row found in this order is used:

    1. the typed form's row with the reading;
    2. the rows with the reading of the entry's other written forms,
       in fallback order (see fallback_forms);
    3. the typed form's empty-reading row, when it has no kanji;
    4. the empty-reading rows of the entry's kana forms that are
       the reading (see reading_kana_forms), only for a spelling that
       belongs to exactly one JMdict entry (see
       spelling_owner_count).

    A row whose downstep is larger than the reading's mora count
    counts as missing (see fits_reading), so the lookup goes on with
    the next candidate and the next steps. The file has one such row
    (言論機関 げんろんきかん 8, seven morae).

    Steps 2 and 4 set `used_fallback`. Returns None when no step
    finds a usable row.
    """
    downstep = usable(reading_row(index, typed_form, reading), reading)
    if downstep is not None:
        return PitchMatch(downstep, typed_form, used_fallback=False)
    siblings = fallback_forms(entry, typed_form, reading)
    for form in siblings:
        downstep = usable(reading_row(index, form, reading), reading)
        if downstep is not None:
            return PitchMatch(downstep, form, used_fallback=True)
    downstep = usable(empty_reading_row(index, typed_form), reading)
    if downstep is not None:
        return PitchMatch(downstep, typed_form, used_fallback=False)
    for form in siblings:
        downstep = usable(empty_reading_row(index, form), reading)
        if downstep is None:
            continue
        if spelling_owner_count(lookup_indexes, form) == SOLE_OWNER:
            return PitchMatch(downstep, form, used_fallback=True)
    return None


def usable(downstep: int | None, reading: str) -> int | None:
    """Return the downstep when it fits the reading, otherwise None.

    None stays None, so a missing row and a row that does not fit
    the reading are treated alike.
    """
    if downstep is None or not fits_reading(downstep, reading):
        return None
    return downstep


def fits_reading(downstep: int, reading: str) -> bool:
    """Return whether the downstep fits the reading's mora count.

    A downstep runs from 0 (heiban) to the mora count (odaka); a
    larger one is an error in the data (design doc 7). The file
    holds no negative numbers, since the loader accepts digits only.
    """
    return downstep <= len(split_morae(reading))


def reading_row(index: PitchIndex, form: str, reading: str) -> int | None:
    """Return the downstep of the form's row with the reading, or None.

    An empty reading never matches here; empty-reading rows are
    looked up by empty_reading_row.
    """
    if not reading:
        return None
    return index.downsteps.get(pitch_key(form, reading))


def empty_reading_row(index: PitchIndex, form: str) -> int | None:
    """Return the downstep of the form's empty-reading row, or None.

    Only a form without kanji can match: the file gives such rows to
    words written in kana alone.
    """
    if contains_kanji(form):
        return None
    return index.downsteps.get(pitch_key(form, EMPTY_READING))


def spelling_owner_count(lookup_indexes: LookupIndexes, text: str) -> int:
    """Return how many JMdict entries have the text as a written form.

    The written-form index maps every kanji text and every kana text
    to the entries that contain it, each entry once, so the count is
    the number of distinct entries with the text as either kind.
    """
    return len(lookup_indexes.find_written_form(text))


def fallback_forms(
    entry: Entry, typed_form: str, reading: str
) -> tuple[str, ...]:
    """Return the sibling forms to try, in fallback order.

    A sibling is a written form of the entry, other than the typed
    form, that has the reading: a kanji form the reading applies to,
    or a kana form that is the reading (see reading_kana_forms).
    Common forms come first, then the rest; within each group the
    order is the entry's listed order, kanji forms before kana forms.
    """
    reading_forms = reading_kana_forms(entry, reading)
    common: list[str] = []
    uncommon: list[str] = []
    for form in entry.kanji:
        if form.text == typed_form:
            continue
        if not kanji_form_has_reading(reading_forms, form.text):
            continue
        group = common if form.common else uncommon
        group.append(form.text)
    for kana in reading_forms:
        if kana.text == typed_form:
            continue
        group = common if kana.common else uncommon
        group.append(kana.text)
    return tuple(common + uncommon)


def reading_kana_forms(entry: Entry, reading: str) -> tuple[KanaForm, ...]:
    """Return the entry's kana forms that are the reading, in order.

    A kana form spelled exactly as the reading is the reading. Only
    when no kana form is spelled so are the forms that match it once
    both are hiragana used, so a reading こう finds an entry that
    lists コウ alone, while an entry that lists both こう and コウ
    keeps コウ as another spelling and not the reading.
    """
    exact = tuple(kana for kana in entry.kana if kana.text == reading)
    if exact:
        return exact
    reading_in_hiragana = katakana_to_hiragana(reading)
    return tuple(
        kana
        for kana in entry.kana
        if katakana_to_hiragana(kana.text) == reading_in_hiragana
    )


def kanji_form_has_reading(
    reading_forms: tuple[KanaForm, ...], kanji_text: str
) -> bool:
    """Return True when the reading applies to the kanji form.

    `reading_forms` are the entry's kana forms that are the reading
    (from reading_kana_forms); one of their applies-to lists must
    cover the kanji form (design doc 4.2).
    """
    return any(
        applies_to(kana.applies_to_kanji, kanji_text) for kana in reading_forms
    )


# ---------------------------------------------------------------------
# The check for the manual pitch prompt
# ---------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PitchDataCheck:
    """Tells the resolver when a word needs the manual pitch prompt.

    It is the PitchCheck that jido.resolution.resolver takes. The
    resolver is shared code and does not import this module, so the
    caller builds the check from the loaded data and passes it in.
    """

    index: PitchIndex
    dictionary: Dictionary
    lookup_indexes: LookupIndexes

    def max_manual_downstep(
        self, entry_id: int, typed_form: str, reading: str
    ) -> int | None:
        """Return the reading's mora count when no row is found.

        The four lookup steps of lookup_pitch run first; when one
        finds a row, the result is None and no prompt is needed. The
        mora count is the highest downstep the user may enter.
        Raises KeyError when the entry id is not in the dictionary.
        """
        entry = self.dictionary.entry(str(entry_id))
        match = lookup_pitch(
            self.index, entry, typed_form, reading, self.lookup_indexes
        )
        if match is not None:
            return None
        return len(split_morae(reading))
