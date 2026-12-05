"""The readings the reading prompt offers for one match.

readings_for (matching.py) returns the readings that apply to the
typed form. This module narrows them twice:

1. A reading with no sense (senses_for gives nothing) is dropped,
   because the user could not finish a card with it.
2. Katakana variant readings are hidden (design doc 4.2). A reading
   is a variant when another offered reading equals it after its
   katakana are turned into hiragana, and that other reading has no
   katakana. アガる is hidden next to あがる. A katakana reading with
   no hiragana twin stays (ルート).

The twin must itself be offered. So a variant is hidden only when
its twin is there to choose instead, and the list never becomes
empty through this rule. Kana input offers only the typed reading,
so typing アガる keeps アガる.

The lookup chain (chain.py) keeps a match only when this function
offers it a reading, and the reading and entry prompts list what it
returns, so a match that leaves the chain always has a reading.
"""

from ..kana import contains_katakana, katakana_to_hiragana
from .jmdict import KanaForm
from .matching import Match, readings_for, senses_for


def offered_readings(match: Match) -> tuple[KanaForm, ...]:
    """Return the readings to offer, in the entry's order."""
    with_senses = tuple(
        reading
        for reading in readings_for(match)
        if senses_for(match, reading.text)
    )
    texts = [reading.text for reading in with_senses]
    return tuple(
        reading
        for reading in with_senses
        if not is_katakana_variant(reading.text, texts)
    )


def is_katakana_variant(reading: str, all_readings: list[str]) -> bool:
    """Return True when the reading is a katakana variant of another.

    `all_readings` are the texts the reading is compared with; the
    reading itself may be among them.
    """
    if not contains_katakana(reading):
        return False
    as_hiragana = katakana_to_hiragana(reading)
    return any(
        other != reading
        and not contains_katakana(other)
        and other == as_hiragana
        for other in all_readings
    )
