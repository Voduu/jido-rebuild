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

Each check returns its offenders, so an empty list means it passed.
The unit tests run them on made-up data; the integration test runs
them on the full file.
"""

from collections import Counter
from dataclasses import dataclass

from jido.cards.furigana import FuriganaIndex, bracket_format
from jido.cards.notes import NO_LABEL_CODES, PART_OF_SPEECH_LABELS
from jido.kana import katakana_to_hiragana, reading_to_kana
from jido.lookup.index import LookupIndexes, build_indexes
from jido.lookup.jmdict import Dictionary
from jido.lookup.kana_fallback import find_kana_fallback_matches
from jido.lookup.matching import (
    Match,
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
