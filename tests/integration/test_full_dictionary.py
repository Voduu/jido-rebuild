r"""Run the full-dictionary checks on the real dictionary files.

Run this after every JMdict or JmdictFurigana refresh (design doc
4.5):

    pytest -m full_dictionary \
        tests/integration/test_full_dictionary.py -v

The module is marked `full_dictionary`, so a plain `pytest` leaves it
out (the marker is excluded in pyproject.toml's addopts).

The files are $JIDO_DATA_DIR/jmdict-eng-3.6.2.json,
$JIDO_DATA_DIR/JmdictFurigana.json and $JIDO_DATA_DIR/accents.txt,
with the data folder at the repository root as the default, whatever
folder pytest runs from.
They are never committed; when one is missing, the fixture that
loads it skips the tests that use it.
"""

import os
from collections.abc import Sequence
from pathlib import Path

import pytest
from support.full_dictionary_checks import (
    KANJI_AND_KANA_TEXTS,
    KANJI_TEXTS_ONLY,
    find_fallback_row_offenders,
    find_hidden_sense_offenders,
    find_out_of_range_downsteps,
    find_round_trip_offenders,
    find_rowless_common_form_entries,
    find_separator_offenders,
    find_unclassified_codes,
    measure_pitch_coverage,
)

from jido.cards.furigana import FuriganaIndex, load_furigana
from jido.cards.pitch import PitchIndex, load_pitch
from jido.lookup.chain import find_word_matches
from jido.lookup.index import LookupIndexes, build_indexes
from jido.lookup.jmdict import Dictionary, load_jmdict
from jido.lookup.matching import MatchType

pytestmark = pytest.mark.full_dictionary

DATA_DIR_VARIABLE = "JIDO_DATA_DIR"
# This file is tests/integration/, two folders below the root.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
DICTIONARY_FILE_NAME = "jmdict-eng-3.6.2.json"
FURIGANA_FILE_NAME = "JmdictFurigana.json"
ACCENTS_FILE_NAME = "accents.txt"
ACCENTS_ENCODING = "utf-8-sig"

# Design doc 7 ("Measurements"): entries with a common written form
# that has no pitch row while another form with the same reading has
# one. The first counts only kanji texts as written forms; the second
# also counts kana spellings.
DESIGN_ROWLESS_KANJI_TEXTS_COUNT = 58
DESIGN_ROWLESS_KANJI_AND_KANA_TEXTS_COUNT = 16_940
# ゴミ箱 is the design's example of such an entry.
GOMIBAKO_ID = "1005010"

# How many offenders a failure message shows.
OFFENDERS_SHOWN = 20


def data_dir() -> Path:
    # $JIDO_DATA_DIR keeps its meaning as given (a relative value is
    # still relative to the current folder, as for the script).
    return Path(os.environ.get(DATA_DIR_VARIABLE, DEFAULT_DATA_DIR))


def dictionary_path() -> Path:
    return data_dir() / DICTIONARY_FILE_NAME


def furigana_path() -> Path:
    return data_dir() / FURIGANA_FILE_NAME


def accents_path() -> Path:
    return data_dir() / ACCENTS_FILE_NAME


@pytest.fixture(scope="module")
def full_dictionary() -> Dictionary:
    # The skip lives here, not at import: a plain pytest deselects
    # the module by its marker and never reaches this fixture.
    path = dictionary_path()
    if not path.is_file():
        pytest.skip(
            f"the full JMdict file is not at {path} "
            f"(set {DATA_DIR_VARIABLE} to the folder that holds it)"
        )
    return load_jmdict(path)


@pytest.fixture(scope="module")
def full_furigana() -> FuriganaIndex:
    # Skipped like full_dictionary when the file is missing.
    path = furigana_path()
    if not path.is_file():
        pytest.skip(
            f"the JmdictFurigana file is not at {path} "
            f"(set {DATA_DIR_VARIABLE} to the folder that holds it)"
        )
    return load_furigana(path)


@pytest.fixture(scope="module")
def full_indexes(full_dictionary: Dictionary) -> LookupIndexes:
    return build_indexes(full_dictionary)


@pytest.fixture(scope="module")
def full_pitch() -> PitchIndex:
    # Skipped like full_dictionary when the file is missing.
    path = accents_path()
    if not path.is_file():
        pytest.skip(
            f"Kanjium's accents.txt is not at {path} "
            f"(set {DATA_DIR_VARIABLE} to the folder that holds it)"
        )
    return load_pitch(path)


@pytest.fixture(scope="module")
def accents_rows(full_pitch: PitchIndex) -> list[str]:
    # The raw rows, read without load_pitch; full_pitch has already
    # skipped the tests when the file is missing.
    text = accents_path().read_text(encoding=ACCENTS_ENCODING)
    return text.splitlines()


def failure_message(check: str, offenders: Sequence[object]) -> str:
    shown = "\n".join(
        f"  {offender}" for offender in offenders[:OFFENDERS_SHOWN]
    )
    heading = f"{check}: {len(offenders)} offenders, first {OFFENDERS_SHOWN}:"
    return f"{heading}\n{shown}"


def test_no_gloss_contains_the_sense_separator(
    full_dictionary: Dictionary,
) -> None:
    offenders = find_separator_offenders(full_dictionary)
    assert not offenders, failure_message("separator check", offenders)


def test_hidden_readings_hide_no_sense(full_dictionary: Dictionary) -> None:
    offenders = find_hidden_sense_offenders(full_dictionary)
    assert not offenders, failure_message("twin-rule check", offenders)


def test_every_part_of_speech_code_is_classified(
    full_dictionary: Dictionary,
) -> None:
    # A code with no label and not in NO_LABEL_CODES is new: give it
    # a label in jido.cards.notes or add it to NO_LABEL_CODES.
    offenders = find_unclassified_codes(full_dictionary)
    assert not offenders, failure_message("part-of-speech check", offenders)


def test_every_furigana_row_round_trips(full_furigana: FuriganaIndex) -> None:
    # bracket_format writes a row, reading_to_kana reads it back, and
    # the result must be the row's reading (both in hiragana).
    offenders = find_round_trip_offenders(full_furigana)
    assert not offenders, failure_message("round-trip check", offenders)


def test_rowless_common_form_counts(
    full_dictionary: Dictionary, full_pitch: PitchIndex
) -> None:
    # Reports both readings of "written form", each next to the
    # design's figure (run with -s to see them). The counts are not
    # pinned, so a refresh does not fail the run; ゴミ箱 must be
    # among them.
    kanji_only = find_rowless_common_form_entries(
        full_dictionary, full_pitch, KANJI_TEXTS_ONLY
    )
    kanji_and_kana = find_rowless_common_form_entries(
        full_dictionary, full_pitch, KANJI_AND_KANA_TEXTS
    )
    print(
        f"\nrowless common forms: "
        f"kanji texts only {len(kanji_only)} "
        f"(design: {DESIGN_ROWLESS_KANJI_TEXTS_COUNT}), "
        f"kanji and kana texts {len(kanji_and_kana)} "
        f"(design: {DESIGN_ROWLESS_KANJI_AND_KANA_TEXTS_COUNT})"
    )
    assert GOMIBAKO_ID in kanji_only
    assert GOMIBAKO_ID in kanji_and_kana


def test_every_fallback_row_is_in_the_file(
    full_dictionary: Dictionary,
    full_pitch: PitchIndex,
    accents_rows: list[str],
    full_indexes: LookupIndexes,
) -> None:
    offenders = find_fallback_row_offenders(
        full_dictionary, full_pitch, accents_rows, full_indexes
    )
    assert not offenders, failure_message("fallback row check", offenders)


def test_pitch_coverage(
    full_dictionary: Dictionary,
    full_pitch: PitchIndex,
    full_indexes: LookupIndexes,
) -> None:
    # Reports how many lookups each step of lookup_pitch answers (run
    # with -s to see it). Every step must answer some pairs.
    coverage = measure_pitch_coverage(
        full_dictionary, full_pitch, full_indexes
    )
    print(f"\n{coverage}")
    assert coverage.step_1_typed_reading_row > 0
    assert coverage.step_2_sibling_reading_row > 0
    assert coverage.step_3_typed_empty_row > 0
    assert coverage.step_4_kana_sibling_empty_row > 0
    assert coverage.entries_without_row < coverage.entries


def test_no_returned_downstep_exceeds_the_mora_count(
    full_dictionary: Dictionary,
    full_pitch: PitchIndex,
    full_indexes: LookupIndexes,
) -> None:
    # The file's 言論機関 げんろんきかん 8 (seven morae) must be
    # skipped by the lookup, as every such row must.
    offenders = find_out_of_range_downsteps(
        full_dictionary, full_pitch, full_indexes
    )
    assert not offenders, failure_message("downstep range check", offenders)


# ---------------------------------------------------------------------
# Kana input on the real file (design doc 4.2)
# ---------------------------------------------------------------------

ROUTE_ENTRY_COUNT = 3  # three kana-only entries read ルート


@pytest.mark.parametrize(
    "typed", ["にごす", "どうし", "のぼる", "べんきょうする", "けんかする"]
)
def test_kana_for_a_kanji_word_gives_no_match(
    full_indexes: LookupIndexes, typed: str
) -> None:
    # Every entry with this reading (or stem reading) has kanji
    # forms and no uk sense, so the word goes to the no-match list.
    assert find_word_matches(typed, full_indexes) == ()


@pytest.mark.parametrize("typed", ["おいしい", "ありがとう"])
def test_usually_kana_word_still_matches(
    full_indexes: LookupIndexes, typed: str
) -> None:
    # 美味しい and 有難う each carry a uk sense.
    (match,) = find_word_matches(typed, full_indexes)
    assert match.match_type is MatchType.USUALLY_KANA
    assert match.typed_form == typed


def test_kana_only_entries_still_match(full_indexes: LookupIndexes) -> None:
    matches = find_word_matches("ルート", full_indexes)
    assert len(matches) == ROUTE_ENTRY_COUNT
    assert {m.match_type for m in matches} == {MatchType.KANA_ONLY_ENTRY}
