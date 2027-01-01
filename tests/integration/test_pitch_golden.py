"""Golden pitch examples on the real accents.txt (design doc 14.1).

The entries and the spelling owner counts come from the pinned JMdict
extract, which keeps every entry with the spellings these cases need
(scripts/cut_jmdict_extract.py). The pitch rows come from
$JIDO_DATA_DIR/dictionaries/accents.txt, with the data folder at the
repository root as the default, whatever folder pytest runs from.
The file is never committed, so these tests are skipped when it is
missing (as in CI).
"""

import os
from pathlib import Path

import pytest

from jido.cards.pitch import PitchIndex, PitchMatch, load_pitch, lookup_pitch
from jido.lookup.index import LookupIndexes
from jido.lookup.jmdict import Dictionary

DATA_DIR_VARIABLE = "JIDO_DATA_DIR"
# This file is tests/integration/, two folders below the root.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
DICTIONARIES_FOLDER_NAME = "dictionaries"
ACCENTS_FILE_NAME = "accents.txt"

GOMIBAKO_ID = "1005010"
OISHII_ID = "1486650"
KORE_PRONOUN_ID = "1628530"
KORE_INTERJECTION_ID = "2216120"
SORE_PRONOUN_ID = "1006970"
AA_INTERJECTION_ID = "1565440"
ASHIRAU_ID = "1000300"
BEER_ID = "1104550"
HANE_ID = "1171680"


@pytest.fixture(scope="module")
def real_pitch() -> PitchIndex:
    data_dir = Path(os.environ.get(DATA_DIR_VARIABLE, DEFAULT_DATA_DIR))
    path = data_dir / DICTIONARIES_FOLDER_NAME / ACCENTS_FILE_NAME
    if not path.is_file():
        pytest.skip(
            f"Kanjium's accents.txt is not at {path} "
            f"(set {DATA_DIR_VARIABLE} to the folder that holds dictionaries/)"
        )
    return load_pitch(path)


def lookup(
    real_pitch: PitchIndex,
    dictionary: Dictionary,
    indexes: LookupIndexes,
    entry_id: str,
    typed_form: str,
    reading: str,
) -> PitchMatch | None:
    return lookup_pitch(
        real_pitch, dictionary.entry(entry_id), typed_form, reading, indexes
    )


@pytest.mark.parametrize(
    ("entry_id", "typed_form", "reading", "expected"),
    [
        # ゴミ箱 has no row; ごみ箱 has 0,2,3 (step 2).
        pytest.param(
            GOMIBAKO_ID,
            "ゴミ箱",
            "ごみばこ",
            PitchMatch(0, "ごみ箱", True),
            id="gomibako",
        ),
        # おいしい has no row; 美味しい has 0,3 (step 2).
        pytest.param(
            OISHII_ID,
            "おいしい",
            "おいしい",
            PitchMatch(0, "美味しい", True),
            id="oishii-kana",
        ),
        pytest.param(
            OISHII_ID,
            "美味しい",
            "おいしい",
            PitchMatch(0, "美味しい", False),
            id="oishii-kanji",
        ),
        # The pronoun これ takes 此れ's row (step 2), not the empty-
        # reading row これ 1 that belongs to the interjection.
        pytest.param(
            KORE_PRONOUN_ID,
            "これ",
            "これ",
            PitchMatch(0, "此れ", True),
            id="kore-pronoun",
        ),
        pytest.param(
            KORE_INTERJECTION_ID,
            "これ",
            "これ",
            PitchMatch(1, "これ", False),
            id="kore-interjection",
        ),
        pytest.param(
            SORE_PRONOUN_ID,
            "それ",
            "それ",
            PitchMatch(0, "其れ", True),
            id="sore-pronoun",
        ),
        # 維 has no row; 此れ comes before the kana form これ.
        pytest.param(
            KORE_PRONOUN_ID,
            "維",
            "これ",
            PitchMatch(0, "此れ", True),
            id="kore-written-wei",
        ),
        # 於乎 takes 嗚呼 1, not ああ 0 (the adverb "like that").
        pytest.param(
            AA_INTERJECTION_ID,
            "於乎",
            "ああ",
            PitchMatch(1, "嗚呼", True),
            id="aa-written-oko",
        ),
        # あしらう belongs to one entry, so its empty-reading row is
        # used (step 4).
        pytest.param(
            ASHIRAU_ID,
            "遇う",
            "あしらう",
            PitchMatch(3, "あしらう", True),
            id="ashirau-step-4",
        ),
        # ビール belongs to two entries and は to eleven, so their
        # empty-reading rows are not used, and nothing else matches.
        pytest.param(BEER_ID, "麦酒", "ビール", None, id="beer-two-owners"),
        pytest.param(HANE_ID, "羽", "は", None, id="ha-eleven-owners"),
    ],
)
def test_golden_pitch_lookup(
    real_pitch: PitchIndex,
    jmdict_extract: Dictionary,
    jmdict_extract_indexes: LookupIndexes,
    entry_id: str,
    typed_form: str,
    reading: str,
    expected: PitchMatch | None,
) -> None:
    result = lookup(
        real_pitch,
        jmdict_extract,
        jmdict_extract_indexes,
        entry_id,
        typed_form,
        reading,
    )
    assert result == expected


def test_real_file_row_count(real_pitch: PitchIndex) -> None:
    # The file inspected for task 18 has 124,137 rows and one key
    # repeated four times. A different count means a new file.
    assert real_pitch.row_count == 124_137
    assert len(real_pitch.downsteps) == 124_134
