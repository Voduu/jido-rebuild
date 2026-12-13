"""Checks that run over a whole loaded dictionary file.

The first three guard assumptions that a JMdict refresh (design doc
4.5) could break:

- No gloss contains SENSE_SEPARATOR. The duplicate check splits a
  stored Meaning on it, so a gloss holding it would read as two
  senses.
- Hiding readings hides no sense. offered_readings drops readings
  with no sense and hides katakana variant readings; every sense the
  raw readings reach must still be reachable through a kept reading.
- Every part-of-speech code on a sense is classified: it has a
  Notes label (PART_OF_SPEECH_LABELS) or is listed as having none on
  purpose (NO_LABEL_CODES). A new code needs a decision.

The fourth runs over JmdictFurigana:

- Every row round-trips. The bracket string that bracket_format
  builds from a row's segments, read back by reading_to_kana, gives
  the row's reading (both in hiragana, since some rows spell kana
  segments in the other script: ゴミ箱 has the ruby ゴミ and the
  reading ごみばこ).

The fifth and sixth run over Kanjium's accents.txt with the
dictionary (design doc 7):

- The rowless common forms: entries with a common written form that
  has no row while another form with the same reading has one. The
  design gives 58 for kanji texts only and 16,940 for kanji and
  kana texts; the count is reported under both readings of
  "written form".
- Every row the pitch fallback returns is in the file, read without
  load_pitch.

The seventh runs over the same pairs:

- No match lookup_pitch returns has a downstep above the mora count
  of its reading. The file has one such row (言論機関 げんろんきかん
  8, seven morae), which the lookup must skip.

measure_pitch_coverage counts the lookups each step of lookup_pitch
answers, and those that find no row.

Each check returns its offenders, so an empty list means it passed.
The unit tests run them on made-up data; the integration test runs
them on the full file.
"""

from collections import Counter
from dataclasses import dataclass

from jido.cards.furigana import FuriganaIndex, bracket_format
from jido.cards.notes import NO_LABEL_CODES, PART_OF_SPEECH_LABELS
from jido.cards.pitch import (
    PitchIndex,
    PitchMatch,
    empty_reading_row,
    lookup_pitch,
    reading_row,
    usable,
)
from jido.cards.pitch_diagram import split_morae
from jido.kana import contains_kanji, katakana_to_hiragana, reading_to_kana
from jido.lookup.index import LookupIndexes, build_indexes
from jido.lookup.jmdict import Dictionary, Entry
from jido.lookup.kana_fallback import find_kana_fallback_matches
from jido.lookup.matching import (
    Match,
    applies_to,
    find_matches,
    readings_for,
    senses_for,
)
from jido.lookup.readings import offered_readings
from jido.resolution.decisions import SENSE_SEPARATOR


@dataclass(frozen=True, slots=True)
class SeparatorOffender:
    """A gloss that contains SENSE_SEPARATOR."""

    entry_id: str
    sense_number: int
    gloss: str


@dataclass(frozen=True, slots=True)
class HiddenSenseOffender:
    """A sense that only hidden or dropped readings reach.

    `typed_form` is the text the lookup was given, `match_type` how
    it matched, and `readings` the raw readings that reach the sense.
    """

    entry_id: str
    typed_form: str
    match_type: str
    sense_number: int
    readings: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class UnclassifiedCode:
    """A part-of-speech code with no label and no place in the set.

    `sense_count` is the number of senses that carry the code.
    """

    code: str
    sense_count: int


@dataclass(frozen=True, slots=True)
class RoundTripOffender:
    """A furigana row whose bracket string does not give its reading.

    `bracket_string` is what bracket_format built from the row's
    segments, and `converted` what reading_to_kana made of it.
    """

    text: str
    reading: str
    bracket_string: str
    converted: str


# ---------------------------------------------------------------------
# A. The separator check
# ---------------------------------------------------------------------


def find_separator_offenders(
    dictionary: Dictionary,
) -> list[SeparatorOffender]:
    """Return every gloss that contains SENSE_SEPARATOR."""
    return [
        SeparatorOffender(entry.id, sense.number, gloss)
        for entry in dictionary.entries
        for sense in entry.senses
        for gloss in sense.glosses
        if SENSE_SEPARATOR in gloss
    ]


# ---------------------------------------------------------------------
# B. The twin-rule check
# ---------------------------------------------------------------------


def find_hidden_sense_offenders(
    dictionary: Dictionary,
) -> list[HiddenSenseOffender]:
    """Return the senses that only hidden or dropped readings reach.

    Every match the lookup can produce is checked: each kanji and
    kana text of the dictionary is given to the first lookup and to
    the kana fallback, the real functions the chain calls. The suffix
    steps call the same two functions on a stem, so they produce no
    other kind of match.
    """
    offenders = []
    for match in all_reachable_matches(build_indexes(dictionary)):
        offenders.extend(hidden_senses(match))
    return offenders


def all_reachable_matches(indexes: LookupIndexes) -> list[Match]:
    """Return one match per entry, typed text and match type.

    Every kanji and kana text of the dictionary is given to the
    first lookup (find_matches) and to the kana fallback. This is
    not the chain itself: the chain's keep_matches_to_show filter
    is not applied, and both steps run for every text, where the
    chain stops at the first step that finds a match. So the list
    can hold matches the chain never returns. The suffix steps are
    not run; a stem only matches when it is one of these texts.
    """
    seen = set()
    matches = []
    for text in indexes.written_form:
        found = find_matches(text, indexes)
        found += find_kana_fallback_matches(text, indexes)
        for match in found:
            key = (match.entry.id, match.typed_form, match.match_type)
            if key not in seen:
                seen.add(key)
                matches.append(match)
    return matches


def reached_senses(match: Match, readings: tuple[str, ...]) -> set[int]:
    """Return the numbers of the senses the readings reach."""
    return {
        sense.number
        for reading in readings
        for sense in senses_for(match, reading)
    }


def hidden_senses(match: Match) -> list[HiddenSenseOffender]:
    """Return the senses of one match that no kept reading reaches."""
    raw_readings = tuple(form.text for form in readings_for(match))
    kept_readings = tuple(form.text for form in offered_readings(match))
    missing = reached_senses(match, raw_readings) - reached_senses(
        match, kept_readings
    )
    return [
        HiddenSenseOffender(
            entry_id=match.entry.id,
            typed_form=match.typed_form,
            match_type=match.match_type.value,
            sense_number=number,
            readings=readings_reaching(match, raw_readings, number),
        )
        for number in sorted(missing)
    ]


def readings_reaching(
    match: Match, readings: tuple[str, ...], number: int
) -> tuple[str, ...]:
    """Return the readings through which one sense is reached."""
    return tuple(
        reading
        for reading in readings
        if any(sense.number == number for sense in senses_for(match, reading))
    )


# ---------------------------------------------------------------------
# C. The part-of-speech classification check
# ---------------------------------------------------------------------


def find_unclassified_codes(
    dictionary: Dictionary,
) -> list[UnclassifiedCode]:
    """Return the codes on senses that the Notes labels do not cover.

    A code covered by neither PART_OF_SPEECH_LABELS nor
    NO_LABEL_CODES is returned with its number of senses; a sense
    that lists a code twice counts once. The most used code comes
    first, and codes with the same count are in code order.
    """
    sense_counts: Counter[str] = Counter()
    for entry in dictionary.entries:
        for sense in entry.senses:
            for code in set(sense.part_of_speech):
                if not is_classified(code):
                    sense_counts[code] += 1
    ordered = sorted(sense_counts.items(), key=most_senses_first)
    return [UnclassifiedCode(code, count) for code, count in ordered]


def is_classified(code: str) -> bool:
    """Return whether the code has a label or is listed without one."""
    return code in PART_OF_SPEECH_LABELS or code in NO_LABEL_CODES


def most_senses_first(item: tuple[str, int]) -> tuple[int, str]:
    """Sort key: the larger sense count first, then the code."""
    code, count = item
    return (-count, code)


# ---------------------------------------------------------------------
# D. The furigana round-trip check
# ---------------------------------------------------------------------


def find_round_trip_offenders(
    index: FuriganaIndex,
) -> list[RoundTripOffender]:
    """Return the rows whose bracket string does not round-trip.

    Each row of the index is written with bracket_format and read
    back with reading_to_kana. The result and the row's reading are
    both turned into hiragana before they are compared. Rows come in
    the index's order: file order of the texts, then of readings.
    """
    offenders = []
    for text, readings in index.rows_by_text.items():
        for reading, segments in readings.items():
            bracket_string = bracket_format(segments)
            converted = reading_to_kana(bracket_string)
            if not same_in_hiragana(converted, reading):
                offenders.append(
                    RoundTripOffender(text, reading, bracket_string, converted)
                )
    return offenders


def same_in_hiragana(first: str, second: str) -> bool:
    """Return whether the two texts match once both are hiragana."""
    return katakana_to_hiragana(first) == katakana_to_hiragana(second)


# ---------------------------------------------------------------------
# E. The pitch fallback checks (design doc 7)
# ---------------------------------------------------------------------

# The two definitions of "written form": kanji texts only (design
# doc 7 gives 58), or kanji and kana texts (it gives 16,940).
KANJI_TEXTS_ONLY = False
KANJI_AND_KANA_TEXTS = True


@dataclass(frozen=True, slots=True)
class WrittenFormReading:
    """One written form of an entry together with one of its readings.

    A kanji form is paired with each reading that applies to it. A
    kana form is paired with itself, since it is its own reading.
    """

    text: str
    common: bool
    reading: str


@dataclass(frozen=True, slots=True)
class FallbackRowOffender:
    """A fallback result with no row in the file to back it.

    `typed_form` and `reading` are the lookup's input, and
    `source_form` and `downstep` what lookup_pitch returned.
    """

    entry_id: str
    typed_form: str
    reading: str
    source_form: str
    downstep: int


@dataclass(frozen=True, slots=True)
class PitchCoverage:
    """How many lookups find a row, and at which step of lookup_pitch.

    A pair is a WrittenFormReading with kana texts included, each
    one looked up as if it were the typed form. The steps are those
    of lookup_pitch: 1 the typed form's row with the reading, 2 a
    sibling's row with the reading, 3 the typed form's empty-reading
    row, 4 a kana sibling's empty-reading row. An entry counts as
    without a row when none of its pairs finds one.
    """

    pairs: int
    step_1_typed_reading_row: int
    step_2_sibling_reading_row: int
    step_3_typed_empty_row: int
    step_4_kana_sibling_empty_row: int
    pairs_without_row: int
    entries: int
    entries_without_row: int


def written_form_readings(
    entry: Entry, include_kana_texts: bool
) -> list[WrittenFormReading]:
    """Return the entry's written forms paired with their readings.

    Kanji forms come first in listed order, each with its readings
    in listed order; kana forms follow when `include_kana_texts` is
    True.
    """
    pairs = [
        WrittenFormReading(form.text, form.common, kana.text)
        for form in entry.kanji
        for kana in entry.kana
        if applies_to(kana.applies_to_kanji, form.text)
    ]
    if include_kana_texts:
        pairs.extend(
            WrittenFormReading(kana.text, kana.common, kana.text)
            for kana in entry.kana
        )
    return pairs


def find_rowless_common_form_entries(
    dictionary: Dictionary, index: PitchIndex, include_kana_texts: bool
) -> list[str]:
    """Return the ids of entries whose common form lacks a row.

    An entry is listed when one of its common written forms has no
    row for one of its readings, while another written form with
    the same reading has one. Rows match as in lookup_pitch (a form
    without kanji also matches an empty reading). Ids come in the
    dictionary's order.
    """
    entry_ids = []
    for entry in dictionary.entries:
        pairs = written_form_readings(entry, include_kana_texts)
        if any(is_rowless_common_pair(index, pair, pairs) for pair in pairs):
            entry_ids.append(entry.id)
    return entry_ids


def is_rowless_common_pair(
    index: PitchIndex,
    pair: WrittenFormReading,
    pairs: list[WrittenFormReading],
) -> bool:
    """Return whether a common pair lacks a row a sibling has."""
    if not pair.common:
        return False
    if has_row(index, pair.text, pair.reading):
        return False
    return any(
        other.text != pair.text
        and other.reading == pair.reading
        and has_row(index, other.text, other.reading)
        for other in pairs
    )


def has_row(index: PitchIndex, form: str, reading: str) -> bool:
    """Return whether the form has a row with the reading or empty.

    An empty-reading row counts only for a form without kanji, as in
    lookup_pitch.
    """
    return (
        reading_row(index, form, reading) is not None
        or empty_reading_row(index, form) is not None
    )


def first_numbers_by_row(rows: list[str]) -> dict[tuple[str, str], int]:
    """Return the first pitch number of each raw row, keyed as written.

    This reads the file on its own, without load_pitch, so the
    fallback check does not test the loader against itself. The key
    is the expression and the reading exactly as the file has them;
    the first row of a key wins. A bracketed label is dropped.
    """
    numbers: dict[tuple[str, str], int] = {}
    for row in rows:
        expression, reading, pitch_numbers = row.split("\t")
        first = pitch_numbers.split(",")[0]
        digits = first.rpartition(")")[2]
        numbers.setdefault((expression, reading), int(digits))
    return numbers


def find_fallback_row_offenders(
    dictionary: Dictionary,
    index: PitchIndex,
    rows: list[str],
    lookup_indexes: LookupIndexes,
) -> list[FallbackRowOffender]:
    """Return the fallback results that no raw row supports.

    Every written form pair (kana texts included) is looked up as
    the typed form. For a result that used the fallback, the file
    must hold a row for the source form whose reading is the pair's
    reading (in either script), or empty when the source form has no
    kanji, and whose first number is the result's downstep.
    """
    numbers = first_numbers_by_row(rows)
    supported = supported_rows(numbers)
    offenders = []
    for entry in dictionary.entries:
        for pair in written_form_readings(entry, KANJI_AND_KANA_TEXTS):
            result = lookup_pitch(
                index, entry, pair.text, pair.reading, lookup_indexes
            )
            if result is None or not result.used_fallback:
                continue
            if not is_supported(supported, result, pair.reading):
                offenders.append(
                    FallbackRowOffender(
                        entry.id,
                        pair.text,
                        pair.reading,
                        result.source_form,
                        result.downstep,
                    )
                )
    return offenders


def supported_rows(
    numbers: dict[tuple[str, str], int],
) -> dict[tuple[str, str], set[int]]:
    """Return the first numbers of the rows, keyed in hiragana.

    Several raw readings can turn into one hiragana key, so each key
    holds every first number found for it.
    """
    supported: dict[tuple[str, str], set[int]] = {}
    for (expression, reading), number in numbers.items():
        key = (expression, katakana_to_hiragana(reading))
        supported.setdefault(key, set()).add(number)
    return supported


def is_supported(
    supported: dict[tuple[str, str], set[int]],
    result: PitchMatch,
    reading: str,
) -> bool:
    """Return whether a raw row backs the fallback result."""
    source = result.source_form
    keys = [(source, katakana_to_hiragana(reading))]
    if not contains_kanji(source):
        keys.append((source, ""))
    return any(result.downstep in supported.get(key, set()) for key in keys)


# The steps of lookup_pitch, numbered as in its docstring.
TYPED_READING_STEP = 1
SIBLING_READING_STEP = 2
TYPED_EMPTY_STEP = 3
KANA_SIBLING_EMPTY_STEP = 4


def measure_pitch_coverage(
    dictionary: Dictionary, index: PitchIndex, lookup_indexes: LookupIndexes
) -> PitchCoverage:
    """Return how many pairs each lookup step answers, and the rest."""
    steps: Counter[int] = Counter()
    without_row = 0
    entries_without_row = 0
    for entry in dictionary.entries:
        entry_found = False
        for pair in written_form_readings(entry, KANJI_AND_KANA_TEXTS):
            result = lookup_pitch(
                index, entry, pair.text, pair.reading, lookup_indexes
            )
            if result is None:
                without_row += 1
                continue
            entry_found = True
            steps[lookup_step(index, result, pair.reading)] += 1
        if not entry_found:
            entries_without_row += 1
    return PitchCoverage(
        pairs=sum(steps.values()) + without_row,
        step_1_typed_reading_row=steps[TYPED_READING_STEP],
        step_2_sibling_reading_row=steps[SIBLING_READING_STEP],
        step_3_typed_empty_row=steps[TYPED_EMPTY_STEP],
        step_4_kana_sibling_empty_row=steps[KANA_SIBLING_EMPTY_STEP],
        pairs_without_row=without_row,
        entries=len(dictionary.entries),
        entries_without_row=entries_without_row,
    )


def lookup_step(index: PitchIndex, result: PitchMatch, reading: str) -> int:
    """Return the step of lookup_pitch that gave the result.

    The steps with a reading come first, so a source form that has a
    usable row with the reading was found by step 1 or 2; otherwise
    its empty-reading row was used, by step 3 or 4. A row whose
    downstep does not fit the reading is skipped by lookup_pitch and
    counts as missing here too. `used_fallback` tells the typed form
    from a sibling.
    """
    row = usable(reading_row(index, result.source_form, reading), reading)
    if result.used_fallback:
        if row is not None:
            return SIBLING_READING_STEP
        return KANA_SIBLING_EMPTY_STEP
    if row is not None:
        return TYPED_READING_STEP
    return TYPED_EMPTY_STEP


# ---------------------------------------------------------------------
# F. The downstep range check (design doc 7)
# ---------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class DownstepRangeOffender:
    """A lookup result whose downstep does not fit its reading.

    `typed_form` and `reading` are the lookup's input, `source_form`
    and `downstep` what lookup_pitch returned, and `mora_count` the
    number of morae in the reading.
    """

    entry_id: str
    typed_form: str
    reading: str
    source_form: str
    downstep: int
    mora_count: int


def find_out_of_range_downsteps(
    dictionary: Dictionary, index: PitchIndex, lookup_indexes: LookupIndexes
) -> list[DownstepRangeOffender]:
    """Return the lookup results whose downstep exceeds the morae.

    Every written form pair (kana texts included) is looked up as
    the typed form, as in measure_pitch_coverage. The mora count
    comes from split_morae directly, not from the lookup's own
    check, so the check does not test the lookup against itself.
    Offenders come in the dictionary's order.
    """
    offenders = []
    for entry in dictionary.entries:
        for pair in written_form_readings(entry, KANJI_AND_KANA_TEXTS):
            result = lookup_pitch(
                index, entry, pair.text, pair.reading, lookup_indexes
            )
            if result is None:
                continue
            mora_count = len(split_morae(pair.reading))
            if result.downstep > mora_count:
                offenders.append(
                    DownstepRangeOffender(
                        entry.id,
                        pair.text,
                        pair.reading,
                        result.source_form,
                        result.downstep,
                        mora_count,
                    )
                )
    return offenders
