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
from jido.lookup.chain import find_word_matches, lookup_steps
from jido.lookup.index import LookupIndexes, build_indexes
from jido.lookup.jmdict import load_jmdict
from jido.lookup.kana_fallback import find_kana_fallback_matches
from jido.lookup.matching import Match, MatchType, find_matches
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
