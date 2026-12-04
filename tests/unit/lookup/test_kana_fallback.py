"""Tests for the kana fallback on the typed word (design doc 4.2).

The golden examples come from the committed extract. The edge cases
use small made-up files written to tmp_path.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from jido.lookup.index import LookupIndexes, build_indexes
from jido.lookup.jmdict import load_jmdict
from jido.lookup.kana_fallback import find_kana_fallback_matches
from jido.lookup.matching import (
    Match,
    MatchType,
    find_matches,
    readings_for,
    senses_for,
)

# The どうし entries in file order (design doc 4.2: 12 entries).
DOUSHI_IDS_IN_FILE_ORDER = [
    "1451380",  # 動詞
    "1452400",  # 同士
    "1452410",  # 同志
    "1452440",  # 同氏
    "1452450",  # 同紙
    "1452460",  # 同視
    "1452470",  # 同誌
    "1770590",  # 道士
    "1770950",  # 導師
    "1898250",  # 瞳子
    "1898260",  # 同市
    "2831068",  # 瞠視
]
NOBORU_ID = "1352570"  # 上る, 登る, 昇る / のぼる
AGARU_ID = "1352290"  # 上がる, 上る, 騰がる, 上ル / あがる
HIRAKU_ID = "1202440"  # 開く / ひらく, ヒラく; one uk sense (16)
HIRAKU_SENSE_COUNT = 16
HIRAKU_UK_SENSE_NUMBER = 16
KYOU_ID = "1579110"  # 今日 / きょう, こんにち, こんち, こんじつ
OISHII_ID = "1486650"  # 美味しい / おいしい, オイシイ
RUUTO_IDS = ["1143680", "2845986", "2846006"]  # ルート, no kanji


def ids(matches: tuple[Match, ...]) -> list[str]:
    return [match.entry.id for match in matches]


def numbers(senses: tuple[Any, ...]) -> list[int]:
    return [sense.number for sense in senses]


def reading_texts(readings: tuple[Any, ...]) -> list[str]:
    return [reading.text for reading in readings]


@pytest.fixture
def indexes(jmdict_extract_indexes: LookupIndexes) -> LookupIndexes:
    return jmdict_extract_indexes


# ---------------------------------------------------------------------
# Helpers for made-up files
# ---------------------------------------------------------------------


def kana_form(
    text: str, applies_to_kanji: list[str] | None = None
) -> dict[str, Any]:
    return {
        "common": False,
        "text": text,
        "tags": [],
        "appliesToKanji": ["*"]
        if applies_to_kanji is None
        else applies_to_kanji,
    }


def sense(
    gloss: str,
    applies_to_kanji: list[str] | None = None,
    applies_to_kana: list[str] | None = None,
    misc: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "partOfSpeech": ["n"],
        "appliesToKanji": ["*"]
        if applies_to_kanji is None
        else applies_to_kanji,
        "appliesToKana": ["*"] if applies_to_kana is None else applies_to_kana,
        "misc": [] if misc is None else misc,
        "gloss": [{"lang": "eng", "text": gloss}],
    }


def entry(
    entry_id: str,
    kanji: list[str],
    kana: list[dict[str, Any] | str],
    senses: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "id": entry_id,
        "kanji": [
            {"common": False, "text": text, "tags": []} for text in kanji
        ],
        "kana": [
            kana_form(form) if isinstance(form, str) else form for form in kana
        ],
        "sense": [sense("thing")] if senses is None else senses,
    }


def build(tmp_path: Path, entries: list[dict[str, Any]]) -> LookupIndexes:
    data = {
        "version": "9.9.9",
        "languages": ["eng"],
        "commonOnly": False,
        "dictDate": "2000-01-01",
        "tags": {"uk": "word usually written using kana alone"},
        "words": entries,
    }
    path = tmp_path / "jmdict.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return build_indexes(load_jmdict(path))


# ---------------------------------------------------------------------
# The extract: どうし and other kana words
# ---------------------------------------------------------------------


def test_doushi_gives_12_entries_in_file_order(
    indexes: LookupIndexes,
) -> None:
    matches = find_kana_fallback_matches("どうし", indexes)
    assert ids(matches) == DOUSHI_IDS_IN_FILE_ORDER


def test_doushi_matches_are_kana_fallback_with_typed_kana(
    indexes: LookupIndexes,
) -> None:
    matches = find_kana_fallback_matches("どうし", indexes)
    assert {match.match_type for match in matches} == {MatchType.KANA_FALLBACK}
    assert {match.typed_form for match in matches} == {"どうし"}
    assert all(match.is_kana_input for match in matches)


def test_doushi_first_lookup_finds_nothing(indexes: LookupIndexes) -> None:
    # Every どうし entry has kanji and no uk sense, so only the
    # fallback finds them.
    assert find_matches("どうし", indexes) == ()


def test_doushi_doshi_entry_offers_only_the_typed_reading(
    indexes: LookupIndexes,
) -> None:
    # 同士 has the readings どうし and どし; only the typed one is
    # offered.
    doushi = find_kana_fallback_matches("どうし", indexes)[1]
    assert doushi.entry.kanji[0].text == "同士"
    assert reading_texts(doushi.entry.kana) == ["どうし", "どし"]
    assert reading_texts(readings_for(doushi)) == ["どうし"]


def test_noboru_kana_is_found_by_the_fallback(
    indexes: LookupIndexes,
) -> None:
    # Design 4.2: のぼる matches nothing in the first lookup, and the
    # kana fallback then lists the entries with that reading.
    assert find_matches("のぼる", indexes) == ()
    assert ids(find_kana_fallback_matches("のぼる", indexes)) == [NOBORU_ID]


def test_agaru_kana_is_found_by_the_fallback(indexes: LookupIndexes) -> None:
    assert ids(find_kana_fallback_matches("あがる", indexes)) == [AGARU_ID]


def test_katakana_variant_reading_is_found(indexes: LookupIndexes) -> None:
    # ヒラく is all kana (katakana and hiragana mixed).
    matches = find_kana_fallback_matches("ヒラく", indexes)
    assert ids(matches) == [HIRAKU_ID]
    assert reading_texts(readings_for(matches[0])) == ["ヒラく"]


def test_kana_only_entries_are_found_too(indexes: LookupIndexes) -> None:
    matches = find_kana_fallback_matches("ルート", indexes)
    assert ids(matches) == RUUTO_IDS
    assert {match.match_type for match in matches} == {MatchType.KANA_FALLBACK}


def test_usually_kana_entry_is_found_too(indexes: LookupIndexes) -> None:
    matches = find_kana_fallback_matches("おいしい", indexes)
    assert ids(matches) == [OISHII_ID]
    assert matches[0].match_type is MatchType.KANA_FALLBACK


# ---------------------------------------------------------------------
# The extract: no uk filter and the kana restrictions
# ---------------------------------------------------------------------


def test_hiraku_fallback_lists_all_senses_not_only_uk(
    indexes: LookupIndexes,
) -> None:
    # The first lookup is usually kana and lists only the uk sense;
    # the fallback has no uk filter.
    (first,) = find_matches("ひらく", indexes)
    assert first.match_type is MatchType.USUALLY_KANA
    assert numbers(senses_for(first, "ひらく")) == [HIRAKU_UK_SENSE_NUMBER]

    (fallback,) = find_kana_fallback_matches("ひらく", indexes)
    senses = senses_for(fallback, "ひらく")
    assert numbers(senses) == list(range(1, HIRAKU_SENSE_COUNT + 1))


def test_kyou_fallback_offers_only_the_typed_reading(
    indexes: LookupIndexes,
) -> None:
    (match,) = find_kana_fallback_matches("きょう", indexes)
    assert match.entry.id == KYOU_ID
    assert reading_texts(readings_for(match)) == ["きょう"]


def test_kyou_fallback_omits_the_konnichi_sense(
    indexes: LookupIndexes,
) -> None:
    # Sense 2 ("these days") applies only to こんにち.
    (kyou,) = find_kana_fallback_matches("きょう", indexes)
    (konnichi,) = find_kana_fallback_matches("こんにち", indexes)
    assert 2 not in numbers(senses_for(kyou, "きょう"))
    assert 2 in numbers(senses_for(konnichi, "こんにち"))


# ---------------------------------------------------------------------
# The extract: input that is not kana
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "typed",
    [
        "上る",  # kanji and kana
        "登る",
        "今日",  # kanji only
        "ご来光",  # mixed
        "ゴミ箱",
        "ﾙｰﾄ",  # half-width katakana is not kana
        "route",
        "どうし ",  # trailing space
        " どうし",
        "",
    ],
)
def test_input_that_is_not_kana_only_gives_nothing(
    indexes: LookupIndexes, typed: str
) -> None:
    assert find_kana_fallback_matches(typed, indexes) == ()


@pytest.mark.parametrize("typed", ["ぬぬぬ", "どうしする", "ドウシ"])
def test_kana_with_no_entry_gives_nothing(
    indexes: LookupIndexes, typed: str
) -> None:
    # Matching is exact: katakana ドウシ is not どうし.
    assert find_kana_fallback_matches(typed, indexes) == ()


def test_results_are_tuples(indexes: LookupIndexes) -> None:
    assert isinstance(find_kana_fallback_matches("どうし", indexes), tuple)
    assert isinstance(find_kana_fallback_matches("上る", indexes), tuple)
    assert isinstance(find_kana_fallback_matches("ぬぬぬ", indexes), tuple)


def test_match_holds_the_loaded_entry(indexes: LookupIndexes) -> None:
    (match,) = find_kana_fallback_matches("のぼる", indexes)
    (entry_of_first_lookup,) = (
        found.entry for found in find_matches("登る", indexes)
    )
    assert match.entry is entry_of_first_lookup


# ---------------------------------------------------------------------
# Made-up data
# ---------------------------------------------------------------------


def test_every_entry_with_the_reading_matches_in_file_order(
    tmp_path: Path,
) -> None:
    built = build(
        tmp_path,
        [
            entry("30", ["甲"], ["こう"]),
            entry("10", [], ["こう"]),  # kana only
            entry("20", ["乙"], ["おつ", "こう"]),  # second reading
            entry("40", ["丙"], ["へい"]),  # other reading
            entry("50", ["丁"], ["こう"], [sense("x", misc=["uk"])]),
        ],
    )
    matches = find_kana_fallback_matches("こう", built)
    assert ids(matches) == ["30", "10", "20", "50"]
    assert [match.match_type for match in matches] == [
        MatchType.KANA_FALLBACK
    ] * 4


def test_entry_listing_the_reading_twice_matches_once(
    tmp_path: Path,
) -> None:
    built = build(tmp_path, [entry("1", ["甲"], ["こう", "こう"])])
    assert ids(find_kana_fallback_matches("こう", built)) == ["1"]


def test_kanji_text_written_in_kana_is_not_a_reading(
    tmp_path: Path,
) -> None:
    # The kana index holds kana texts only.
    built = build(tmp_path, [entry("1", ["こう"], ["かう"])])
    assert find_kana_fallback_matches("こう", built) == ()
    assert ids(find_kana_fallback_matches("かう", built)) == ["1"]


def test_no_uk_filter_on_senses(tmp_path: Path) -> None:
    built = build(
        tmp_path,
        [
            entry(
                "1",
                ["甲"],
                ["こう"],
                [sense("a"), sense("b", misc=["uk"]), sense("c")],
            )
        ],
    )
    (first,) = find_matches("こう", built)
    assert first.match_type is MatchType.USUALLY_KANA
    assert numbers(senses_for(first, "こう")) == [2]

    (fallback,) = find_kana_fallback_matches("こう", built)
    assert numbers(senses_for(fallback, "こう")) == [1, 2, 3]


def test_senses_follow_applies_to_kana(tmp_path: Path) -> None:
    built = build(
        tmp_path,
        [
            entry(
                "1",
                ["甲"],
                ["こう", "かぶと"],
                [
                    sense("a"),
                    sense("b", applies_to_kana=["かぶと"]),
                    sense("c", applies_to_kana=["こう"]),
                    sense("d", applies_to_kana=[]),
                ],
            )
        ],
    )
    (kou,) = find_kana_fallback_matches("こう", built)
    (kabuto,) = find_kana_fallback_matches("かぶと", built)
    assert numbers(senses_for(kou, "こう")) == [1, 3]
    assert numbers(senses_for(kabuto, "かぶと")) == [1, 2]


def test_senses_ignore_applies_to_kanji(tmp_path: Path) -> None:
    built = build(
        tmp_path,
        [
            entry(
                "1",
                ["甲", "乙"],
                ["こう"],
                [sense("a", applies_to_kanji=["乙"]), sense("b")],
            )
        ],
    )
    (match,) = find_kana_fallback_matches("こう", built)
    assert numbers(senses_for(match, "こう")) == [1, 2]


def test_reading_for_no_kanji_form_is_still_offered(tmp_path: Path) -> None:
    # A reading with an empty applies-to-kanji list is for kana input.
    built = build(
        tmp_path,
        [entry("1", ["甲"], ["かぶと", kana_form("こう", [])])],
    )
    (match,) = find_kana_fallback_matches("こう", built)
    assert reading_texts(readings_for(match)) == ["こう"]


def test_entry_with_no_sense_for_the_reading_still_matches(
    tmp_path: Path,
) -> None:
    # The fallback finds entries; it lists no senses for this one.
    built = build(
        tmp_path,
        [
            entry(
                "1",
                ["甲"],
                ["こう", "かぶと"],
                [sense("a", applies_to_kana=["かぶと"])],
            )
        ],
    )
    (match,) = find_kana_fallback_matches("こう", built)
    assert senses_for(match, "こう") == ()
