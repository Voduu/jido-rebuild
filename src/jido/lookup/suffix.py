"""The suffix fallback for input ending in する or な (design doc 4.2).

When the typed string matches nothing, the caller can retry it here:
the suffix is removed and the stem is looked up with the first-lookup
rules. A stem match counts only when the entry has the matching
part-of-speech code on a listed sense: a `vs` code for する and
`adj-na` for な.

find_suffix_kana_matches is the kana fallback for the stem (see
kana_fallback.py): a kana stem is looked up in the kana index, with
the same part-of-speech check.

This module never looks up the full typed string. The caller does
that first, and chains the steps (chain.py).
"""

from collections.abc import Callable

from .index import LookupIndexes
from .jmdict import Sense
from .kana_fallback import find_kana_fallback_matches
from .matching import Match, find_matches, readings_for, senses_for

SURU_SUFFIX = "する"
NA_SUFFIX = "な"

# The part-of-speech code for adjectival nouns, required for な.
ADJECTIVAL_NOUN_CODE = "adj-na"

# The suru-verb codes: `vs` itself and the subclasses `vs-...`
# (vs-i, vs-s and vs-c in the JMdict tags table).
SURU_VERB_CODE = "vs"
SURU_VERB_SUBCLASS_PREFIX = "vs-"


def split_suffix(typed: str) -> tuple[str, str] | None:
    """Split a trailing する or な from the typed string.

    Returns (stem, suffix), with exactly one suffix removed, or None
    when the string has neither ending or the stem would be empty.
    Whitespace is not trimmed; the caller does that.
    """
    for suffix in (SURU_SUFFIX, NA_SUFFIX):
        if typed.endswith(suffix):
            stem = typed.removesuffix(suffix)
            if not stem:
                return None
            return stem, suffix
    return None


def is_suru_verb_code(code: str) -> bool:
    """Return True for `vs` and for any code that starts with `vs-`."""
    return code == SURU_VERB_CODE or code.startswith(SURU_VERB_SUBCLASS_PREFIX)


def is_adjectival_noun_code(code: str) -> bool:
    """Return True for `adj-na`."""
    return code == ADJECTIVAL_NOUN_CODE


# The part-of-speech check that each suffix requires.
CODE_CHECK_FOR_SUFFIX: dict[str, Callable[[str], bool]] = {
    SURU_SUFFIX: is_suru_verb_code,
    NA_SUFFIX: is_adjectival_noun_code,
}


def find_suffix_matches(
    typed: str, indexes: LookupIndexes
) -> tuple[Match, ...]:
    """Return the stem matches that carry the suffix's code.

    The stem is looked up with find_matches, so a kana stem follows
    the kana rules. A match is kept when a listed sense has the code
    the suffix requires. The matches keep the stem as their typed
    form, because the card shows the stripped form.

    A caller detects a stripped suffix by comparing the match's
    typed form with the original typed string: they differ only when
    a suffix was removed. split_suffix cannot tell, because it splits
    any string with the ending, including a word that matched as
    typed (みんな).
    """
    split = split_suffix(typed)
    if split is None:
        return ()
    stem, suffix = split
    return keep_matches_with_suffix_code(find_matches(stem, indexes), suffix)


def find_suffix_kana_matches(
    typed: str, indexes: LookupIndexes
) -> tuple[Match, ...]:
    """Return the kana-fallback matches of the stem that carry the code.

    When the typed string ends in する or な and the stem is kana
    only, every entry that lists the stem as a reading is a candidate
    (a KANA_FALLBACK match with the stem as typed form). A candidate
    is kept when a sense listed for the stem has the code the suffix
    requires, the same check as in find_suffix_matches. Any other
    input gives no matches.
    """
    split = split_suffix(typed)
    if split is None:
        return ()
    stem, suffix = split
    candidates = find_kana_fallback_matches(stem, indexes)
    return keep_matches_with_suffix_code(candidates, suffix)


def keep_matches_with_suffix_code(
    matches: tuple[Match, ...], suffix: str
) -> tuple[Match, ...]:
    """Return the matches with a listed sense that has the code.

    `suffix` is する or な, and selects the code check. The matches
    keep their order.
    """
    code_check = CODE_CHECK_FOR_SUFFIX[suffix]
    return tuple(
        match
        for match in matches
        if has_listed_sense_with_code(match, code_check)
    )


def listed_senses(match: Match) -> list[Sense]:
    """Return the senses listed for at least one offered reading.

    A sense that the restrictions drop for every reading that
    readings_for offers is not listed. Each sense appears once.
    """
    listed: dict[int, Sense] = {}
    for reading in readings_for(match):
        for sense in senses_for(match, reading.text):
            listed[sense.number] = sense
    return list(listed.values())


def has_listed_sense_with_code(
    match: Match, code_check: Callable[[str], bool]
) -> bool:
    """Return True when a listed sense has a code that passes."""
    return any(
        code_check(code)
        for sense in listed_senses(match)
        for code in sense.part_of_speech
    )
