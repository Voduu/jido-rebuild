"""Tests for the suffix fallback for する and な (design doc 4.2).

The golden examples come from the committed extract. The edge cases
use small made-up files written to tmp_path.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from jido.lookup.index import LookupIndexes, build_indexes
from jido.lookup.jmdict import Dictionary, load_jmdict
from jido.lookup.matching import Match, MatchType, find_matches
from jido.lookup.suffix import (
    find_suffix_kana_matches,
    find_suffix_matches,
    is_adjectival_noun_code,
    is_suru_verb_code,
    keep_matches_with_suffix_code,
    split_suffix,
)

BENKYOU_ID = "1512670"  # 勉強: n, vs
YUUKOUTEKI_ID = "1540120"  # 友好的: adj-na
GAKKOU_ID = "1206730"  # 学校 / がっこう: n
OISHII_ID = "1486650"  # 美味しい / おいしい: adj-i, uk

# The suru-verb codes in the extract's tags table.
SURU_VERB_CODES_IN_TAGS = ["vs", "vs-c", "vs-i", "vs-s"]


def ids(matches: tuple[Match, ...]) -> list[str]:
    return [match.entry.id for match in matches]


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
    codes: list[str],
    applies_to_kanji: list[str] | None = None,
    applies_to_kana: list[str] | None = None,
    misc: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "partOfSpeech": codes,
        "appliesToKanji": ["*"]
        if applies_to_kanji is None
        else applies_to_kanji,
        "appliesToKana": ["*"] if applies_to_kana is None else applies_to_kana,
        "misc": [] if misc is None else misc,
        "gloss": [{"lang": "eng", "text": "thing"}],
    }


def entry(
    entry_id: str,
    kanji: list[str],
    kana: list[dict[str, Any] | str],
    senses: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "id": entry_id,
        "kanji": [
            {"common": False, "text": text, "tags": []} for text in kanji
        ],
        "kana": [
            kana_form(form) if isinstance(form, str) else form for form in kana
        ],
        "sense": senses,
    }


def build(tmp_path: Path, entries: list[dict[str, Any]]) -> LookupIndexes:
    data = {
        "version": "9.9.9",
        "languages": ["eng"],
        "commonOnly": False,
        "dictDate": "2000-01-01",
        "tags": {},
        "words": entries,
    }
    path = tmp_path / "jmdict.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return build_indexes(load_jmdict(path))


# ---------------------------------------------------------------------
# split_suffix
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        ("勉強する", ("勉強", "する")),
        ("便利な", ("便利", "な")),
        ("勉強するな", ("勉強する", "な")),  # one suffix only
        ("べんきょうする", ("べんきょう", "する")),  # kana stem
        ("きれいな", ("きれい", "な")),
        ("なな", ("な", "な")),  # the stem may itself be な
        ("するする", ("する", "する")),
        ("Xする", ("X", "する")),  # one-character stem
        ("勉強 する", ("勉強 ", "する")),  # whitespace is kept
    ],
)
def test_split_suffix_removes_one_suffix(
    typed: str, expected: tuple[str, str]
) -> None:
    assert split_suffix(typed) == expected


@pytest.mark.parametrize(
    "typed",
    [
        "友好的",  # no suffix
        "する",  # stem would be empty
        "な",
        "",
        "成る",
        "なる",  # ends in なる, not な
        "勉強なる",
        "勉強す",  # only part of する
        "勉強る",
        "勉強ナ",  # katakana ナ is not the suffix
        "勉強スル",
        "勉強する ",  # trailing space: the caller trims
        "勉強な\n",
        "ながい",  # な at the start only
    ],
)
def test_split_suffix_gives_none(typed: str) -> None:
    assert split_suffix(typed) is None


# ---------------------------------------------------------------------
# Code checks
# ---------------------------------------------------------------------


def test_extract_tags_have_the_expected_suru_verb_codes(
    jmdict_extract: Dictionary,
) -> None:
    found = sorted(
        code
        for code in jmdict_extract.tags
        if code == "vs" or code.startswith("vs-")
    )
    assert found == SURU_VERB_CODES_IN_TAGS


@pytest.mark.parametrize("code", SURU_VERB_CODES_IN_TAGS)
def test_suru_verb_codes_count(code: str) -> None:
    assert is_suru_verb_code(code) is True


@pytest.mark.parametrize(
    "code", ["v5s", "vt", "vi", "n", "adj-na", "v5su", "VS", "vs ", "", "s"]
)
def test_other_codes_are_not_suru_verb_codes(code: str) -> None:
    assert is_suru_verb_code(code) is False


def test_adjectival_noun_code() -> None:
    assert is_adjectival_noun_code("adj-na") is True
    for code in ["adj-no", "adj-i", "adj-nari", "n", "vs", "ADJ-NA", ""]:
        assert is_adjectival_noun_code(code) is False


# ---------------------------------------------------------------------
# The extract
# ---------------------------------------------------------------------


def test_benkyou_suru_gives_the_matches_of_benkyou(
    indexes: LookupIndexes,
) -> None:
    matches = find_suffix_matches("勉強する", indexes)
    assert matches == find_matches("勉強", indexes)
    assert ids(matches) == [BENKYOU_ID]
    assert [match.typed_form for match in matches] == ["勉強"]
    assert matches[0].match_type is MatchType.PRIMARY_FORM


def test_yuukouteki_na_gives_yuukouteki(indexes: LookupIndexes) -> None:
    matches = find_suffix_matches("友好的な", indexes)
    assert ids(matches) == [YUUKOUTEKI_ID]
    assert matches[0].typed_form == "友好的"


def test_gakkou_suru_gives_nothing(indexes: LookupIndexes) -> None:
    # 学校 matches as a stem, but has no vs code.
    assert find_matches("学校", indexes) != ()
    assert find_suffix_matches("学校する", indexes) == ()


def test_benkyou_na_gives_nothing(indexes: LookupIndexes) -> None:
    # 勉強 matches as a stem, but has no adj-na code.
    assert find_matches("勉強", indexes) != ()
    assert find_suffix_matches("勉強な", indexes) == ()


def test_yuukouteki_suru_gives_nothing(indexes: LookupIndexes) -> None:
    assert find_suffix_matches("友好的する", indexes) == ()


def test_word_without_suffix_gives_nothing(indexes: LookupIndexes) -> None:
    # The fallback never looks up the full typed string.
    assert find_matches("友好的", indexes) != ()
    assert find_suffix_matches("友好的", indexes) == ()
    assert find_suffix_matches("勉強", indexes) == ()


@pytest.mark.parametrize(
    "typed", ["世界文化遺産する", "世界文化遺産な", "する", "な", ""]
)
def test_unknown_stem_or_no_stem_gives_nothing(
    indexes: LookupIndexes, typed: str
) -> None:
    assert find_suffix_matches(typed, indexes) == ()


def test_double_suffix_is_not_stripped_twice(indexes: LookupIndexes) -> None:
    # 勉強するな looks up 勉強する, which is not an entry.
    assert find_suffix_matches("勉強するな", indexes) == ()


def test_kana_stem_with_kanji_entry_gives_nothing(
    indexes: LookupIndexes,
) -> None:
    # べんきょう is a reading of 勉強, which has no uk sense, so the
    # kana stem has no first-lookup match.
    assert find_suffix_matches("べんきょうする", indexes) == ()


def test_usually_kana_stem_without_code_gives_nothing(
    indexes: LookupIndexes,
) -> None:
    # おいしい matches as usually kana, but is adj-i.
    assert ids(find_matches("おいしい", indexes)) == [OISHII_ID]
    assert find_suffix_matches("おいしいな", indexes) == ()


def test_results_are_tuples(indexes: LookupIndexes) -> None:
    assert isinstance(find_suffix_matches("勉強する", indexes), tuple)
    assert isinstance(find_suffix_matches("学校する", indexes), tuple)
    assert isinstance(find_suffix_matches("学校", indexes), tuple)


# ---------------------------------------------------------------------
# Made-up data: codes
# ---------------------------------------------------------------------


@pytest.mark.parametrize("code", SURU_VERB_CODES_IN_TAGS)
def test_each_suru_verb_code_counts_for_suru(
    tmp_path: Path, code: str
) -> None:
    built = build(tmp_path, [entry("1", ["甲"], ["こう"], [sense([code])])])
    assert ids(find_suffix_matches("甲する", built)) == ["1"]


@pytest.mark.parametrize("code", SURU_VERB_CODES_IN_TAGS)
def test_suru_verb_code_does_not_count_for_na(
    tmp_path: Path, code: str
) -> None:
    built = build(tmp_path, [entry("1", ["甲"], ["こう"], [sense([code])])])
    assert find_suffix_matches("甲な", built) == ()


@pytest.mark.parametrize("code", ["adj-no", "adj-i", "n", "vs", "adj-t"])
def test_other_code_does_not_count_for_na(tmp_path: Path, code: str) -> None:
    built = build(tmp_path, [entry("1", ["甲"], ["こう"], [sense([code])])])
    assert find_suffix_matches("甲な", built) == ()


@pytest.mark.parametrize("code", ["v5s", "v1", "vt", "n", "adj-na", "vk"])
def test_other_code_does_not_count_for_suru(tmp_path: Path, code: str) -> None:
    built = build(tmp_path, [entry("1", ["甲"], ["こう"], [sense([code])])])
    assert find_suffix_matches("甲する", built) == ()


def test_code_on_a_later_sense_counts(tmp_path: Path) -> None:
    built = build(
        tmp_path,
        [entry("1", ["甲"], ["こう"], [sense(["n"]), sense(["n", "vs"])])],
    )
    assert ids(find_suffix_matches("甲する", built)) == ["1"]


def test_code_among_several_codes_counts(tmp_path: Path) -> None:
    built = build(
        tmp_path,
        [entry("1", ["甲"], ["こう"], [sense(["n", "adj-na", "adj-no"])])],
    )
    assert ids(find_suffix_matches("甲な", built)) == ["1"]


def test_codes_are_checked_per_sense_not_by_name_alone(
    tmp_path: Path,
) -> None:
    # A gloss or misc text that mentions vs is not a code.
    built = build(
        tmp_path,
        [entry("1", ["甲"], ["こう"], [sense(["n"], misc=["vs"])])],
    )
    assert find_suffix_matches("甲する", built) == ()


# ---------------------------------------------------------------------
# Made-up data: restrictions
# ---------------------------------------------------------------------


def test_code_on_a_sense_for_another_kanji_form_does_not_count(
    tmp_path: Path,
) -> None:
    built = build(
        tmp_path,
        [
            entry(
                "1",
                ["甲", "乙"],
                ["こう"],
                [sense(["n"]), sense(["vs"], applies_to_kanji=["乙"])],
            )
        ],
    )
    assert find_suffix_matches("甲する", built) == ()
    assert ids(find_suffix_matches("乙する", built)) == ["1"]


def test_code_on_a_sense_for_an_unoffered_reading_does_not_count(
    tmp_path: Path,
) -> None:
    # The vs sense applies only to おつ, and おつ applies only to 乙,
    # so for 甲 no offered reading lists that sense.
    built = build(
        tmp_path,
        [
            entry(
                "1",
                ["甲", "乙"],
                [kana_form("こう", ["甲"]), kana_form("おつ", ["乙"])],
                [sense(["n"]), sense(["vs"], applies_to_kana=["おつ"])],
            )
        ],
    )
    assert find_suffix_matches("甲する", built) == ()
    assert ids(find_suffix_matches("乙する", built)) == ["1"]


def test_code_on_a_sense_for_one_offered_reading_counts(
    tmp_path: Path,
) -> None:
    # Listed for at least one offered reading is enough.
    built = build(
        tmp_path,
        [
            entry(
                "1",
                ["甲"],
                ["こう", "かぶと"],
                [sense(["n"]), sense(["vs"], applies_to_kana=["かぶと"])],
            )
        ],
    )
    assert ids(find_suffix_matches("甲する", built)) == ["1"]


def test_entry_with_no_offered_reading_does_not_count(
    tmp_path: Path,
) -> None:
    built = build(
        tmp_path,
        [entry("1", ["甲"], [kana_form("こう", [])], [sense(["vs"])])],
    )
    assert find_suffix_matches("甲する", built) == ()


def test_code_on_untagged_sense_of_usually_kana_entry_does_not_count(
    tmp_path: Path,
) -> None:
    # For a usually-kana match only the uk senses are listed.
    built = build(
        tmp_path,
        [
            entry(
                "1",
                ["甲"],
                ["こう"],
                [sense(["n"], misc=["uk"]), sense(["vs"])],
            )
        ],
    )
    assert find_suffix_matches("こうする", built) == ()


def test_code_on_uk_sense_of_usually_kana_entry_counts(
    tmp_path: Path,
) -> None:
    built = build(
        tmp_path,
        [entry("1", ["甲"], ["こう"], [sense(["n", "vs"], misc=["uk"])])],
    )
    matches = find_suffix_matches("こうする", built)
    assert ids(matches) == ["1"]
    assert matches[0].match_type is MatchType.USUALLY_KANA
    assert matches[0].typed_form == "こう"


# ---------------------------------------------------------------------
# Made-up data: kana stems and order
# ---------------------------------------------------------------------


def test_kana_stem_of_kanji_entry_without_uk_gives_nothing(
    tmp_path: Path,
) -> None:
    # The entry is neither kana-only nor usually kana.
    built = build(tmp_path, [entry("1", ["甲"], ["こう"], [sense(["vs"])])])
    assert find_suffix_matches("こうする", built) == ()


def test_kana_stem_of_kana_only_entry_counts(tmp_path: Path) -> None:
    built = build(tmp_path, [entry("1", [], ["ルート"], [sense(["n", "vs"])])])
    matches = find_suffix_matches("ルートする", built)
    assert ids(matches) == ["1"]
    assert matches[0].match_type is MatchType.KANA_ONLY_ENTRY


def test_only_entries_with_the_code_are_kept_in_file_order(
    tmp_path: Path,
) -> None:
    built = build(
        tmp_path,
        [
            entry("30", ["甲"], ["こう"], [sense(["vs"])]),
            entry("10", ["甲"], ["かぶと"], [sense(["n"])]),
            entry(
                "20", ["乙", "甲"], ["おつ"], [sense(["n"]), sense(["vs-i"])]
            ),
        ],
    )
    matches = find_suffix_matches("甲する", built)
    assert ids(matches) == ["30", "20"]
    assert [match.match_type for match in matches] == [
        MatchType.PRIMARY_FORM,
        MatchType.ALTERNATE_FORM,
    ]


def test_stem_match_keeps_the_stem_as_typed_form(tmp_path: Path) -> None:
    built = build(
        tmp_path, [entry("1", ["甲"], ["こう"], [sense(["adj-na"])])]
    )
    (match,) = find_suffix_matches("甲な", built)
    assert match.typed_form == "甲"
    assert split_suffix("甲な") == ("甲", "な")


def test_full_string_entry_is_not_looked_up(tmp_path: Path) -> None:
    # An entry spelled with the suffix is the caller's first lookup,
    # not this fallback's.
    built = build(
        tmp_path,
        [
            entry("1", ["甲する"], ["こうする"], [sense(["vs-s"])]),
            entry("2", ["甲"], ["こう"], [sense(["n"])]),
        ],
    )
    assert find_suffix_matches("甲する", built) == ()


# ---------------------------------------------------------------------
# keep_matches_with_suffix_code
# ---------------------------------------------------------------------


def test_keep_matches_with_suffix_code_filters_by_suffix(
    indexes: LookupIndexes,
) -> None:
    benkyou = find_matches("勉強", indexes)
    yuukouteki = find_matches("友好的", indexes)
    both = benkyou + yuukouteki
    assert keep_matches_with_suffix_code(both, "する") == benkyou
    assert keep_matches_with_suffix_code(both, "な") == yuukouteki


def test_keep_matches_with_suffix_code_keeps_order_and_empty(
    tmp_path: Path,
) -> None:
    built = build(
        tmp_path,
        [
            entry("3", ["甲"], ["こう"], [sense(["vs"])]),
            entry("1", ["甲"], ["かぶと"], [sense(["n"])]),
            entry("2", ["乙", "甲"], ["おつ"], [sense(["vs-s"])]),
        ],
    )
    matches = find_matches("甲", built)
    kept = keep_matches_with_suffix_code(matches, "する")
    assert ids(kept) == ["3", "2"]
    assert keep_matches_with_suffix_code((), "する") == ()
    assert keep_matches_with_suffix_code(matches, "な") == ()


# ---------------------------------------------------------------------
# find_suffix_kana_matches: the extract
# ---------------------------------------------------------------------


def test_benkyou_kana_suru_finds_benkyou(indexes: LookupIndexes) -> None:
    # The first lookup misses べんきょう (no uk sense); the kana
    # fallback on the stem finds it, and it has a vs code.
    assert find_suffix_matches("べんきょうする", indexes) == ()
    matches = find_suffix_kana_matches("べんきょうする", indexes)
    assert ids(matches) == [BENKYOU_ID]
    assert matches[0].match_type is MatchType.KANA_FALLBACK
    assert matches[0].typed_form == "べんきょう"


def test_benkyou_kana_na_gives_nothing(indexes: LookupIndexes) -> None:
    assert find_suffix_kana_matches("べんきょうな", indexes) == ()


def test_gakkou_kana_suru_gives_nothing(indexes: LookupIndexes) -> None:
    # The kana index finds 学校, which has no vs code.
    assert [entry.id for entry in indexes.find_kana("がっこう")] == [GAKKOU_ID]
    assert find_suffix_kana_matches("がっこうする", indexes) == ()


@pytest.mark.parametrize(
    "typed",
    [
        "勉強する",  # stem is kanji: step 2's case, not this one
        "友好的な",
        "べんきょう",  # no suffix
        "する",  # no stem
        "な",
        "",
        "べんきょうするな",  # stem べんきょうする has no entry
        "ぬぬぬする",
        "べんきょう する",  # stem ends in a space
    ],
)
def test_suffix_kana_gives_nothing(indexes: LookupIndexes, typed: str) -> None:
    assert find_suffix_kana_matches(typed, indexes) == ()


def test_suffix_kana_results_are_tuples(indexes: LookupIndexes) -> None:
    found = find_suffix_kana_matches("べんきょうする", indexes)
    assert isinstance(found, tuple)
    assert isinstance(find_suffix_kana_matches("勉強する", indexes), tuple)


# ---------------------------------------------------------------------
# find_suffix_kana_matches: made-up data
# ---------------------------------------------------------------------


def kenka_entries() -> list[dict[str, Any]]:
    """Return three けんか entries, shaped like 喧嘩, 献花, 鹸化."""
    return [
        entry("1257040", ["喧嘩"], ["けんか"], [sense(["n", "vs", "vi"])]),
        entry("1630770", ["献花"], ["けんか"], [sense(["n", "vs", "vi"])]),
        entry("2190740", ["鹸化"], ["けんか"], [sense(["n", "vs", "vi"])]),
    ]


def test_kenka_suru_gives_three_entries_in_file_order(
    tmp_path: Path,
) -> None:
    built = build(tmp_path, kenka_entries())
    assert find_suffix_matches("けんかする", built) == ()
    matches = find_suffix_kana_matches("けんかする", built)
    assert ids(matches) == ["1257040", "1630770", "2190740"]
    assert [match.match_type for match in matches] == [
        MatchType.KANA_FALLBACK
    ] * 3
    assert {match.typed_form for match in matches} == {"けんか"}


def test_kegen_na_gives_one_entry(tmp_path: Path) -> None:
    built = build(
        tmp_path,
        [
            entry("1200380", ["怪訝"], ["けげん"], [sense(["adj-na"])]),
            entry("9", ["化外"], ["けがい"], [sense(["adj-na"])]),
        ],
    )
    matches = find_suffix_kana_matches("けげんな", built)
    assert ids(matches) == ["1200380"]
    assert matches[0].typed_form == "けげん"


def test_kana_stem_entries_without_vs_give_nothing(tmp_path: Path) -> None:
    built = build(
        tmp_path,
        [
            entry("1", ["甲"], ["こう"], [sense(["n"])]),
            entry("2", ["乙"], ["こう"], [sense(["adj-na"]), sense(["v5s"])]),
        ],
    )
    assert find_suffix_kana_matches("こうする", built) == ()


def test_only_kana_entries_with_the_code_are_kept(tmp_path: Path) -> None:
    built = build(
        tmp_path,
        [
            entry("1", ["甲"], ["こう"], [sense(["n"])]),
            entry("2", ["乙"], ["こう"], [sense(["n"]), sense(["vs"])]),
            entry("3", ["丙"], ["こう"], [sense(["adj-na"])]),
            entry("4", [], ["こう"], [sense(["vs-i"])]),
        ],
    )
    assert ids(find_suffix_kana_matches("こうする", built)) == ["2", "4"]
    assert ids(find_suffix_kana_matches("こうな", built)) == ["3"]


@pytest.mark.parametrize("code", SURU_VERB_CODES_IN_TAGS)
def test_each_suru_verb_code_counts_for_kana_suru(
    tmp_path: Path, code: str
) -> None:
    built = build(tmp_path, [entry("1", ["甲"], ["こう"], [sense([code])])])
    assert ids(find_suffix_kana_matches("こうする", built)) == ["1"]
    assert find_suffix_kana_matches("こうな", built) == ()


def test_kana_stem_code_needs_no_uk(tmp_path: Path) -> None:
    # The first-lookup stem rule lists only uk senses; the kana
    # fallback lists all senses for the reading.
    built = build(
        tmp_path,
        [
            entry(
                "1",
                ["甲"],
                ["こう"],
                [sense(["n"], misc=["uk"]), sense(["vs"])],
            )
        ],
    )
    assert find_suffix_matches("こうする", built) == ()
    assert ids(find_suffix_kana_matches("こうする", built)) == ["1"]


def test_kana_stem_code_on_sense_for_other_reading_does_not_count(
    tmp_path: Path,
) -> None:
    built = build(
        tmp_path,
        [
            entry(
                "1",
                ["甲"],
                ["こう", "かぶと"],
                [sense(["n"]), sense(["vs"], applies_to_kana=["かぶと"])],
            )
        ],
    )
    assert find_suffix_kana_matches("こうする", built) == ()
    assert ids(find_suffix_kana_matches("かぶとする", built)) == ["1"]


def test_kana_stem_code_ignores_applies_to_kanji(tmp_path: Path) -> None:
    # For kana input only applies-to-kana restricts a sense.
    built = build(
        tmp_path,
        [
            entry(
                "1",
                ["甲", "乙"],
                ["こう"],
                [sense(["n"]), sense(["vs"], applies_to_kanji=["乙"])],
            )
        ],
    )
    assert ids(find_suffix_kana_matches("こうする", built)) == ["1"]


def test_kana_stem_is_not_looked_up_with_the_suffix(tmp_path: Path) -> None:
    # An entry read こうする is the whole word, not the stem.
    built = build(
        tmp_path,
        [entry("1", ["甲する"], ["こうする"], [sense(["vs-s"])])],
    )
    assert find_suffix_kana_matches("こうする", built) == ()


def test_katakana_stem_counts(tmp_path: Path) -> None:
    built = build(
        tmp_path, [entry("1", ["甲"], ["コピー"], [sense(["n", "vs"])])]
    )
    matches = find_suffix_kana_matches("コピーする", built)
    assert ids(matches) == ["1"]
    assert matches[0].typed_form == "コピー"
