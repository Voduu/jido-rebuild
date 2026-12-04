"""The kana fallback (design doc 4.2).

Textbook lists print some words in kana whose entries use kanji, and
the first lookup does not match them, because their kana input needs
an entry with no kanji forms or a `uk` sense. The kana fallback looks
the typed kana up in the kana index and takes every entry found.

This module, find_suffix_kana_matches in suffix.py, the call sites in
chain.py and MatchType.KANA_FALLBACK are the only places the kana
fallback exists, so it can be removed by deleting them.
"""

from ..kana import is_kana_only
from .index import LookupIndexes
from .matching import Match, MatchType


def find_kana_fallback_matches(
    typed: str, indexes: LookupIndexes
) -> tuple[Match, ...]:
    """Return one match per entry that lists the typed kana.

    Input that is not kana only gives no matches. Otherwise every
    entry in the kana index for the typed string matches, in file
    order, with no `uk` check. The matches have the type
    KANA_FALLBACK, so the typed kana is their only reading and all
    senses whose `applies_to_kana` covers it are listed.
    """
    if not is_kana_only(typed):
        return ()
    return tuple(
        Match(entry, typed, MatchType.KANA_FALLBACK)
        for entry in indexes.find_kana(typed)
    )
