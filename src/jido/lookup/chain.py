"""The lookup chain for one typed word (design doc 4.2).

The steps run in order, and the first step that returns a match with
something to show ends the chain:

1. the typed string as typed (the first lookup);
2. the suffix fallback: the stem without する or な;
3. the kana fallback on the typed string;
4. the kana fallback on the stem.

After each step, a match is kept only when it has something to show:
offered_readings (readings.py), the function the reading and entry
prompts use, offers it at least one reading. That function keeps
only readings with a sense, so a kept match has a reading and a
sense for it. A step whose matches are all dropped counts as a step
that found nothing, so the next step runs. Without this filter, a
usually-kana entry whose `uk` senses apply to other readings, or a
kanji spelling that `restr` or `stagk` rule out for every reading,
would end the chain with a match the user cannot build a card from.

The winning step's matches are put in entry-prompt order. The step
functions are unchanged by the filter; it lives here only.
"""

from collections.abc import Callable

from .index import LookupIndexes
from .kana_fallback import find_kana_fallback_matches
from .matching import Match, find_matches
from .ordering import order_matches
from .readings import offered_readings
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


def has_something_to_show(match: Match) -> bool:
    """Return True when the reading prompt offers the match a reading.

    A match with no reading, or whose readings each have no sense,
    gives the user nothing to choose at the reading or sense prompt.
    The same function decides what the prompts offer, so the filter
    and the prompts never disagree.
    """
    return bool(offered_readings(match))


def keep_matches_to_show(matches: tuple[Match, ...]) -> tuple[Match, ...]:
    """Return the matches that have something to show, in order."""
    return tuple(match for match in matches if has_something_to_show(match))


def find_word_matches(typed: str, indexes: LookupIndexes) -> tuple[Match, ...]:
    """Return the ordered matches of the first step that finds any.

    A step's matches are filtered with keep_matches_to_show first, so
    a step that finds only matches with nothing to show lets the next
    step run. A word that no step matches gives an empty tuple.
    """
    for step in lookup_steps():
        matches = keep_matches_to_show(step(typed, indexes))
        if matches:
            return order_matches(matches)
    return ()
