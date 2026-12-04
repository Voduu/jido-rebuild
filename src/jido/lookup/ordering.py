"""The order of entries in the entry prompt (design doc 4.2).

Common entries come first, then entries whose first-listed written
form is the typed form, then dictionary order. The order is for
display only; the user chooses the entry.
"""

from collections.abc import Iterable

from .jmdict import Entry
from .matching import Match


def order_matches(matches: Iterable[Match]) -> tuple[Match, ...]:
    """Return the matches in entry-prompt order.

    The sort is stable, so matches that are equal under both rules
    keep their input order, which is file order for the lookups.
    """
    return tuple(sorted(matches, key=prompt_order_key))


def prompt_order_key(match: Match) -> tuple[bool, bool]:
    """Return the sort key: (not common, not first-listed form).

    False sorts before True, so common entries and entries whose
    first-listed form was typed come first.
    """
    return (
        not is_common_entry(match.entry),
        not is_first_listed_form(match),
    )


def is_common_entry(entry: Entry) -> bool:
    """Return True when any kanji or kana form is marked common."""
    kanji_common = any(form.common for form in entry.kanji)
    kana_common = any(form.common for form in entry.kana)
    return kanji_common or kana_common


def is_first_listed_form(match: Match) -> bool:
    """Return True when the typed form is the first written form.

    The first written form is the first kanji text when the entry has
    kanji forms, and the first kana text when it has none. So kana
    input never counts for an entry that has kanji forms.
    """
    entry = match.entry
    if entry.kanji:
        first_form = entry.kanji[0].text
    else:
        first_form = entry.kana[0].text
    return match.typed_form == first_form
