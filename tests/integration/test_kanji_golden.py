"""Golden kanji blocks on the real KANJIDIC2 file (design doc 9).

The file is $JIDO_DATA_DIR/dictionaries/kanjidic2.json, with the data
folder at the repository root as the default, whatever folder pytest
runs from. The file is never committed, so these tests are skipped
when it is missing (as in CI). No override file is used.
"""

import os
from pathlib import Path

import pytest

from jido.cards.kanji import Kanjidic, kanji_block, load_kanjidic

DATA_DIR_VARIABLE = "JIDO_DATA_DIR"
# This file is tests/integration/, two folders below the root.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
DICTIONARIES_FOLDER_NAME = "dictionaries"
KANJIDIC_FILE_NAME = "kanjidic2.json"

# Design doc 9: at most 3 meanings per kanji.
DESIGN_MAX_MEANINGS = 3
NO_OVERRIDES: dict[str, tuple[str, ...]] = {}
# The block's opening tag, written out here so a change to it in
# kanji.py fails these tests.
BLOCK_OPEN = '<div class="jido-kanji" style="margin-bottom:0.6em">'


@pytest.fixture(scope="module")
def real_kanjidic() -> Kanjidic:
    data_dir = Path(os.environ.get(DATA_DIR_VARIABLE, DEFAULT_DATA_DIR))
    path = data_dir / DICTIONARIES_FOLDER_NAME / KANJIDIC_FILE_NAME
    if not path.is_file():
        pytest.skip(
            f"the KANJIDIC2 file is not at {path} "
            f"(set {DATA_DIR_VARIABLE} to the folder that holds dictionaries/)"
        )
    return load_kanjidic(path)


def block(real_kanjidic: Kanjidic, word: str) -> str | None:
    return kanji_block(word, real_kanjidic, NO_OVERRIDES, DESIGN_MAX_MEANINGS)


def test_seishun_matches_the_design_example(real_kanjidic: Kanjidic) -> None:
    # Design doc 9: 青: blue, green and 春: springtime, spring (season).
    assert block(real_kanjidic, "青春") == (
        BLOCK_OPEN + "<b>青</b>: blue, green<br>"
        "<b>春</b>: springtime, spring (season)</div>"
    )


def test_word_without_kanji_gives_none(real_kanjidic: Kanjidic) -> None:
    assert block(real_kanjidic, "ルート") is None


def test_ryou_is_one_of_the_longest_lines(real_kanjidic: Kanjidic) -> None:
    assert block(real_kanjidic, "両") == (
        BLOCK_OPEN + "<b>両</b>: both, old Japanese coin, "
        "counter for carriages (e.g., in a train)</div>"
    )


def test_jou_is_one_of_the_longest_lines(real_kanjidic: Kanjidic) -> None:
    assert block(real_kanjidic, "条") == (
        BLOCK_OPEN + "<b>条</b>: article, clause, "
        "counter for articles, clauses, paragraphs, etc.</div>"
    )


def test_hyou_matches_the_design_example(real_kanjidic: Kanjidic) -> None:
    # Design doc 9: 標 as "signpost, seal, mark".
    assert block(real_kanjidic, "標") == (
        BLOCK_OPEN + "<b>標</b>: signpost, seal, mark</div>"
    )


def test_gakkou_has_two_lines(real_kanjidic: Kanjidic) -> None:
    assert block(real_kanjidic, "学校") == (
        BLOCK_OPEN + "<b>学</b>: study, learning, science<br>"
        "<b>校</b>: exam, school, printing</div>"
    )


def test_ampersand_in_a_real_meaning_is_escaped(
    real_kanjidic: Kanjidic,
) -> None:
    # 張's first meaning is "counter for bows & stringed instruments".
    result = block(real_kanjidic, "張")
    assert result is not None
    assert "bows &amp; stringed" in result


def test_file_header_is_read(real_kanjidic: Kanjidic) -> None:
    assert real_kanjidic.version == "3.6.2"
    assert real_kanjidic.dict_date is not None
