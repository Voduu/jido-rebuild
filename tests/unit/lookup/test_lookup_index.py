"""Tests for the written-form index and the kana index (4.2).

The facts of real entries come from the committed extract. The dedup
and order cases use small made-up files written to tmp_path.
"""

import json
import unicodedata
from pathlib import Path
from typing import Any

import pytest

from jido.lookup.index import LookupIndexes, build_indexes
from jido.lookup.jmdict import Dictionary, load_jmdict

NOBORU_ID = "1352570"  # 上る, 登る, 昇る / のぼる
AGARU_ID = "1352290"  # 上がる, 上る, 騰がる, 上ル / あがる
GORAIKOU_ID = "1694160"  # 御来光, ご来光 / ごらいこう
DOUSHI_DOUSHI_ID = "1452400"  # 同士, entry 2 of どうし (4.2)

DOUSHI_ENTRY_COUNT = 12
RUUTO_ENTRY_COUNT = 3


@pytest.fixture(scope="module")
def indexes(jmdict_extract: Dictionary) -> LookupIndexes:
    return build_indexes(jmdict_extract)


def ids(entries: tuple[Any, ...]) -> list[str]:
    return [entry.id for entry in entries]


# ---------------------------------------------------------------------
# Helpers for made-up files
# ---------------------------------------------------------------------


def make_entry(
    entry_id: str, kanji_texts: list[str], kana_texts: list[str]
) -> dict[str, Any]:
    return {
        "id": entry_id,
        "kanji": [
            {"common": False, "text": text, "tags": []} for text in kanji_texts
        ],
        "kana": [
            {
                "common": False,
                "text": text,
                "tags": [],
                "appliesToKanji": ["*"],
            }
            for text in kana_texts
        ],
        "sense": [
            {
                "partOfSpeech": ["n"],
                "appliesToKanji": ["*"],
                "appliesToKana": ["*"],
                "misc": [],
                "gloss": [{"text": "thing"}],
            }
        ],
    }


def indexes_for(
    tmp_path: Path, entries: list[dict[str, Any]]
) -> LookupIndexes:
    data = {
        "version": "9.9.9",
        "dictDate": "2000-01-01",
        "tags": {},
        "words": entries,
    }
    path = tmp_path / "jmdict.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return build_indexes(load_jmdict(path))


# ---------------------------------------------------------------------
# The extract: written-form index
# ---------------------------------------------------------------------


def test_alternate_kanji_form_finds_its_entry(
    indexes: LookupIndexes,
) -> None:
    assert ids(indexes.find_written_form("登る")) == [NOBORU_ID]


def test_shared_form_gives_entries_in_file_order(
    indexes: LookupIndexes,
) -> None:
    assert ids(indexes.find_written_form("上る")) == [AGARU_ID, NOBORU_ID]


def test_second_kanji_form_with_kana_prefix(
    indexes: LookupIndexes,
) -> None:
    assert ids(indexes.find_written_form("ご来光")) == [GORAIKOU_ID]
    assert ids(indexes.find_written_form("御来光")) == [GORAIKOU_ID]


def test_written_form_index_contains_kana_texts(
    indexes: LookupIndexes,
) -> None:
    # Kana texts are in the written-form index too. Whether a kana
    # match counts (the uk rule) is decided later, not here.
    assert ids(indexes.find_written_form("のぼる")) == [NOBORU_ID]
    assert len(indexes.find_written_form("どうし")) == DOUSHI_ENTRY_COUNT


def test_kana_only_word_is_in_written_form_index(
    indexes: LookupIndexes,
) -> None:
    assert len(indexes.find_written_form("ルート")) == RUUTO_ENTRY_COUNT


def test_katakana_variant_reading_is_indexed(
    indexes: LookupIndexes,
) -> None:
    # ヒラく has an empty appliesToKanji list, and it is still indexed.
    assert ids(indexes.find_written_form("ヒラく")) == ["1202440"]


def test_every_extract_text_is_in_written_form_index(
    jmdict_extract: Dictionary, indexes: LookupIndexes
) -> None:
    for entry in jmdict_extract.entries:
        for form in (*entry.kanji, *entry.kana):
            assert entry in indexes.find_written_form(form.text)


# ---------------------------------------------------------------------
# The extract: kana index
# ---------------------------------------------------------------------


def test_doushi_gives_12_entries_from_kana_index(
    indexes: LookupIndexes,
) -> None:
    entries = indexes.find_kana("どうし")
    assert len(entries) == DOUSHI_ENTRY_COUNT
    assert entries[1].id == DOUSHI_DOUSHI_ID


def test_kana_index_gives_entries_with_kanji_forms(
    indexes: LookupIndexes,
) -> None:
    assert ids(indexes.find_kana("のぼる")) == [NOBORU_ID]
    assert ids(indexes.find_kana("にごす")) == ["1415930"]


def test_kanji_text_gives_nothing_from_kana_index(
    indexes: LookupIndexes,
) -> None:
    assert indexes.find_kana("登る") == ()
    assert indexes.find_kana("上る") == ()


def test_every_extract_kana_text_is_in_kana_index(
    jmdict_extract: Dictionary, indexes: LookupIndexes
) -> None:
    for entry in jmdict_extract.entries:
        for form in entry.kana:
            assert entry in indexes.find_kana(form.text)


# ---------------------------------------------------------------------
# The extract: no match and exact matching
# ---------------------------------------------------------------------


def test_unknown_word_gives_nothing_from_either_index(
    indexes: LookupIndexes,
) -> None:
    assert indexes.find_written_form("世界文化遺産") == ()
    assert indexes.find_kana("世界文化遺産") == ()


def test_empty_string_gives_nothing(indexes: LookupIndexes) -> None:
    assert indexes.find_written_form("") == ()
    assert indexes.find_kana("") == ()


@pytest.mark.parametrize(
    "text",
    [
        "登る ",  # trailing space
        " 登る",  # leading space
        "登",  # prefix only
        "登るる",  # longer
        "ノボル",  # katakana of のぼる
        "勉強する",  # suffix: no fallback here
    ],
)
def test_matching_is_exact(indexes: LookupIndexes, text: str) -> None:
    assert indexes.find_written_form(text) == ()
    assert indexes.find_kana(text) == ()


def test_results_are_tuples(indexes: LookupIndexes) -> None:
    assert isinstance(indexes.find_written_form("登る"), tuple)
    assert isinstance(indexes.find_kana("どうし"), tuple)
    assert isinstance(indexes.find_kana("nothing"), tuple)


def test_results_hold_the_loaded_entries(
    jmdict_extract: Dictionary, indexes: LookupIndexes
) -> None:
    (entry,) = indexes.find_written_form("登る")
    assert entry is jmdict_extract.entry(NOBORU_ID)


# ---------------------------------------------------------------------
# Made-up data: dedup and order
# ---------------------------------------------------------------------


def test_kanji_text_listed_twice_yields_entry_once(tmp_path: Path) -> None:
    built = indexes_for(tmp_path, [make_entry("1", ["物", "物"], ["もの"])])
    assert ids(built.find_written_form("物")) == ["1"]


def test_kana_text_listed_twice_yields_entry_once(tmp_path: Path) -> None:
    built = indexes_for(tmp_path, [make_entry("1", ["物"], ["もの", "もの"])])
    assert ids(built.find_written_form("もの")) == ["1"]
    assert ids(built.find_kana("もの")) == ["1"]


def test_text_as_kanji_and_kana_yields_entry_once(tmp_path: Path) -> None:
    # The same text in the kanji list and the kana list of one entry.
    built = indexes_for(tmp_path, [make_entry("1", ["ルート"], ["ルート"])])
    assert ids(built.find_written_form("ルート")) == ["1"]
    assert ids(built.find_kana("ルート")) == ["1"]


def test_results_keep_file_order(tmp_path: Path) -> None:
    # Ids out of numeric order show that file order, not id order,
    # decides the result.
    built = indexes_for(
        tmp_path,
        [
            make_entry("30", ["甲"], ["かな"]),
            make_entry("10", ["乙"], ["かな"]),
            make_entry("20", ["丙"], ["かな"]),
        ],
    )
    assert ids(built.find_kana("かな")) == ["30", "10", "20"]
    assert ids(built.find_written_form("かな")) == ["30", "10", "20"]


def test_kana_only_entry_is_in_both_indexes(tmp_path: Path) -> None:
    built = indexes_for(tmp_path, [make_entry("1", [], ["ありがとう"])])
    assert ids(built.find_written_form("ありがとう")) == ["1"]
    assert ids(built.find_kana("ありがとう")) == ["1"]


def test_empty_dictionary_gives_empty_indexes(tmp_path: Path) -> None:
    built = indexes_for(tmp_path, [])
    assert built.written_form == {}
    assert built.kana == {}


# ---------------------------------------------------------------------
# Made-up data: NFC normalization of keys and queries
# ---------------------------------------------------------------------

# U+FA10 is a CJK compatibility ideograph. NFC turns it into U+585A
# (塚). The full file has one such text: 馬糞塚 in entry 2830421.
COMPATIBILITY_TSUKA = "塚"
UNIFIED_TSUKA = "塚"

# が as one code point, and as か followed by the combining voiced
# sound mark U+3099. NFC turns the second into the first.
COMPOSED_GA = "が"
DECOMPOSED_GA = "が"


def test_normalization_constants_are_what_they_claim() -> None:
    assert COMPATIBILITY_TSUKA != UNIFIED_TSUKA
    assert unicodedata.normalize("NFC", COMPATIBILITY_TSUKA) == UNIFIED_TSUKA
    assert COMPOSED_GA != DECOMPOSED_GA
    assert unicodedata.normalize("NFC", DECOMPOSED_GA) == COMPOSED_GA


@pytest.mark.parametrize(
    "query",
    [f"馬糞{COMPATIBILITY_TSUKA}", f"馬糞{UNIFIED_TSUKA}"],
    ids=["compatibility-query", "unified-query"],
)
def test_compatibility_kanji_text_found_by_either_form(
    tmp_path: Path, query: str
) -> None:
    built = indexes_for(
        tmp_path,
        [make_entry("1", [f"馬糞{COMPATIBILITY_TSUKA}"], ["まぐそづか"])],
    )
    assert ids(built.find_written_form(query)) == ["1"]
    # A kanji text is never in the kana index, in either form.
    assert built.find_kana(query) == ()


@pytest.mark.parametrize(
    "query",
    [f"{COMPATIBILITY_TSUKA}か", f"{UNIFIED_TSUKA}か"],
    ids=["compatibility-query", "unified-query"],
)
def test_compatibility_char_in_kana_text_found_by_either_form(
    tmp_path: Path, query: str
) -> None:
    # Real kana texts hold no ideographs. This made-up one shows that
    # the kana index normalizes its keys and queries too.
    built = indexes_for(
        tmp_path, [make_entry("1", [], [f"{COMPATIBILITY_TSUKA}か"])]
    )
    assert ids(built.find_kana(query)) == ["1"]
    assert ids(built.find_written_form(query)) == ["1"]


@pytest.mark.parametrize(
    "query",
    [f"{COMPOSED_GA}っこう", f"{DECOMPOSED_GA}っこう"],
    ids=["composed-query", "decomposed-query"],
)
def test_composed_kana_text_found_by_either_form(
    tmp_path: Path, query: str
) -> None:
    built = indexes_for(
        tmp_path, [make_entry("1", ["学校"], [f"{COMPOSED_GA}っこう"])]
    )
    assert ids(built.find_kana(query)) == ["1"]
    assert ids(built.find_written_form(query)) == ["1"]


def test_decomposed_kana_text_found_by_composed_query(
    tmp_path: Path,
) -> None:
    # The file side can be the unnormalized one, too.
    built = indexes_for(
        tmp_path, [make_entry("1", [], [f"{DECOMPOSED_GA}っこう"])]
    )
    assert ids(built.find_kana(f"{COMPOSED_GA}っこう")) == ["1"]
    assert ids(built.find_written_form(f"{COMPOSED_GA}っこう")) == ["1"]


def test_entries_whose_texts_share_a_key_merge_in_file_order(
    tmp_path: Path,
) -> None:
    built = indexes_for(
        tmp_path,
        [
            make_entry("30", [UNIFIED_TSUKA], ["つか"]),
            make_entry("10", ["別"], ["べつ"]),
            make_entry("20", [COMPATIBILITY_TSUKA], ["づか"]),
        ],
    )
    expected = ["30", "20"]
    assert ids(built.find_written_form(UNIFIED_TSUKA)) == expected
    assert ids(built.find_written_form(COMPATIBILITY_TSUKA)) == expected


def test_kana_entries_whose_texts_share_a_key_merge_in_file_order(
    tmp_path: Path,
) -> None:
    built = indexes_for(
        tmp_path,
        [
            make_entry("30", ["甲"], [DECOMPOSED_GA]),
            make_entry("10", ["乙"], ["べつ"]),
            make_entry("20", ["丙"], [COMPOSED_GA]),
        ],
    )
    expected = ["30", "20"]
    assert ids(built.find_kana(COMPOSED_GA)) == expected
    assert ids(built.find_kana(DECOMPOSED_GA)) == expected
    assert ids(built.find_written_form(COMPOSED_GA)) == expected


def test_entry_listing_both_forms_appears_once(tmp_path: Path) -> None:
    built = indexes_for(
        tmp_path,
        [
            make_entry("1", [UNIFIED_TSUKA, COMPATIBILITY_TSUKA], ["つか"]),
            make_entry("2", [COMPATIBILITY_TSUKA], ["つか"]),
        ],
    )
    assert ids(built.find_written_form(UNIFIED_TSUKA)) == ["1", "2"]
    assert ids(built.find_written_form(COMPATIBILITY_TSUKA)) == ["1", "2"]


def test_kana_entry_listing_both_forms_appears_once(
    tmp_path: Path,
) -> None:
    built = indexes_for(
        tmp_path, [make_entry("1", [], [COMPOSED_GA, DECOMPOSED_GA])]
    )
    assert ids(built.find_kana(COMPOSED_GA)) == ["1"]
    assert ids(built.find_written_form(DECOMPOSED_GA)) == ["1"]


def test_index_keys_are_in_nfc_form(tmp_path: Path) -> None:
    built = indexes_for(
        tmp_path,
        [make_entry("1", [COMPATIBILITY_TSUKA], [DECOMPOSED_GA])],
    )
    assert set(built.written_form) == {UNIFIED_TSUKA, COMPOSED_GA}
    assert set(built.kana) == {COMPOSED_GA}


def test_entry_texts_stay_as_the_file_stores_them(tmp_path: Path) -> None:
    built = indexes_for(
        tmp_path,
        [make_entry("1", [COMPATIBILITY_TSUKA], [DECOMPOSED_GA])],
    )
    (entry,) = built.find_written_form(UNIFIED_TSUKA)
    assert entry.kanji[0].text == COMPATIBILITY_TSUKA
    assert entry.kana[0].text == DECOMPOSED_GA


def test_normalization_does_not_widen_matching(tmp_path: Path) -> None:
    # NFC is not NFKC: half-width katakana and full-width letters
    # are not folded, so they still match only themselves.
    built = indexes_for(tmp_path, [make_entry("1", [], ["ルート"])])
    assert built.find_kana("ﾙｰﾄ") == ()
    assert built.find_written_form("ﾙｰﾄ") == ()
    assert built.find_kana("る-と") == ()
