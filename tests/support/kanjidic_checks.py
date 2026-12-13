"""Measurements that run over the whole KANJIDIC2 file (design doc 9).

measure_kanjidic counts the characters, those with at least one
English meaning and those with none, and, for the jōyō kanji, the
lines longer than a limit at a given cap. The design records 158 of
the 2,136 jōyō kanji with a line longer than 35 characters at 3
meanings.

The loader does not keep the grade, so jouyou_characters reads it
from the raw file: KANJIDIC2 gives grades 1 to 6 to the kyōiku kanji
and 8 to the rest of the jōyō set.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from jido.cards.kanji import Kanjidic, kanji_lines, line_text

JOUYOU_GRADES = frozenset({1, 2, 3, 4, 5, 6, 8})
FILE_ENCODING = "utf-8-sig"
# The measurement is of the file alone, without an override file.
NO_OVERRIDES: dict[str, tuple[str, ...]] = {}


@dataclass(frozen=True, slots=True)
class KanjidicCoverage:
    """The counts measure_kanjidic reports.

    `long_lines` holds the plain text of each jōyō line longer than
    the limit, in file order.
    """

    characters: int
    with_meanings: int
    without_meanings: int
    jouyou: int
    long_lines: tuple[str, ...]


def jouyou_characters(path: Path) -> list[str]:
    """Return the literals with a jōyō grade, in file order."""
    with path.open(encoding=FILE_ENCODING) as kanjidic_file:
        raw = json.load(kanjidic_file)
    return [
        entry["literal"]
        for entry in raw["characters"]
        if entry.get("misc", {}).get("grade") in JOUYOU_GRADES
    ]


def measure_kanjidic(
    kanjidic: Kanjidic,
    jouyou: Sequence[str],
    max_meanings: int,
    line_limit: int,
) -> KanjidicCoverage:
    """Return the counts for the file and its jōyō kanji.

    A line's length is that of its plain text (`青: blue, green`),
    without markup, with no override file.
    """
    with_meanings = sum(
        1 for meanings in kanjidic.meanings_by_character.values() if meanings
    )
    long_lines = []
    for kanji in jouyou:
        for line_kanji, meanings in kanji_lines(
            kanji, kanjidic, NO_OVERRIDES, max_meanings
        ):
            text = line_text(line_kanji, meanings)
            if len(text) > line_limit:
                long_lines.append(text)
    return KanjidicCoverage(
        characters=kanjidic.character_count,
        with_meanings=with_meanings,
        without_meanings=len(kanjidic.meanings_by_character) - with_meanings,
        jouyou=len(jouyou),
        long_lines=tuple(long_lines),
    )
