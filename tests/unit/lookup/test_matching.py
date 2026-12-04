"""Tests for the first lookup and its restrictions (4.2, 14.1).

The golden examples come from the committed extract. The edge cases
use small made-up files written to tmp_path.
"""

import dataclasses
import json
from pathlib import Path
from typing import Any

import pytest

from jido.lookup.index import LookupIndexes, build_indexes
from jido.lookup.jmdict import Dictionary, load_jmdict
from jido.lookup.matching import (
    Match,
    MatchType,
    find_matches,
    readings_for,
    senses_for,
)

NOBORU_ID = "1352570"  # 上る, 登る, 昇る / のぼる
AGARU_ID = "1352290"  # 上がる, 上る, 騰がる, 上ル / あがる
GORAIKOU_ID = "1694160"  # 御来光, ご来光 / ごらいこう
HIRAKU_ID = "1202440"  # 開く / ひらく, ヒラく
AKU_ID = "1586270"  # 開く, 空く, 明く / あく
KYOU_ID = "1579110"  # 今日
ASHITA_ID = "1584660"  # 明日
OISHII_ID = "1486650"  # 美味しい, 旨味しい / おいしい, オイシイ
RUUTO_IDS = ["1143680", "2845986", "2846006"]  # ルート, no kanji
YUUKOUTEKI_ID = "1540120"  # 友好的
BENKYOU_ID = "1512670"  # 勉強
GAKKOU_ID = "1206730"  # 学校, 學校
GOMIBAKO_ID = "1005010"  # ゴミ箱, ごみ箱, ...
USO_WO_TSUKU_ID = "1172440"  # 嘘をつく, ... / うそをつく, ウソをつく

NOBORU_SENSE_COUNT_FOR_UE = 7
AGARU_SENSE_COUNT = 26
HIRAKU_SENSE_COUNT = 16


def ids(matches: tuple[Match, ...]) -> list[str]:
    return [match.entry.id for match in matches]


def types(matches: tuple[Match, ...]) -> list[MatchType]:
    return [match.match_type for match in matches]


def numbers(senses: tuple[Any, ...]) -> list[int]:
    return [sense.number for sense in senses]


def reading_texts(readings: tuple[Any, ...]) -> list[str]:
    return [reading.text for reading in readings]


def only_match(typed: str, indexes: LookupIndexes) -> Match:
    (match,) = find_matches(typed, indexes)
    return match


def match_for(typed: str, entry_id: str, indexes: LookupIndexes) -> Match:
    """Return the match of `typed` with the entry `entry_id`."""
    matches = [
        match
        for match in find_matches(typed, indexes)
        if match.entry.id == entry_id
    ]
    assert len(matches) == 1
    return matches[0]


@pytest.fixture
def indexes(jmdict_extract_indexes: LookupIndexes) -> LookupIndexes:
    return jmdict_extract_indexes


# ---------------------------------------------------------------------
# Helpers for made-up files
# ---------------------------------------------------------------------


def kanji_form(text: str) -> dict[str, Any]:
    return {"common": False, "text": text, "tags": []}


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
        "kanji": [kanji_form(text) for text in kanji],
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
# The extract: an alternate form and its restricted senses
# ---------------------------------------------------------------------


def test_noboru_alternate_form_gives_one_match(
    indexes: LookupIndexes,
) -> None:
    match = only_match("登る", indexes)
    assert match.entry.id == NOBORU_ID
    assert match.match_type is MatchType.ALTERNATE_FORM
    assert match.typed_form == "登る"


def test_noboru_alternate_form_reading_and_one_sense(
    indexes: LookupIndexes,
) -> None:
    match = only_match("登る", indexes)
    assert reading_texts(readings_for(match)) == ["のぼる"]
    senses = senses_for(match, "のぼる")
    assert numbers(senses) == [1]
    assert senses[0].glosses[0] == "to ascend"


def test_noboru_third_form_gives_senses_2_and_4(
    indexes: LookupIndexes,
) -> None:
    match = only_match("昇る", indexes)
    assert match.entry.id == NOBORU_ID
    assert match.match_type is MatchType.ALTERNATE_FORM
    assert numbers(senses_for(match, "のぼる")) == [2, 4]


# ---------------------------------------------------------------------
# The extract: a form shared by two entries
# ---------------------------------------------------------------------


def test_ue_ru_gives_two_matches_in_file_order(
    indexes: LookupIndexes,
) -> None:
    matches = find_matches("上る", indexes)
    assert ids(matches) == [AGARU_ID, NOBORU_ID]
    assert types(matches) == [
        MatchType.ALTERNATE_FORM,
        MatchType.PRIMARY_FORM,
    ]


def test_ue_ru_noboru_entry_has_7_senses_without_sense_4(
    indexes: LookupIndexes,
) -> None:
    match = match_for("上る", NOBORU_ID, indexes)
    senses = senses_for(match, "のぼる")
    assert len(senses) == NOBORU_SENSE_COUNT_FOR_UE
    assert numbers(senses) == [1, 2, 3, 5, 6, 7, 8]


def test_ue_ru_agaru_entry_keeps_all_26_senses(
    indexes: LookupIndexes,
) -> None:
    match = match_for("上る", AGARU_ID, indexes)
    senses = senses_for(match, "あがる")
    assert len(senses) == AGARU_SENSE_COUNT
    assert numbers(senses) == list(range(1, AGARU_SENSE_COUNT + 1))


def test_ue_ru_agaru_entry_keeps_katakana_variant_reading(
    indexes: LookupIndexes,
) -> None:
    # アガる applies to all kanji forms. Hiding katakana variants is
    # the prompt's job (task 9), not this function's.
    match = match_for("上る", AGARU_ID, indexes)
    assert reading_texts(readings_for(match)) == ["あがる", "アガる"]


def test_agaru_primary_form_and_katakana_mixed_form(
    indexes: LookupIndexes,
) -> None:
    assert only_match("上がる", indexes).match_type is MatchType.PRIMARY_FORM
    assert only_match("上ル", indexes).match_type is MatchType.ALTERNATE_FORM
    assert only_match("上ル", indexes).entry.id == AGARU_ID


# ---------------------------------------------------------------------
# The extract: mixed forms
# ---------------------------------------------------------------------


def test_go_raikou_is_an_alternate_form(indexes: LookupIndexes) -> None:
    match = only_match("ご来光", indexes)
    assert match.entry.id == GORAIKOU_ID
    assert match.match_type is MatchType.ALTERNATE_FORM
    assert reading_texts(readings_for(match)) == ["ごらいこう"]


def test_o_raikou_is_the_primary_form(indexes: LookupIndexes) -> None:
    match = only_match("御来光", indexes)
    assert match.entry.id == GORAIKOU_ID
    assert match.match_type is MatchType.PRIMARY_FORM


def test_gomibako_forms(indexes: LookupIndexes) -> None:
    assert only_match("ゴミ箱", indexes).match_type is MatchType.PRIMARY_FORM
    assert only_match("ごみ箱", indexes).match_type is (
        MatchType.ALTERNATE_FORM
    )
    assert only_match("芥箱", indexes).entry.id == GOMIBAKO_ID


def test_uso_wo_tsuku_mixed_form_offers_one_reading(
    indexes: LookupIndexes,
) -> None:
    # ウソをつく has an empty appliesToKanji list, so it applies to no
    # kanji form.
    match = only_match("うそを付く", indexes)
    assert match.entry.id == USO_WO_TSUKU_ID
    assert match.match_type is MatchType.ALTERNATE_FORM
    assert reading_texts(readings_for(match)) == ["うそをつく"]


# ---------------------------------------------------------------------
# The extract: several readings
# ---------------------------------------------------------------------


def test_hiraku_gives_two_entries(indexes: LookupIndexes) -> None:
    matches = find_matches("開く", indexes)
    assert ids(matches) == [HIRAKU_ID, AKU_ID]
    assert types(matches) == [MatchType.PRIMARY_FORM, MatchType.PRIMARY_FORM]


def test_hiraku_entry_reading_excludes_katakana_variant(
    indexes: LookupIndexes,
) -> None:
    # ヒラく has an empty appliesToKanji list.
    match = match_for("開く", HIRAKU_ID, indexes)
    assert reading_texts(readings_for(match)) == ["ひらく"]


def test_aku_entry_reading(indexes: LookupIndexes) -> None:
    match = match_for("開く", AKU_ID, indexes)
    assert reading_texts(readings_for(match)) == ["あく"]


def test_hiraku_entry_keeps_all_senses_for_kanji_input(
    indexes: LookupIndexes,
) -> None:
    match = match_for("開く", HIRAKU_ID, indexes)
    senses = senses_for(match, "ひらく")
    assert numbers(senses) == list(range(1, HIRAKU_SENSE_COUNT + 1))


# ---------------------------------------------------------------------
# The extract: restrictions by reading
# ---------------------------------------------------------------------


def test_kyou_offers_all_four_readings(indexes: LookupIndexes) -> None:
    match = only_match("今日", indexes)
    assert match.entry.id == KYOU_ID
    assert reading_texts(readings_for(match)) == [
        "きょう",
        "こんにち",
        "こんち",
        "こんじつ",
    ]


@pytest.mark.parametrize(
    ("reading", "expected"),
    [
        ("きょう", [1]),
        ("こんにち", [1, 2]),
        ("こんち", [1]),
        ("こんじつ", [1]),
    ],
)
def test_kyou_senses_depend_on_reading(
    indexes: LookupIndexes, reading: str, expected: list[int]
) -> None:
    match = only_match("今日", indexes)
    assert numbers(senses_for(match, reading)) == expected


@pytest.mark.parametrize(
    ("reading", "expected"),
    [
        ("あした", [1]),
        ("あす", [1, 2]),
        ("みょうにち", [1]),
    ],
)
def test_ashita_senses_depend_on_reading(
    indexes: LookupIndexes, reading: str, expected: list[int]
) -> None:
    match = only_match("明日", indexes)
    assert match.entry.id == ASHITA_ID
    assert numbers(senses_for(match, reading)) == expected


# ---------------------------------------------------------------------
# The extract: kana input
# ---------------------------------------------------------------------


def test_oishii_is_usually_kana(indexes: LookupIndexes) -> None:
    match = only_match("おいしい", indexes)
    assert match.entry.id == OISHII_ID
    assert match.match_type is MatchType.USUALLY_KANA
    assert match.typed_form == "おいしい"


def test_oishii_reading_is_the_typed_kana(indexes: LookupIndexes) -> None:
    match = only_match("おいしい", indexes)
    assert reading_texts(readings_for(match)) == ["おいしい"]


def test_oishii_senses_all_carry_uk(indexes: LookupIndexes) -> None:
    match = only_match("おいしい", indexes)
    senses = senses_for(match, "おいしい")
    assert numbers(senses) == [1, 2]
    assert all("uk" in sense.misc for sense in senses)


def test_oishii_katakana_variant_is_usually_kana(
    indexes: LookupIndexes,
) -> None:
    # オイシイ is a kana text of the entry. It is not hidden here.
    match = only_match("オイシイ", indexes)
    assert match.entry.id == OISHII_ID
    assert match.match_type is MatchType.USUALLY_KANA
    assert reading_texts(readings_for(match)) == ["オイシイ"]


def test_noboru_kana_gives_no_match(indexes: LookupIndexes) -> None:
    # Entry 1352570 has kanji forms and no uk sense. The kana
    # fallback (task 8) handles it.
    assert find_matches("のぼる", indexes) == ()


def test_aku_kana_gives_no_match(indexes: LookupIndexes) -> None:
    assert find_matches("あく", indexes) == ()


def test_hiraku_kana_matches_through_its_one_uk_sense(
    indexes: LookupIndexes,
) -> None:
    # Entry 1202440 has uk on sense 16 only, so ひらく matches it as
    # usually kana, and only that sense is listed.
    match = only_match("ひらく", indexes)
    assert match.entry.id == HIRAKU_ID
    assert match.match_type is MatchType.USUALLY_KANA
    assert numbers(senses_for(match, "ひらく")) == [16]


def test_ruuto_gives_three_kana_only_entries(indexes: LookupIndexes) -> None:
    matches = find_matches("ルート", indexes)
    assert ids(matches) == RUUTO_IDS
    assert types(matches) == [MatchType.KANA_ONLY_ENTRY] * len(RUUTO_IDS)


def test_ruuto_entries_keep_all_senses(indexes: LookupIndexes) -> None:
    matches = find_matches("ルート", indexes)
    sense_numbers = [numbers(senses_for(match, "ルート")) for match in matches]
    assert sense_numbers == [[1, 2], [1, 2, 3], [1]]
    for match in matches:
        assert reading_texts(readings_for(match)) == ["ルート"]


# ---------------------------------------------------------------------
# The extract: single matches and no match
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("typed", "entry_id"),
    [
        ("友好的", YUUKOUTEKI_ID),
        ("勉強", BENKYOU_ID),
        ("学校", GAKKOU_ID),
    ],
)
def test_kanji_words_give_one_primary_match(
    indexes: LookupIndexes, typed: str, entry_id: str
) -> None:
    match = only_match(typed, indexes)
    assert match.entry.id == entry_id
    assert match.match_type is MatchType.PRIMARY_FORM


def test_old_form_of_gakkou_is_alternate(indexes: LookupIndexes) -> None:
    match = only_match("學校", indexes)
    assert match.entry.id == GAKKOU_ID
    assert match.match_type is MatchType.ALTERNATE_FORM


@pytest.mark.parametrize(
    "typed",
    [
        "世界文化遺産",
        "",
        "勉強する",  # the suffix fallback is task 7
        "友好的な",
        "登る ",
        "ﾙｰﾄ",  # half-width katakana is not kana input
    ],
)
def test_unknown_input_gives_no_match(
    indexes: LookupIndexes, typed: str
) -> None:
    assert find_matches(typed, indexes) == ()


def test_matches_are_tuples(indexes: LookupIndexes) -> None:
    assert isinstance(find_matches("上る", indexes), tuple)
    assert isinstance(find_matches("世界文化遺産", indexes), tuple)
    match = only_match("今日", indexes)
    assert isinstance(readings_for(match), tuple)
    assert isinstance(senses_for(match, "きょう"), tuple)


def test_match_holds_the_loaded_entry(
    jmdict_extract: Dictionary, indexes: LookupIndexes
) -> None:
    assert only_match("登る", indexes).entry is jmdict_extract.entry(NOBORU_ID)


def test_match_is_frozen(indexes: LookupIndexes) -> None:
    match = only_match("登る", indexes)
    with pytest.raises(dataclasses.FrozenInstanceError):
        match.typed_form = "上る"  # type: ignore[misc]


def test_extract_tags_have_no_wikipedia_code(
    jmdict_extract: Dictionary,
) -> None:
    # Design 4.3 mentions "Wikipedia definition" senses. The tags
    # table has no such code, so no rule excludes them.
    descriptions = " ".join(jmdict_extract.tags.values()).lower()
    assert "wikipedia" not in descriptions


@pytest.mark.parametrize(
    ("match_type", "is_kana"),
    [
        (MatchType.PRIMARY_FORM, False),
        (MatchType.ALTERNATE_FORM, False),
        (MatchType.KANA_ONLY_ENTRY, True),
        (MatchType.USUALLY_KANA, True),
        (MatchType.KANA_FALLBACK, True),
    ],
)
def test_is_kana_input_follows_match_type(
    indexes: LookupIndexes, match_type: MatchType, is_kana: bool
) -> None:
    match = only_match("登る", indexes)
    assert Match(match.entry, "x", match_type).is_kana_input is is_kana


def test_match_type_values_follow_the_return_shape() -> None:
    # Design 4.2 names the match type "alternate_form".
    assert MatchType.ALTERNATE_FORM.value == "alternate_form"
    assert MatchType.PRIMARY_FORM.value == "primary_form"


def test_kana_fallback_match_type_value() -> None:
    assert MatchType.KANA_FALLBACK.value == "kana_fallback"


# ---------------------------------------------------------------------
# Made-up data: kanji input
# ---------------------------------------------------------------------


def test_kanji_string_in_kana_text_only_is_no_kanji_match(
    tmp_path: Path,
) -> None:
    # The written-form index holds kana texts too, so 乙 is found
    # there, but the entry does not list it as a kanji text.
    built = build(tmp_path, [entry("1", ["甲"], ["乙"])])
    assert built.find_written_form("乙") != ()
    assert find_matches("乙", built) == ()


def test_mixed_string_in_kana_text_only_is_no_kanji_match(
    tmp_path: Path,
) -> None:
    built = build(tmp_path, [entry("1", [], ["ルートA"])])
    assert find_matches("ルートA", built) == ()


def test_first_kanji_text_is_primary_and_others_alternate(
    tmp_path: Path,
) -> None:
    built = build(tmp_path, [entry("1", ["甲", "乙", "丙"], ["こう"])])
    assert types(find_matches("甲", built)) == [MatchType.PRIMARY_FORM]
    assert types(find_matches("乙", built)) == [MatchType.ALTERNATE_FORM]
    assert types(find_matches("丙", built)) == [MatchType.ALTERNATE_FORM]


def test_first_kanji_text_listed_twice_is_one_primary_match(
    tmp_path: Path,
) -> None:
    built = build(tmp_path, [entry("1", ["甲", "乙", "甲"], ["こう"])])
    assert types(find_matches("甲", built)) == [MatchType.PRIMARY_FORM]


def test_kanji_matches_keep_file_order(tmp_path: Path) -> None:
    built = build(
        tmp_path,
        [
            entry("30", ["乙", "甲"], ["おつ"]),
            entry("10", ["丙"], ["へい"]),
            entry("20", ["甲"], ["こう"]),
            entry("5", ["丁", "甲"], ["てい"]),
        ],
    )
    matches = find_matches("甲", built)
    assert ids(matches) == ["30", "20", "5"]
    assert types(matches) == [
        MatchType.ALTERNATE_FORM,
        MatchType.PRIMARY_FORM,
        MatchType.ALTERNATE_FORM,
    ]


def test_kanji_text_that_is_all_kana_is_looked_up_as_kana(
    tmp_path: Path,
) -> None:
    # A kanji text made only of kana is kana input, so it goes to
    # the kana index and the kana rules decide.
    built = build(tmp_path, [entry("1", ["ごみ"], ["ごみ"])])
    assert find_matches("ごみ", built) == ()
    usually_kana = build(
        tmp_path, [entry("1", ["ごみ"], ["ごみ"], [sense("x", misc=["uk"])])]
    )
    assert types(find_matches("ごみ", usually_kana)) == [
        MatchType.USUALLY_KANA
    ]


# ---------------------------------------------------------------------
# Made-up data: readings
# ---------------------------------------------------------------------


def test_readings_for_kanji_input_follow_applies_to_kanji(
    tmp_path: Path,
) -> None:
    built = build(
        tmp_path,
        [
            entry(
                "1",
                ["甲", "乙"],
                [
                    kana_form("すべて", ["*"]),
                    kana_form("こう", ["甲"]),
                    kana_form("おつ", ["乙"]),
                    kana_form("りょう", ["乙", "甲"]),
                    kana_form("なし", []),
                ],
            )
        ],
    )
    first = only_match("甲", built)
    second = only_match("乙", built)
    assert reading_texts(readings_for(first)) == ["すべて", "こう", "りょう"]
    assert reading_texts(readings_for(second)) == ["すべて", "おつ", "りょう"]


def test_reading_with_empty_applies_to_kanji_is_for_kana_input_only(
    tmp_path: Path,
) -> None:
    built = build(
        tmp_path,
        [
            entry(
                "1",
                ["甲"],
                ["こう", kana_form("カタ", [])],
                [sense("x", misc=["uk"])],
            )
        ],
    )
    kanji_match = only_match("甲", built)
    assert reading_texts(readings_for(kanji_match)) == ["こう"]
    kana_match = only_match("カタ", built)
    assert kana_match.match_type is MatchType.USUALLY_KANA
    assert reading_texts(readings_for(kana_match)) == ["カタ"]


def test_readings_for_kana_input_are_the_typed_kana(tmp_path: Path) -> None:
    built = build(tmp_path, [entry("1", [], ["ああ", "あー", "アア"])])
    match = only_match("あー", built)
    assert reading_texts(readings_for(match)) == ["あー"]


def test_kanji_input_with_no_applicable_reading_gives_none(
    tmp_path: Path,
) -> None:
    built = build(
        tmp_path, [entry("1", ["甲", "乙"], [kana_form("こう", ["甲"])])]
    )
    assert readings_for(only_match("乙", built)) == ()


# ---------------------------------------------------------------------
# Made-up data: senses for kanji input
# ---------------------------------------------------------------------


def test_sense_for_other_kanji_forms_only_is_dropped(tmp_path: Path) -> None:
    built = build(
        tmp_path,
        [
            entry(
                "1",
                ["甲", "乙", "丙"],
                ["こう"],
                [
                    sense("all"),
                    sense("other forms", applies_to_kanji=["乙", "丙"]),
                    sense("this form", applies_to_kanji=["甲"]),
                ],
            )
        ],
    )
    senses = senses_for(only_match("甲", built), "こう")
    assert numbers(senses) == [1, 3]


def test_sense_for_other_reading_is_dropped(tmp_path: Path) -> None:
    built = build(
        tmp_path,
        [
            entry(
                "1",
                ["甲"],
                ["こう", "かぶと"],
                [
                    sense("all"),
                    sense("kou only", applies_to_kana=["こう"]),
                    sense("kabuto only", applies_to_kana=["かぶと"]),
                ],
            )
        ],
    )
    match = only_match("甲", built)
    assert numbers(senses_for(match, "こう")) == [1, 2]
    assert numbers(senses_for(match, "かぶと")) == [1, 3]


def test_kanji_input_sense_needs_both_restrictions(tmp_path: Path) -> None:
    built = build(
        tmp_path,
        [
            entry(
                "1",
                ["甲", "乙"],
                ["こう", "おつ"],
                [
                    sense("both", ["甲"], ["こう"]),
                    sense("kanji only", ["甲"], ["おつ"]),
                    sense("kana only", ["乙"], ["こう"]),
                    sense("neither", ["乙"], ["おつ"]),
                ],
            )
        ],
    )
    assert numbers(senses_for(only_match("甲", built), "こう")) == [1]


def test_sense_with_empty_applies_to_lists_applies_to_nothing(
    tmp_path: Path,
) -> None:
    built = build(
        tmp_path,
        [
            entry(
                "1",
                ["甲"],
                ["こう"],
                [sense("all"), sense("none", [], []), sense("x", ["*"], [])],
            )
        ],
    )
    assert numbers(senses_for(only_match("甲", built), "こう")) == [1]


def test_kanji_input_ignores_uk_tag(tmp_path: Path) -> None:
    # The uk filter applies only to a usually-kana match.
    built = build(
        tmp_path,
        [entry("1", ["甲"], ["こう"], [sense("a"), sense("b", misc=["uk"])])],
    )
    assert numbers(senses_for(only_match("甲", built), "こう")) == [1, 2]


def test_sense_numbers_keep_dictionary_numbering(tmp_path: Path) -> None:
    senses = [
        sense(str(number), applies_to_kanji=["甲"] if number % 2 else ["乙"])
        for number in range(1, 7)
    ]
    built = build(tmp_path, [entry("1", ["甲", "乙"], ["こう"], senses)])
    assert numbers(senses_for(only_match("甲", built), "こう")) == [1, 3, 5]
    assert numbers(senses_for(only_match("乙", built), "こう")) == [2, 4, 6]


# ---------------------------------------------------------------------
# Made-up data: kana input
# ---------------------------------------------------------------------


def test_kana_input_needs_no_kanji_or_a_uk_sense(tmp_path: Path) -> None:
    built = build(
        tmp_path,
        [
            entry("1", [], ["かな"]),
            entry("2", ["仮名"], ["かな"]),
            entry(
                "3", ["哉"], ["かな"], [sense("a"), sense("b", misc=["uk"])]
            ),
        ],
    )
    matches = find_matches("かな", built)
    assert ids(matches) == ["1", "3"]
    assert types(matches) == [
        MatchType.KANA_ONLY_ENTRY,
        MatchType.USUALLY_KANA,
    ]


def test_kana_matches_keep_file_order(tmp_path: Path) -> None:
    uk = [sense("x", misc=["uk"])]
    built = build(
        tmp_path,
        [
            entry("30", ["甲"], ["かな"], uk),
            entry("10", [], ["かな"]),
            entry("15", ["乙"], ["かな"]),  # no uk: skipped
            entry("20", ["丙"], ["かな"], uk),
        ],
    )
    assert ids(find_matches("かな", built)) == ["30", "10", "20"]


def test_uk_in_form_tags_does_not_count(tmp_path: Path) -> None:
    # Only a sense's misc list carries uk for this rule.
    form = kana_form("かな")
    form["tags"] = ["uk"]
    built = build(tmp_path, [entry("1", ["仮名"], [form])])
    assert find_matches("かな", built) == ()


def test_usually_kana_keeps_only_uk_senses(tmp_path: Path) -> None:
    built = build(
        tmp_path,
        [
            entry(
                "1",
                ["仮名"],
                ["かな"],
                [
                    sense("a"),
                    sense("b", misc=["uk"]),
                    sense("c", misc=["arch"]),
                    sense("d", misc=["arch", "uk"]),
                ],
            )
        ],
    )
    match = only_match("かな", built)
    assert numbers(senses_for(match, "かな")) == [2, 4]


def test_usually_kana_drops_uk_sense_for_other_reading(
    tmp_path: Path,
) -> None:
    built = build(
        tmp_path,
        [
            entry(
                "1",
                ["仮名"],
                ["かな", "かめい"],
                [
                    sense("a", applies_to_kana=["かな"], misc=["uk"]),
                    sense("b", applies_to_kana=["かめい"], misc=["uk"]),
                ],
            )
        ],
    )
    assert numbers(senses_for(only_match("かな", built), "かな")) == [1]
    assert numbers(senses_for(only_match("かめい", built), "かめい")) == [2]


def test_kana_input_ignores_applies_to_kanji(tmp_path: Path) -> None:
    built = build(
        tmp_path,
        [
            entry(
                "1",
                ["仮名", "仮字"],
                ["かな"],
                [
                    sense("a", applies_to_kanji=["仮字"], misc=["uk"]),
                    sense("b", applies_to_kanji=[], misc=["uk"]),
                ],
            )
        ],
    )
    assert numbers(senses_for(only_match("かな", built), "かな")) == [1, 2]


def test_kana_only_entry_sense_restricted_to_other_kana(
    tmp_path: Path,
) -> None:
    built = build(
        tmp_path,
        [
            entry(
                "1",
                [],
                ["ああ", "あー"],
                [
                    sense("all"),
                    sense("long", applies_to_kana=["あー"]),
                    sense("short", applies_to_kana=["ああ"]),
                ],
            )
        ],
    )
    assert numbers(senses_for(only_match("ああ", built), "ああ")) == [1, 3]
    assert numbers(senses_for(only_match("あー", built), "あー")) == [1, 2]


def test_kana_only_entry_keeps_senses_without_uk(tmp_path: Path) -> None:
    built = build(
        tmp_path,
        [entry("1", [], ["かな"], [sense("a"), sense("b", misc=["uk"])])],
    )
    assert numbers(senses_for(only_match("かな", built), "かな")) == [1, 2]


def test_kana_input_uses_typed_kana_not_reading_argument(
    tmp_path: Path,
) -> None:
    # For kana input the typed kana is the reading, so another
    # reading passed in does not change the senses.
    built = build(
        tmp_path,
        [
            entry(
                "1",
                [],
                ["ああ", "あー"],
                [sense("a"), sense("b", applies_to_kana=["あー"])],
            )
        ],
    )
    match = only_match("ああ", built)
    assert numbers(senses_for(match, "あー")) == [1]


def test_kana_text_in_kanji_list_is_not_a_kana_match(tmp_path: Path) -> None:
    # The kana index holds kana texts only. A kanji text spelled in
    # kana is not in it.
    built = build(
        tmp_path, [entry("1", ["ごみ"], ["じん"], [sense("x", misc=["uk"])])]
    )
    assert find_matches("ごみ", built) == ()


# ---------------------------------------------------------------------
# Made-up data: kana-fallback matches
# ---------------------------------------------------------------------


def fallback_match(built: LookupIndexes, typed: str) -> Match:
    """Return a KANA_FALLBACK match for the one entry with `typed`."""
    (found,) = built.find_kana(typed)
    return Match(found, typed, MatchType.KANA_FALLBACK)


def test_kana_fallback_offers_only_the_typed_reading(tmp_path: Path) -> None:
    built = build(
        tmp_path,
        [entry("1", ["甲"], ["こう", "かぶと", kana_form("きのえ", [])])],
    )
    assert reading_texts(readings_for(fallback_match(built, "かぶと"))) == [
        "かぶと"
    ]
    assert reading_texts(readings_for(fallback_match(built, "きのえ"))) == [
        "きのえ"
    ]


def test_kana_fallback_lists_senses_without_uk_filter(
    tmp_path: Path,
) -> None:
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
    found = fallback_match(built, "こう")
    assert numbers(senses_for(found, "こう")) == [1, 2, 3]
    usually_kana = Match(found.entry, "こう", MatchType.USUALLY_KANA)
    assert numbers(senses_for(usually_kana, "こう")) == [2]


def test_kana_fallback_senses_follow_applies_to_kana_only(
    tmp_path: Path,
) -> None:
    built = build(
        tmp_path,
        [
            entry(
                "1",
                ["甲", "乙"],
                ["こう", "かぶと"],
                [
                    sense("a", applies_to_kana=["かぶと"]),
                    sense("b", applies_to_kanji=["乙"]),
                    sense("c", applies_to_kana=["こう"]),
                    sense("d", applies_to_kana=[]),
                ],
            )
        ],
    )
    found = fallback_match(built, "こう")
    assert numbers(senses_for(found, "こう")) == [2, 3]
    # The reading argument is not used for kana input.
    assert numbers(senses_for(found, "かぶと")) == [2, 3]
