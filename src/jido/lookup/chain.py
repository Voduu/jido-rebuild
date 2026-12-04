"""The lookup chain for one typed word (design doc 4.2).

The steps run in order, and the first step that returns matches ends
the chain:

1. the typed string as typed (the first lookup);
2. the suffix fallback: the stem without する or な;
3. the kana fallback on the typed string;
4. the kana fallback on the stem.

The winning step's matches are put in entry-prompt order. This
module holds no matching rules of its own.
"""

from collections.abc import Callable

from .index import LookupIndexes
from .kana_fallback import find_kana_fallback_matches
from .matching import Match, find_matches
from .ordering import order_matches
from .suffix import find_suffix_kana_matches, find_suffix_matches

LookupStep = Callable[[str, LookupIndexes], tuple[Match, ...]]


def lookup_steps() -> tuple[LookupStep, ...]:
    """Return the steps of the chain, in the order they run.

    The names are looked up when this is called, not at import, so
    a test can replace one step.
    """
    return (
        find_matches,
        find_suffix_matches,
        find_kana_fallback_matches,
        find_suffix_kana_matches,
    )


def find_word_matches(typed: str, indexes: LookupIndexes) -> tuple[Match, ...]:
    """Return the ordered matches of the first step that finds any.

    A word that no step matches gives an empty tuple.
    """
    for step in lookup_steps():
        matches = step(typed, indexes)
        if matches:
            return order_matches(matches)
    return ()
