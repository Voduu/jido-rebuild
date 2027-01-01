r"""Measure the full KANJIDIC2 file (design doc 9).

Run this after a KANJIDIC2 refresh:

    pytest -m full_dictionary \
        tests/integration/test_full_kanjidic.py -v -s

The module is marked `full_dictionary`, so a plain `pytest` leaves it
out (the marker is excluded in pyproject.toml's addopts). The counts
are printed (run with -s to see them) next to the design's figures
and are not pinned, so a refresh does not fail the run.

The file is $JIDO_DATA_DIR/dictionaries/kanjidic2.json, with the data
folder at the repository root as the default, whatever folder pytest
runs from. It is never committed; when it is missing, the fixture
skips the tests.
"""

import os
from pathlib import Path

import pytest
from support.kanjidic_checks import (
    KanjidicCoverage,
    jouyou_characters,
    measure_kanjidic,
)

from jido.cards.kanji import load_kanjidic

pytestmark = pytest.mark.full_dictionary

DATA_DIR_VARIABLE = "JIDO_DATA_DIR"
# This file is tests/integration/, two folders below the root.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
DICTIONARIES_FOLDER_NAME = "dictionaries"
KANJIDIC_FILE_NAME = "kanjidic2.json"

# Design doc 9's figures: 10,384 characters with English meanings,
# 2,136 jōyō kanji, and 158 of them with a line longer than 35
# characters at 3 meanings, 両 and 条 the longest.
DESIGN_CHARACTERS_WITH_MEANINGS = 10_384
DESIGN_JOUYOU_COUNT = 2_136
DESIGN_LONG_LINE_COUNT = 158
DESIGN_MAX_MEANINGS = 3
DESIGN_LINE_LIMIT = 35
LONGEST_KANJI = ("両", "条")

# How many of the longest lines the report shows.
LONGEST_SHOWN = 5


@pytest.fixture(scope="module")
def coverage() -> KanjidicCoverage:
    # The skip lives here, not at import: a plain pytest deselects
    # the module by its marker and never reaches this fixture.
    data_dir = Path(os.environ.get(DATA_DIR_VARIABLE, DEFAULT_DATA_DIR))
    path = data_dir / DICTIONARIES_FOLDER_NAME / KANJIDIC_FILE_NAME
    if not path.is_file():
        pytest.skip(
            f"the KANJIDIC2 file is not at {path} "
            f"(set {DATA_DIR_VARIABLE} to the folder that holds dictionaries/)"
        )
    return measure_kanjidic(
        load_kanjidic(path),
        jouyou_characters(path),
        DESIGN_MAX_MEANINGS,
        DESIGN_LINE_LIMIT,
    )


def test_character_counts(coverage: KanjidicCoverage) -> None:
    print(
        f"\ncharacters {coverage.characters}, "
        f"with an English meaning {coverage.with_meanings} "
        f"(design: {DESIGN_CHARACTERS_WITH_MEANINGS}), "
        f"without {coverage.without_meanings}"
    )
    assert coverage.with_meanings + coverage.without_meanings > 0
    assert coverage.with_meanings > coverage.without_meanings


def test_long_jouyou_lines(coverage: KanjidicCoverage) -> None:
    longest = sorted(coverage.long_lines, key=len, reverse=True)
    shown = "\n".join(
        f"  {len(line)}  {line}" for line in longest[:LONGEST_SHOWN]
    )
    print(
        f"\njōyō kanji {coverage.jouyou} (design: {DESIGN_JOUYOU_COUNT}), "
        f"lines longer than {DESIGN_LINE_LIMIT} characters at "
        f"{DESIGN_MAX_MEANINGS} meanings: {len(coverage.long_lines)} "
        f"(design: {DESIGN_LONG_LINE_COUNT})\nlongest:\n{shown}"
    )
    assert coverage.long_lines
    # Design doc 9 names 両 and 条 as the longest.
    longest_kanji = {line[0] for line in longest[: len(LONGEST_KANJI)]}
    assert longest_kanji == set(LONGEST_KANJI)
