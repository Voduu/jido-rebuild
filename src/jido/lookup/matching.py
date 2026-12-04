"""The first lookup and its reading and sense restrictions.

This module applies design doc 4.2 except the suffix fallback and the
kana fallback: it finds the entries a typed string matches, and for
one match, the readings and senses that apply to the typed form. The
fallbacks live in suffix.py and kana_fallback.py, and their matches
use the same reading and sense rules.

All comparisons are exact: the typed string is compared with the
texts exactly as the file stores them.
"""

from dataclasses import dataclass
from enum import Enum

from ..kana import is_kana_only
from .index import LookupIndexes
from .jmdict import Entry, KanaForm, Sense

# In an applies-to list, this value means "every form".
APPLIES_TO_ALL = "*"

# The `misc` tag of a sense whose word is usually written in kana
# alone.
USUALLY_KANA_TAG = "uk"


class MatchType(Enum):
    """How a typed string matched an entry."""

    # Kanji or mixed input equal to the entry's first kanji text.
    PRIMARY_FORM = "primary_form"
    # Kanji or mixed input equal to another kanji text of the entry.
    ALTERNATE_FORM = "alternate_form"
    # Kana input, and the entry has no kanji forms.
    KANA_ONLY_ENTRY = "kana_only_entry"
    # Kana input, and the entry has kanji forms and a `uk` sense.
    USUALLY_KANA = "usually_kana"
    # Kana input found by the kana fallback (kana_fallback.py): any
    # entry that lists the typed kana as a reading.
    KANA_FALLBACK = "kana_fallback"


KANA_INPUT_MATCH_TYPES = frozenset(
    {
        MatchType.KANA_ONLY_ENTRY,
        MatchType.USUALLY_KANA,
        MatchType.KANA_FALLBACK,
    }
)


@dataclass(frozen=True, slots=True)
class Match:
    """One entry that the typed string matched.

    `typed_form` is the string exactly as the user gave it.
    """

    entry: Entry
    typed_form: str
    match_type: MatchType

    @property
    def is_kana_input(self) -> bool:
        """Return True when the match came from kana input."""
        return self.match_type in KANA_INPUT_MATCH_TYPES


def find_matches(typed: str, indexes: LookupIndexes) -> tuple[Match, ...]:
    """Return the matches of the first lookup, in file order.

    Kana input (every character hiragana or katakana) is looked up in
    the kana index. Any other input is looked up in the written-form
    index and must equal one of the entry's kanji texts. The suffix
    fallback and the kana fallback are not applied here.
    """
    if is_kana_only(typed):
        return find_kana_matches(typed, indexes)
    return find_kanji_matches(typed, indexes)


def find_kanji_matches(
    typed: str, indexes: LookupIndexes
) -> tuple[Match, ...]:
    """Return the entries that list the typed string as a kanji text.

    The written-form index also holds kana texts, so each entry is
    checked against its kanji forms. A string that an entry lists
    only as a kana text does not match it.
    """
    matches = []
    for entry in indexes.find_written_form(typed):
        kanji_texts = [form.text for form in entry.kanji]
        if typed not in kanji_texts:
            continue
        if kanji_texts[0] == typed:
            match_type = MatchType.PRIMARY_FORM
        else:
            match_type = MatchType.ALTERNATE_FORM
        matches.append(Match(entry, typed, match_type))
    return tuple(matches)


def find_kana_matches(typed: str, indexes: LookupIndexes) -> tuple[Match, ...]:
    """Return the entries the typed kana matches in the first lookup.

    An entry matches when it has no kanji forms, or when a sense
    carries `uk`. An entry whose normal spelling uses kanji is left
    to the kana fallback (design doc 4.2).
    """
    matches = []
    for entry in indexes.find_kana(typed):
        if not entry.kanji:
            matches.append(Match(entry, typed, MatchType.KANA_ONLY_ENTRY))
        elif has_usually_kana_sense(entry):
            matches.append(Match(entry, typed, MatchType.USUALLY_KANA))
    return tuple(matches)


def has_usually_kana_sense(entry: Entry) -> bool:
    """Return True when at least one sense carries `uk`."""
    return any(USUALLY_KANA_TAG in sense.misc for sense in entry.senses)


def applies_to(forms: tuple[str, ...], text: str) -> bool:
    """Return True when an applies-to list covers this text.

    An empty list covers no text.
    """
    return APPLIES_TO_ALL in forms or text in forms


def readings_for(match: Match) -> tuple[KanaForm, ...]:
    """Return the readings that apply to the typed form.

    For kanji or mixed input, a reading applies when its
    `applies_to_kanji` covers the typed form, so a reading with an
    empty list is never offered. For kana input, the reading is the
    typed kana itself. Katakana variants are not hidden here.
    """
    entry = match.entry
    typed = match.typed_form
    if match.is_kana_input:
        return tuple(form for form in entry.kana if form.text == typed)
    return tuple(
        form for form in entry.kana if applies_to(form.applies_to_kanji, typed)
    )


def senses_for(match: Match, reading: str) -> tuple[Sense, ...]:
    """Return the senses that apply to the typed form and the reading.

    `reading` is the chosen kana text. For kanji or mixed input, a
    sense is kept when its `applies_to_kanji` covers the typed form
    and its `applies_to_kana` covers the reading. For kana input,
    the typed kana is the reading, so `reading` is not used, and a
    sense is kept when its `applies_to_kana` covers the typed kana.
    A usually-kana match keeps only the senses that carry `uk`; a
    kana-fallback match has no such filter.

    The senses keep their dictionary numbers, so the numbers can
    skip. The reading is not checked against readings_for().
    """
    return tuple(
        sense
        for sense in match.entry.senses
        if sense_applies(sense, match, reading)
    )


def sense_applies(sense: Sense, match: Match, reading: str) -> bool:
    """Return True when one sense is listed for the match.

    See senses_for() for the rules.
    """
    typed = match.typed_form
    if match.is_kana_input:
        forms_apply = applies_to(sense.applies_to_kana, typed)
    else:
        kanji_applies = applies_to(sense.applies_to_kanji, typed)
        reading_applies = applies_to(sense.applies_to_kana, reading)
        forms_apply = kanji_applies and reading_applies
    if match.match_type is MatchType.USUALLY_KANA:
        return forms_apply and USUALLY_KANA_TAG in sense.misc
    return forms_apply
