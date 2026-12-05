"""Tests for the lookup chain for one word (design doc 4.2).

The golden examples come from the committed extract. The cases the
extract lacks (けんかする, けげんな, おもな) use small made-up files
shaped like the real entries.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from jido.lookup import chain
from jido.lookup.chain import (
    find_word_matches,
    has_something_to_show,
    keep_matches_to_show,
    lookup_steps,
)
from jido.lookup.index import LookupIndexes, build_indexes
from jido.lookup.jmdict import Dictionary, KanaForm, load_jmdict
from jido.lookup.kana_fallback import find_kana_fallback_matches
from jido.lookup.matching import (
    Match,
    MatchType,
    find_matches,
    readings_for,
    senses_for,
)
from jido.lookup.ordering import order_matches
from jido.lookup.readings import offered_readings
from jido.lookup.suffix import find_suffix_kana_matches, find_suffix_matches

NOBORU_ID = "1352570"  # 上る, 登る, 昇る / のぼる
AGARU_ID = "1352290"  # 上がる, 上る, 騰がる, 上ル / あがる
BENKYOU_ID = "1512670"  # 勉強: n, vs
YUUKOUTEKI_ID = "1540120"  # 友好的: adj-na
OISHII_ID = "1486650"  # 美味しい / おいしい: uk
DOUSHI_ID = "1452400"  # 同士
DOUSHI_ENTRY_COUNT = 12

# Made-up stand-ins for entries the extract lacks.
KENKA_IDS = ["1257040", "1630770", "2190740"]  # 喧嘩, 献花, 鹸化
KEGEN_ID = "1200380"  # 怪訝
OMONA_ID = "2272810"  # 主な / おもな: adj-pn
OMO_ID = "1324940"  # 主 / おも: adj-na

LATER_STEP_NAMES = [
    "find_suffix_matches",
    "find_kana_fallback_matches",
    "find_suffix_kana_matches",
]


def ids(matches: tuple[Match, ...]) -> list[str]:
    return [match.entry.id for match in matches]


def types(matches: tuple[Match, ...]) -> list[MatchType]:
    return [match.match_type for match in matches]


@pytest.fixture
def indexes(jmdict_extract_indexes: LookupIndexes) -> LookupIndexes:
    return jmdict_extract_indexes


def fail_if_called(*args: object) -> tuple[Match, ...]:
    raise AssertionError("this step must not run")


def block_steps(monkeypatch: pytest.MonkeyPatch, names: list[str]) -> None:
    """Make the named steps fail the test when the chain calls them."""
    for name in names:
        monkeypatch.setattr(chain, name, fail_if_called)


# ---------------------------------------------------------------------
# Helpers for made-up files
# ---------------------------------------------------------------------


def sense(codes: list[str], gloss: str = "thing") -> dict[str, Any]:
    return {
        "partOfSpeech": codes,
        "appliesToKanji": ["*"],
        "appliesToKana": ["*"],
        "misc": [],
        "gloss": [{"lang": "eng", "text": gloss}],
    }


def entry(
    entry_id: str,
    kanji: list[str],
    kana: list[str],
    senses: list[dict[str, Any]],
    common: bool = False,
) -> dict[str, Any]:
    return {
        "id": entry_id,
        "kanji": [
            {"common": common, "text": text, "tags": []} for text in kanji
        ],
        "kana": [
            {
                "common": common,
                "text": text,
                "tags": [],
                "appliesToKanji": ["*"],
            }
            for text in kana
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


def kenka_entries() -> list[dict[str, Any]]:
    """Return the three けんか entries; 喧嘩 is the common one."""
    return [
        entry(
            KENKA_IDS[0],
            ["喧嘩"],
            ["けんか"],
            [sense(["n", "vs", "vi"], "quarrel")],
            common=True,
        ),
        entry(
            KENKA_IDS[1],
            ["献花"],
            ["けんか"],
            [sense(["n", "vs", "vi"], "flower offering")],
        ),
        entry(
            KENKA_IDS[2],
            ["鹸化"],
            ["けんか"],
            [sense(["n", "vs", "vi"], "saponification")],
        ),
    ]


def omona_entries() -> list[dict[str, Any]]:
    """Return 主 (おも, adj-na) and 主な (おもな, adj-pn)."""
    return [
        entry(OMO_ID, ["主"], ["おも"], [sense(["adj-na", "n"], "chief")]),
        entry(OMONA_ID, ["主な"], ["おもな"], [sense(["adj-pn"], "chief")]),
    ]


@pytest.fixture
def made_up(tmp_path: Path) -> LookupIndexes:
    return build(
        tmp_path,
        [
            *kenka_entries(),
            entry(
                KEGEN_ID, ["怪訝"], ["けげん"], [sense(["adj-na"], "puzzled")]
            ),
            *omona_entries(),
            # A kana stem whose entry has no vs code.
            entry("9000001", ["甲"], ["こう"], [sense(["n"])]),
        ],
    )


# ---------------------------------------------------------------------
# The order of the steps
# ---------------------------------------------------------------------


def test_steps_run_in_the_designed_order() -> None:
    assert lookup_steps() == (
        find_matches,
        find_suffix_matches,
        find_kana_fallback_matches,
        find_suffix_kana_matches,
    )


# ---------------------------------------------------------------------
# Step 1: as typed
# ---------------------------------------------------------------------


def test_ue_ru_is_found_as_typed_and_ordered(indexes: LookupIndexes) -> None:
    matches = find_word_matches("上る", indexes)
    assert ids(matches) == [NOBORU_ID, AGARU_ID]
    assert types(matches) == [MatchType.PRIMARY_FORM, MatchType.ALTERNATE_FORM]


def test_word_found_as_typed_runs_no_later_step(
    indexes: LookupIndexes, monkeypatch: pytest.MonkeyPatch
) -> None:
    block_steps(monkeypatch, LATER_STEP_NAMES)
    assert ids(find_word_matches("友好的", indexes)) == [YUUKOUTEKI_ID]
    assert ids(find_word_matches("上る", indexes)) == [NOBORU_ID, AGARU_ID]


def test_usually_kana_word_is_found_as_typed(
    indexes: LookupIndexes, monkeypatch: pytest.MonkeyPatch
) -> None:
    # おいしい would also match the kana fallback, which never runs.
    block_steps(monkeypatch, LATER_STEP_NAMES)
    (match,) = find_word_matches("おいしい", indexes)
    assert match.entry.id == OISHII_ID
    assert match.match_type is MatchType.USUALLY_KANA


# ---------------------------------------------------------------------
# Step 2: suffix on the stem
# ---------------------------------------------------------------------


def test_benkyou_suru_is_found_at_step_2(
    indexes: LookupIndexes, monkeypatch: pytest.MonkeyPatch
) -> None:
    block_steps(
        monkeypatch,
        ["find_kana_fallback_matches", "find_suffix_kana_matches"],
    )
    (match,) = find_word_matches("勉強する", indexes)
    assert match.entry.id == BENKYOU_ID
    assert match.typed_form == "勉強"
    assert match.match_type is MatchType.PRIMARY_FORM


def test_yuukouteki_na_is_found_at_step_2(indexes: LookupIndexes) -> None:
    (match,) = find_word_matches("友好的な", indexes)
    assert match.entry.id == YUUKOUTEKI_ID
    assert match.typed_form == "友好的"


# ---------------------------------------------------------------------
# Step 3: kana fallback on the typed word
# ---------------------------------------------------------------------


def test_noboru_kana_is_found_at_step_3(indexes: LookupIndexes) -> None:
    (match,) = find_word_matches("のぼる", indexes)
    assert match.entry.id == NOBORU_ID
    assert match.match_type is MatchType.KANA_FALLBACK
    assert match.typed_form == "のぼる"


def test_doushi_is_found_at_step_3_and_ordered(
    indexes: LookupIndexes,
) -> None:
    matches = find_word_matches("どうし", indexes)
    assert len(matches) == DOUSHI_ENTRY_COUNT
    assert matches[1].entry.id == DOUSHI_ID
    assert set(types(matches)) == {MatchType.KANA_FALLBACK}


def test_omona_is_found_at_step_3_as_the_whole_word(
    made_up: LookupIndexes,
) -> None:
    (match,) = find_word_matches("おもな", made_up)
    assert match.entry.id == OMONA_ID
    assert match.typed_form == "おもな"
    assert match.match_type is MatchType.KANA_FALLBACK


def test_omona_never_reaches_step_4(
    made_up: LookupIndexes, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Step 4 alone would find 主 (おも, adj-na).
    assert ids(find_suffix_kana_matches("おもな", made_up)) == [OMO_ID]
    block_steps(monkeypatch, ["find_suffix_kana_matches"])
    assert ids(find_word_matches("おもな", made_up)) == [OMONA_ID]


# ---------------------------------------------------------------------
# Step 4: kana fallback on the stem
# ---------------------------------------------------------------------


def test_kenka_suru_is_found_at_step_4(made_up: LookupIndexes) -> None:
    assert find_matches("けんかする", made_up) == ()
    assert find_suffix_matches("けんかする", made_up) == ()
    assert find_kana_fallback_matches("けんかする", made_up) == ()
    matches = find_word_matches("けんかする", made_up)
    assert ids(matches) == KENKA_IDS
    assert set(types(matches)) == {MatchType.KANA_FALLBACK}
    assert {match.typed_form for match in matches} == {"けんか"}


def test_step_4_matches_are_ordered(tmp_path: Path) -> None:
    # The common entry is last in the file and first after ordering.
    entries = kenka_entries()
    built = build(tmp_path, entries[1:] + entries[:1])
    matches = find_word_matches("けんかする", built)
    assert ids(matches) == [KENKA_IDS[0], KENKA_IDS[1], KENKA_IDS[2]]


def test_kegen_na_is_found_at_step_4(made_up: LookupIndexes) -> None:
    (match,) = find_word_matches("けげんな", made_up)
    assert match.entry.id == KEGEN_ID
    assert match.typed_form == "けげん"


def test_benkyou_kana_suru_is_found_at_step_4(indexes: LookupIndexes) -> None:
    # べんきょう is a reading of 勉強, which has no uk sense.
    (match,) = find_word_matches("べんきょうする", indexes)
    assert match.entry.id == BENKYOU_ID
    assert match.match_type is MatchType.KANA_FALLBACK
    assert match.typed_form == "べんきょう"


# ---------------------------------------------------------------------
# No match
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "typed",
    [
        "世界文化遺産",
        "世界文化遺産する",
        "ぬぬぬ",
        "学校する",  # stem lacks vs, and is not kana
        "がっこうする",  # kana stem lacks vs
        "勉強な",  # stem lacks adj-na
        "",
    ],
)
def test_unknown_word_gives_empty_tuple(
    indexes: LookupIndexes, typed: str
) -> None:
    assert find_word_matches(typed, indexes) == ()


def test_kana_stem_without_code_gives_empty_tuple(
    made_up: LookupIndexes,
) -> None:
    assert find_word_matches("こうする", made_up) == ()
    assert find_word_matches("こうな", made_up) == ()


def test_every_step_runs_for_an_unknown_word(
    indexes: LookupIndexes, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []

    def recorder(name: str) -> chain.LookupStep:
        def step(typed: str, step_indexes: LookupIndexes) -> tuple[()]:
            calls.append(name)
            return ()

        return step

    names = ["find_matches", *LATER_STEP_NAMES]
    for name in names:
        monkeypatch.setattr(chain, name, recorder(name))
    assert find_word_matches("ぬぬぬ", indexes) == ()
    assert calls == names


def test_results_are_tuples(indexes: LookupIndexes) -> None:
    assert isinstance(find_word_matches("上る", indexes), tuple)
    assert isinstance(find_word_matches("ぬぬぬ", indexes), tuple)


# ---------------------------------------------------------------------
# The filter: matches with nothing to show (findings 1 and 2)
# ---------------------------------------------------------------------

KORI_ID = "1593460"  # 凝り, 凝, 痼り, 痼 / しこり, こり
KORI_OTHER_IDS = ["9100001", "9100002", "9100003"]  # 梱, 狐狸, 垢離
TANBO_ID = "1442840"  # 田んぼ, 田圃, 田畝, 田ぼ / たんぼ


def restricted_sense(
    gloss: str,
    kana: list[str],
    kanji: list[str] | None = None,
    misc: list[str] | None = None,
    codes: list[str] | None = None,
) -> dict[str, Any]:
    """Return a sense limited to the given readings and spellings."""
    return {
        "partOfSpeech": codes if codes is not None else ["n"],
        "appliesToKanji": kanji if kanji is not None else ["*"],
        "appliesToKana": kana,
        "misc": misc if misc is not None else [],
        "gloss": [{"lang": "eng", "text": gloss}],
    }


def restricted_entry(
    entry_id: str,
    kanji: list[str],
    kana: list[tuple[str, list[str]]],
    senses: list[dict[str, Any]],
) -> dict[str, Any]:
    """Return an entry whose readings carry their applies-to lists.

    Each reading is (text, applies_to_kanji).
    """
    return {
        "id": entry_id,
        "kanji": [
            {"common": False, "text": text, "tags": []} for text in kanji
        ],
        "kana": [
            {
                "common": False,
                "text": text,
                "tags": [],
                "appliesToKanji": applies,
            }
            for text, applies in kana
        ],
        "sense": senses,
    }


def kori_entry() -> dict[str, Any]:
    """Return 凝り shaped like entry 1593460.

    Its `uk` senses apply only to しこり, so typed こり is a
    usually-kana match with no `uk` sense to list.
    """
    return restricted_entry(
        KORI_ID,
        ["凝り", "凝", "痼り", "痼"],
        [("しこり", ["*"]), ("こり", ["凝り", "凝"])],
        [
            restricted_sense("muscle stiffness", ["*"]),
            restricted_sense("lump", ["しこり"], misc=["uk"]),
            restricted_sense("lingering discomfort", ["しこり"], misc=["uk"]),
        ],
    )


def kori_other_entries() -> list[dict[str, Any]]:
    """Return three other entries read こり, with no `uk` sense."""
    return [
        entry(KORI_OTHER_IDS[0], ["梱"], ["こり"], [sense(["n"], "bale")]),
        entry(KORI_OTHER_IDS[1], ["狐狸"], ["こり"], [sense(["n"], "fox")]),
        entry(
            KORI_OTHER_IDS[2], ["垢離"], ["こり"], [sense(["n"], "ablution")]
        ),
    ]


def tanbo_entry() -> dict[str, Any]:
    """Return 田んぼ shaped like entry 1442840.

    田ぼ is a search-only spelling: the one reading applies to the
    other three spellings only.
    """
    return restricted_entry(
        TANBO_ID,
        ["田んぼ", "田圃", "田畝", "田ぼ"],
        [("たんぼ", ["田んぼ", "田圃", "田畝"])],
        [restricted_sense("paddy field", ["*"])],
    )


@pytest.fixture
def kori(tmp_path: Path) -> LookupIndexes:
    return build(tmp_path, [kori_entry(), *kori_other_entries()])


def test_kori_step_1_alone_finds_only_an_empty_usually_kana_match(
    kori: LookupIndexes,
) -> None:
    # The scenario the filter fixes: step 1 matches, with no sense.
    (match,) = find_matches("こり", kori)
    assert match.entry.id == KORI_ID
    assert match.match_type is MatchType.USUALLY_KANA
    assert [form.text for form in readings_for(match)] == ["こり"]
    assert senses_for(match, "こり") == ()
    assert has_something_to_show(match) is False


def test_kori_offers_every_entry_through_the_kana_fallback(
    kori: LookupIndexes,
) -> None:
    matches = find_word_matches("こり", kori)
    assert ids(matches) == [KORI_ID, *KORI_OTHER_IDS]
    assert set(types(matches)) == {MatchType.KANA_FALLBACK}


def test_kori_entry_lists_its_non_uk_sense_through_the_fallback(
    kori: LookupIndexes,
) -> None:
    matches = find_word_matches("こり", kori)
    kori_match = matches[0]
    glosses = [sense.glosses[0] for sense in senses_for(kori_match, "こり")]
    assert glosses == ["muscle stiffness"]


def test_kori_alone_reaches_the_fallback(tmp_path: Path) -> None:
    # With no other entry, the fallback still offers the entry.
    built = build(tmp_path, [kori_entry()])
    (match,) = find_word_matches("こり", built)
    assert match.entry.id == KORI_ID
    assert match.match_type is MatchType.KANA_FALLBACK


def test_shikori_keeps_its_usually_kana_match(
    kori: LookupIndexes, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The uk senses apply to しこり, so step 1 wins and nothing else
    # runs.
    block_steps(monkeypatch, LATER_STEP_NAMES)
    (match,) = find_word_matches("しこり", kori)
    assert match.entry.id == KORI_ID
    assert match.match_type is MatchType.USUALLY_KANA


def test_search_only_spelling_with_no_reading_gives_empty_tuple(
    tmp_path: Path,
) -> None:
    built = build(tmp_path, [tanbo_entry()])
    (match,) = find_matches("田ぼ", built)
    assert match.match_type is MatchType.ALTERNATE_FORM
    assert readings_for(match) == ()
    assert find_word_matches("田ぼ", built) == ()


def test_other_spellings_of_the_entry_still_match(tmp_path: Path) -> None:
    built = build(tmp_path, [tanbo_entry()])
    for typed in ["田んぼ", "田圃", "田畝"]:
        (match,) = find_word_matches(typed, built)
        assert match.entry.id == TANBO_ID


def test_kana_reading_of_the_entry_still_matches(tmp_path: Path) -> None:
    built = build(tmp_path, [tanbo_entry()])
    (match,) = find_word_matches("たんぼ", built)
    assert match.entry.id == TANBO_ID
    assert match.match_type is MatchType.KANA_FALLBACK


def test_only_the_empty_match_of_a_step_is_dropped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A second entry lists 田ぼ with a reading, so step 1 still wins
    # with that entry alone.
    other = entry("9200001", ["田ぼ"], ["たぼ"], [sense(["n"], "other")])
    built = build(tmp_path, [tanbo_entry(), other])
    assert ids(find_matches("田ぼ", built)) == [TANBO_ID, "9200001"]
    block_steps(monkeypatch, LATER_STEP_NAMES)
    assert ids(find_word_matches("田ぼ", built)) == ["9200001"]


def test_readings_with_no_sense_for_the_spelling_are_dropped(
    tmp_path: Path,
) -> None:
    # Entry 9300001 offers both readings for 書, but its one sense
    # applies to the spelling 文 only, so the match for 書 has
    # nothing to show.
    empty = restricted_entry(
        "9300001",
        ["文", "書"],
        [("しょ", ["*"]), ("ふみ", ["*"])],
        [restricted_sense("letter", ["*"], kanji=["文"])],
    )
    built = build(tmp_path, [empty])
    (match,) = find_matches("書", built)
    assert [form.text for form in readings_for(match)] == ["しょ", "ふみ"]
    assert find_word_matches("書", built) == ()


def test_kana_fallback_match_with_no_sense_is_dropped(
    tmp_path: Path,
) -> None:
    # Every sense of 9400001 applies to another reading, so the
    # fallback match for かき lists nothing and only 9400002 stays.
    no_sense = restricted_entry(
        "9400001",
        ["牡蠣"],
        [("かき", ["*"]), ("ぼれい", ["*"])],
        [restricted_sense("oyster shell", ["ぼれい"])],
    )
    other = entry("9400002", ["柿"], ["かき"], [sense(["n"], "persimmon")])
    built = build(tmp_path, [no_sense, other])
    assert ids(find_kana_fallback_matches("かき", built)) == [
        "9400001",
        "9400002",
    ]
    assert ids(find_word_matches("かき", built)) == ["9400002"]


def test_word_whose_every_match_is_empty_gives_empty_tuple(
    tmp_path: Path,
) -> None:
    no_sense = restricted_entry(
        "9400001",
        ["牡蠣"],
        [("かき", ["*"]), ("ぼれい", ["*"])],
        [restricted_sense("oyster shell", ["ぼれい"])],
    )
    built = build(tmp_path, [no_sense])
    assert find_word_matches("かき", built) == ()


def test_usually_kana_match_with_a_uk_sense_is_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kept = restricted_entry(
        "9500001",
        ["美味しい"],
        [("おいしい", ["*"])],
        [restricted_sense("delicious", ["おいしい"], misc=["uk"])],
    )
    built = build(tmp_path, [kept])
    block_steps(monkeypatch, LATER_STEP_NAMES)
    (match,) = find_word_matches("おいしい", built)
    assert match.match_type is MatchType.USUALLY_KANA


@pytest.mark.parametrize(
    "typed", ["上る", "友好的", "おいしい", "どうし", "のぼる"]
)
def test_normal_matches_are_unchanged_by_the_filter(
    indexes: LookupIndexes, typed: str
) -> None:
    unfiltered = next(
        step(typed, indexes) for step in lookup_steps() if step(typed, indexes)
    )
    assert keep_matches_to_show(unfiltered) == unfiltered
    assert find_word_matches(typed, indexes) == order_matches(unfiltered)


@pytest.mark.parametrize("typed", ["勉強する", "友好的な"])
def test_suffix_matches_are_unchanged_by_the_filter(
    indexes: LookupIndexes, typed: str
) -> None:
    matches = find_suffix_matches(typed, indexes)
    assert matches
    assert keep_matches_to_show(matches) == matches


def test_filter_keeps_the_order_of_the_step(kori: LookupIndexes) -> None:
    matches = find_kana_fallback_matches("こり", kori)
    assert keep_matches_to_show(matches) == matches
    assert keep_matches_to_show(matches[::-1]) == matches[::-1]


def test_filter_of_no_matches_is_empty() -> None:
    assert keep_matches_to_show(()) == ()


def test_has_something_to_show_for_a_reading_with_senses(
    indexes: LookupIndexes,
) -> None:
    for match in find_matches("上る", indexes):
        assert has_something_to_show(match) is True


# ---------------------------------------------------------------------
# The filter and the reading prompt use the same readings
# ---------------------------------------------------------------------


def test_filter_asks_offered_readings(
    indexes: LookupIndexes, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The filter keeps a match exactly when the reading prompt would
    # offer it a reading, so it calls the same function.
    monkeypatch.setattr(chain, "offered_readings", lambda match: ())
    assert find_word_matches("登る", indexes) == ()


def test_filter_keeps_a_match_offered_readings_keeps(
    indexes: LookupIndexes, monkeypatch: pytest.MonkeyPatch
) -> None:
    kept: list[str] = []

    def record(match: Match) -> tuple[KanaForm, ...]:
        kept.append(match.entry.id)
        return offered_readings(match)

    monkeypatch.setattr(chain, "offered_readings", record)
    assert ids(find_word_matches("登る", indexes)) == [NOBORU_ID]
    assert kept == [NOBORU_ID]


def test_every_kept_match_of_the_extract_offers_a_reading(
    jmdict_extract: Dictionary, indexes: LookupIndexes
) -> None:
    # The resolver takes the first offered reading of a match; a kept
    # match with none would crash it.
    texts = {
        form.text
        for found in jmdict_extract.entries
        for form in (*found.kanji, *found.kana)
    }
    for text in sorted(texts):
        for match in find_word_matches(text, indexes):
            assert offered_readings(match), (text, match.entry.id)
