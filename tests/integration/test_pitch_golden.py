"""Golden pitch examples on the real accents.txt (design doc 14.1).

The entries come from the pinned JMdict extract; the pitch rows come
from $JIDO_DATA_DIR/accents.txt, with the data folder at the
repository root as the default, whatever folder pytest runs from.
The file is never committed, so these tests are skipped when it is
missing (as in CI).
"""

import os
from pathlib import Path

import pytest

from jido.cards.pitch import PitchIndex, PitchMatch, load_pitch, lookup_pitch
from jido.lookup.jmdict import Dictionary

DATA_DIR_VARIABLE = "JIDO_DATA_DIR"
# This file is tests/integration/, two folders below the root.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
ACCENTS_FILE_NAME = "accents.txt"

GOMIBAKO_ID = "1005010"
OISHII_ID = "1486650"


@pytest.fixture(scope="module")
def real_pitch() -> PitchIndex:
    data_dir = Path(os.environ.get(DATA_DIR_VARIABLE, DEFAULT_DATA_DIR))
    path = data_dir / ACCENTS_FILE_NAME
    if not path.is_file():
        pytest.skip(
            f"Kanjium's accents.txt is not at {path} "
            f"(set {DATA_DIR_VARIABLE} to the folder that holds it)"
        )
    return load_pitch(path)


def test_gomibako_takes_the_row_of_its_sibling_spelling(
    real_pitch: PitchIndex, jmdict_extract: Dictionary
) -> None:
    # ゴミ箱 has no row; ごみ箱 has 0,2,3 and its first number is used.
    gomibako = jmdict_extract.entry(GOMIBAKO_ID)
    result = lookup_pitch(real_pitch, gomibako, "ゴミ箱", "ごみばこ")
    assert result == PitchMatch(
        downstep=0, source_form="ごみ箱", used_fallback=True
    )


def test_oishii_typed_in_kana_takes_the_kanji_row(
    real_pitch: PitchIndex, jmdict_extract: Dictionary
) -> None:
    # おいしい has no row; 美味しい has 0,3.
    oishii = jmdict_extract.entry(OISHII_ID)
    result = lookup_pitch(real_pitch, oishii, "おいしい", "おいしい")
    assert result == PitchMatch(
        downstep=0, source_form="美味しい", used_fallback=True
    )


def test_oishii_typed_in_kanji_is_a_direct_hit(
    real_pitch: PitchIndex, jmdict_extract: Dictionary
) -> None:
    oishii = jmdict_extract.entry(OISHII_ID)
    result = lookup_pitch(real_pitch, oishii, "美味しい", "おいしい")
    assert result == PitchMatch(0, "美味しい", used_fallback=False)


def test_real_file_row_count(real_pitch: PitchIndex) -> None:
    # The file inspected for task 18 has 124,137 rows and one key
    # repeated four times. A different count means a new file.
    assert real_pitch.row_count == 124_137
    assert len(real_pitch.downsteps) == 124_134
