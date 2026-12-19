"""Tests for the readings the reading prompt offers (design doc 4.2).

The extract supplies 上る (アガる next to あがる), 美味しい (オイシイ
next to おいしい), 開く (ヒラく, an empty applies-to list) and ルート.
The other cases use made-up files (see tests/support/made_up_jmdict).
"""

from pathlib import Path

import pytest
from support.made_up_jmdict import build, entry, reading, sense

from jido.lookup.index import LookupIndexes
from jido.lookup.matching import Match, find_matches, readings_for
from jido.lookup.readings import is_katakana_variant, offered_readings

AGARU_ID = "1352290"
OISHII_ID = "1486650"
HIRAKU_ID = "1202440"


def texts(match: Match) -> list[str]:
    return [form.text for form in offered_readings(match)]


def match_for(indexes: LookupIndexes, typed: str, entry_id: str) -> Match:
    for match in find_matches(typed, indexes):
        if match.entry.id == entry_id:
            return match
    raise AssertionError(f"{typed} does not match entry {entry_id}")


# ---------------------------------------------------------------------
# is_katakana_variant
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("reading_text", "others", "expected"),
    [
        ("アガる", ["あがる", "アガる"], True),
        ("オイシイ", ["おいしい", "オイシイ"], True),
        ("アガる", ["あがる"], True),  # the reading itself need not be listed
        ("ルート", ["ルート"], False),  # no hiragana twin
        ("ルート", ["るーと", "ルート"], True),  # a twin, unlikely but exact
        ("あがる", ["あがる", "アガる"], False),  # hiragana is never a variant
        ("アガる", ["あガる", "アガる"], False),  # the twin has katakana too
        ("アガる", ["あがり", "アガる"], False),  # not equal after converting
        ("アガる", [], False),
        ("ヷ", ["ヷ"], False),  # katakana with no hiragana form
        ("ー", ["ー"], False),  # ー alone is not katakana
    ],
)
def test_is_katakana_variant(
    reading_text: str, others: list[str], expected: bool
) -> None:
    assert is_katakana_variant(reading_text, others) is expected


# ---------------------------------------------------------------------
# offered_readings on the extract
# ---------------------------------------------------------------------


def test_agaru_hides_its_katakana_variant(
    jmdict_extract_indexes: LookupIndexes,
) -> None:
    match = match_for(jmdict_extract_indexes, "上る", AGARU_ID)
    # Both readings apply to 上る and both have senses.
    assert [form.text for form in readings_for(match)] == ["あがる", "アガる"]
    assert texts(match) == ["あがる"]


def test_oishii_hides_its_katakana_variant(
    jmdict_extract_indexes: LookupIndexes,
) -> None:
    match = match_for(jmdict_extract_indexes, "美味しい", OISHII_ID)
    assert [form.text for form in readings_for(match)] == [
        "おいしい",
        "オイシイ",
    ]
    assert texts(match) == ["おいしい"]


def test_hiraku_never_offers_hiraku_in_katakana(
    jmdict_extract_indexes: LookupIndexes,
) -> None:
    # ヒラく applies to no kanji form, so readings_for drops it first.
    match = match_for(jmdict_extract_indexes, "開く", HIRAKU_ID)
    assert texts(match) == ["ひらく"]


def test_route_stays_because_it_has_no_hiragana_twin(
    jmdict_extract_indexes: LookupIndexes,
) -> None:
    matches = find_matches("ルート", jmdict_extract_indexes)
    assert len(matches) == 3
    for match in matches:
        assert texts(match) == ["ルート"]


def test_typed_katakana_variant_is_kept_for_kana_input(
    tmp_path: Path,
) -> None:
    # Kana input offers only the typed reading. Its twin is not
    # offered, so hiding it would leave nothing to choose. The entry
    # is shaped like 上がる with a uk sense, so the first lookup
    # matches the typed katakana reading.
    indexes = build(
        tmp_path,
        [
            entry(
                "1",
                ["上がる"],
                ["あがる", "アガる"],
                [sense(["to rise"], ["v5r"], misc=["uk"])],
            )
        ],
    )
    (match,) = find_matches("アガる", indexes)
    assert texts(match) == ["アガる"]


def test_other_readings_keep_their_order(
    jmdict_extract_indexes: LookupIndexes,
) -> None:
    match = find_matches("今日", jmdict_extract_indexes)[0]
    assert texts(match) == ["きょう", "こんにち", "こんち", "こんじつ"]


# ---------------------------------------------------------------------
# offered_readings on made-up files
# ---------------------------------------------------------------------


def test_variant_stays_when_its_twin_does_not_apply(tmp_path: Path) -> None:
    # The hiragana twin applies to another kanji form only, so the
    # katakana reading is the only one for 甲る.
    indexes = build(
        tmp_path,
        [
            entry(
                "9100001",
                ["甲る", "乙る"],
                [reading("こうる", ["乙る"]), reading("コウる", ["甲る"])],
                [sense(["to test"])],
            )
        ],
    )
    assert texts(find_matches("甲る", indexes)[0]) == ["コウる"]
    assert texts(find_matches("乙る", indexes)[0]) == ["こうる"]


def test_variant_stays_when_its_twin_has_no_sense(tmp_path: Path) -> None:
    # Every sense is limited to the katakana reading, so the hiragana
    # reading is dropped first and cannot hide the variant.
    indexes = build(
        tmp_path,
        [
            entry(
                "9100002",
                ["甲る"],
                ["こうる", "コウる"],
                [sense(["to test"], kana=["コウる"])],
            )
        ],
    )
    assert texts(find_matches("甲る", indexes)[0]) == ["コウる"]


def test_reading_without_a_sense_is_not_offered(tmp_path: Path) -> None:
    indexes = build(
        tmp_path,
        [
            entry(
                "9100003",
                ["甲"],
                ["こう", "かぶと"],
                [sense(["shell"], kana=["こう"])],
            )
        ],
    )
    assert texts(find_matches("甲", indexes)[0]) == ["こう"]


def test_two_variants_of_one_reading_are_both_hidden(tmp_path: Path) -> None:
    indexes = build(
        tmp_path,
        [
            entry(
                "9100004",
                ["甲い"],
                ["こうい", "コウい", "コウイ"],
                [sense(["testy"])],
            )
        ],
    )
    assert texts(find_matches("甲い", indexes)[0]) == ["こうい"]


def test_katakana_reading_next_to_another_katakana_reading(
    tmp_path: Path,
) -> None:
    # Neither reading has a hiragana twin, so both stay.
    indexes = build(
        tmp_path,
        [
            entry(
                "9100005",
                ["甲"],
                ["コウ", "カブト"],
                [sense(["shell"])],
            )
        ],
    )
    assert texts(find_matches("甲", indexes)[0]) == ["コウ", "カブト"]
