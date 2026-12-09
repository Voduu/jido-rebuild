"""Checks that run over a whole loaded JMdict dictionary.

They guard two assumptions that a JMdict refresh (design doc 4.5)
could break:

- No gloss contains SENSE_SEPARATOR. The duplicate check splits a
  stored Meaning on it, so a gloss holding it would read as two
  senses.
- Hiding readings hides no sense. offered_readings drops readings
  with no sense and hides katakana variant readings; every sense the
  raw readings reach must still be reachable through a kept reading.

Each check returns its offenders, so an empty list means it passed.
The unit tests run them on made-up data; the integration test runs
them on the full file.
"""

from dataclasses import dataclass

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
