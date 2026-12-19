"""Tests for the entry-prompt order (design doc 4.2).

The golden examples come from the committed extract. The edge cases
build Entry objects directly, because the order needs no index.
"""

import pytest

from jido.lookup.index import LookupIndexes
from jido.lookup.jmdict import Entry, KanaForm, KanjiForm, Sense
from jido.lookup.matching import Match, MatchType, find_matches
from jido.lookup.ordering import (
    is_common_entry,
    is_first_listed_form,
    order_matches,
    prompt_order_key,
)

NOBORU_ID = "1352570"  # 上る, 登る, 昇る / のぼる
AGARU_ID = "1352290"  # 上がる, 上る, 騰がる, 上ル / あがる
DOUSHI_ID = "1452400"  # 同士
# The どうし entries after ordering: the five common entries in file
# order (同市 moves up from 11th), then the seven others in file order.
DOUSHI_IDS_ORDERED = [
    "1451380",  # 動詞, common
    "1452400",  # 同士, common
    "1452410",  # 同志, common
    "1452440",  # 同氏, common
    "1898260",  # 同市, common
    "1452450",  # 同紙
    "1452460",  # 同視
    "1452470",  # 同誌
    "1770590",  # 道士
    "1770950",  # 導師
    "1898250",  # 瞳子
    "2831068",  # 瞠視
]


def ids(matches: tuple[Match, ...]) -> list[str]:
    return [match.entry.id for match in matches]


def doushi_matches(indexes: LookupIndexes) -> tuple[Match, ...]:
    """Return a kana-input match for each どうし entry, in file order.

    No lookup step returns these: every どうし entry has kanji forms
    and no uk sense, so the chain finds no match. The order reads
    only the entry and the typed form, so the matches are built
    directly to keep a real example with twelve entries.
    """
    return tuple(
        Match(entry, "どうし", MatchType.USUALLY_KANA)
        for entry in indexes.find_kana("どうし")
    )


@pytest.fixture
def indexes(jmdict_extract_indexes: LookupIndexes) -> LookupIndexes:
    return jmdict_extract_indexes


# ---------------------------------------------------------------------
# Helpers for made-up entries
# ---------------------------------------------------------------------

ANY_SENSE = Sense(
    number=1,
    part_of_speech=("n",),
    applies_to_kanji=("*",),
    applies_to_kana=("*",),
    misc=(),
    glosses=("thing",),
)


def make_entry(
    entry_id: str,
    kanji: list[str],
    kana: list[str],
    common_kanji: tuple[str, ...] = (),
    common_kana: tuple[str, ...] = (),
) -> Entry:
    """Build an entry; the texts named as common are marked common."""
    return Entry(
        id=entry_id,
        kanji=tuple(
            KanjiForm(text=text, common=text in common_kanji, tags=())
            for text in kanji
        ),
        kana=tuple(
            KanaForm(
                text=text,
                common=text in common_kana,
                tags=(),
                applies_to_kanji=("*",),
            )
            for text in kana
        ),
        senses=(ANY_SENSE,),
    )


def match(
    entry: Entry,
    typed: str,
    match_type: MatchType = MatchType.PRIMARY_FORM,
) -> Match:
    return Match(entry, typed, match_type)


# ---------------------------------------------------------------------
# The extract
# ---------------------------------------------------------------------


def test_ue_ru_puts_noboru_before_agaru(indexes: LookupIndexes) -> None:
    # File order is あがる first; both are common, and 上る is the
    # first-listed form of the のぼる entry only.
    matches = find_matches("上る", indexes)
    assert ids(matches) == [AGARU_ID, NOBORU_ID]
    assert ids(order_matches(matches)) == [NOBORU_ID, AGARU_ID]


def test_ue_ru_entries_are_both_common(indexes: LookupIndexes) -> None:
    for found in find_matches("上る", indexes):
        assert is_common_entry(found.entry)


def test_doushi_ordered_puts_doushi_second(indexes: LookupIndexes) -> None:
    ordered = order_matches(doushi_matches(indexes))
    assert len(ordered) == len(DOUSHI_IDS_ORDERED)
    assert ordered[1].entry.id == DOUSHI_ID
    assert ordered[1].entry.kanji[0].text == "同士"


def test_doushi_full_order(indexes: LookupIndexes) -> None:
    ordered = order_matches(doushi_matches(indexes))
    assert ids(ordered) == DOUSHI_IDS_ORDERED


def test_doushi_kana_input_is_never_first_listed(
    indexes: LookupIndexes,
) -> None:
    # Every どうし entry has kanji forms, so only "common" decides.
    for found in doushi_matches(indexes):
        assert is_first_listed_form(found) is False


# ---------------------------------------------------------------------
# is_common_entry
# ---------------------------------------------------------------------


def test_entry_with_no_common_form_is_not_common() -> None:
    assert not is_common_entry(make_entry("1", ["甲"], ["こう"]))


def test_common_kanji_form_makes_the_entry_common() -> None:
    entry = make_entry("1", ["甲", "乙"], ["こう"], common_kanji=("乙",))
    assert is_common_entry(entry)


def test_common_kana_form_makes_the_entry_common() -> None:
    entry = make_entry(
        "1", ["甲"], ["こう", "かぶと"], common_kana=("かぶと",)
    )
    assert is_common_entry(entry)


def test_kana_only_entry_with_common_kana_is_common() -> None:
    assert is_common_entry(
        make_entry("1", [], ["ルート"], common_kana=("ルート",))
    )


# ---------------------------------------------------------------------
# is_first_listed_form
# ---------------------------------------------------------------------


def test_first_kanji_text_is_first_listed() -> None:
    entry = make_entry("1", ["甲", "乙"], ["こう"])
    assert is_first_listed_form(match(entry, "甲"))
    assert not is_first_listed_form(match(entry, "乙"))


def test_kana_typed_for_kanji_entry_is_not_first_listed() -> None:
    entry = make_entry("1", ["甲"], ["こう"])
    found = match(entry, "こう", MatchType.USUALLY_KANA)
    assert not is_first_listed_form(found)


def test_first_kana_text_of_kana_only_entry_is_first_listed() -> None:
    entry = make_entry("1", [], ["るーと", "ルート"])
    kana_only = MatchType.KANA_ONLY_ENTRY
    assert is_first_listed_form(match(entry, "るーと", kana_only))
    assert not is_first_listed_form(match(entry, "ルート", kana_only))


def test_first_listed_uses_the_typed_form_of_the_match() -> None:
    # A suffix match keeps the stem as its typed form.
    entry = make_entry("1", ["甲"], ["こう"])
    assert is_first_listed_form(match(entry, "甲"))
    assert not is_first_listed_form(match(entry, "甲する"))


# ---------------------------------------------------------------------
# prompt_order_key and order_matches
# ---------------------------------------------------------------------


def test_key_values() -> None:
    common = make_entry("1", ["甲"], ["こう"], common_kanji=("甲",))
    rare = make_entry("2", ["乙", "甲"], ["おつ"])
    assert prompt_order_key(match(common, "甲")) == (False, False)
    assert prompt_order_key(match(rare, "甲")) == (True, True)
    assert prompt_order_key(match(rare, "乙")) == (True, False)


def test_common_entries_come_before_non_common() -> None:
    rare = make_entry("1", ["甲"], ["こう"])
    common = make_entry("2", ["甲"], ["かぶと"], common_kana=("かぶと",))
    ordered = order_matches([match(rare, "甲"), match(common, "甲")])
    assert ids(ordered) == ["2", "1"]


def test_first_listed_comes_before_alternate_among_equals() -> None:
    alternate = make_entry("1", ["乙", "甲"], ["おつ"])
    primary = make_entry("2", ["甲"], ["こう"])
    ordered = order_matches(
        [
            match(alternate, "甲", MatchType.ALTERNATE_FORM),
            match(primary, "甲"),
        ]
    )
    assert ids(ordered) == ["2", "1"]


def test_common_outranks_first_listed() -> None:
    rare_primary = make_entry("1", ["甲"], ["こう"])
    common_alternate = make_entry(
        "2", ["乙", "甲"], ["おつ"], common_kanji=("乙",)
    )
    ordered = order_matches(
        [
            match(rare_primary, "甲"),
            match(common_alternate, "甲", MatchType.ALTERNATE_FORM),
        ]
    )
    assert ids(ordered) == ["2", "1"]


def test_all_four_groups_in_order() -> None:
    rare_alternate = make_entry("1", ["乙", "甲"], ["おつ"])
    rare_primary = make_entry("2", ["甲"], ["こう"])
    common_alternate = make_entry(
        "3", ["丙", "甲"], ["へい"], common_kanji=("丙",)
    )
    common_primary = make_entry("4", ["甲"], ["かぶと"], common_kanji=("甲",))
    ordered = order_matches(
        [
            match(rare_alternate, "甲"),
            match(rare_primary, "甲"),
            match(common_alternate, "甲"),
            match(common_primary, "甲"),
        ]
    )
    assert ids(ordered) == ["4", "3", "2", "1"]


def test_equal_keys_keep_input_order() -> None:
    entries = [
        make_entry(str(number), ["甲"], ["こう"]) for number in range(5)
    ]
    matches = [match(entry, "甲") for entry in entries]
    assert ids(order_matches(matches)) == ["0", "1", "2", "3", "4"]
    reversed_matches = list(reversed(matches))
    assert ids(order_matches(reversed_matches)) == ["4", "3", "2", "1", "0"]


def test_equal_keys_keep_input_order_within_each_group() -> None:
    common_a = make_entry("a", ["甲"], ["こう"], common_kanji=("甲",))
    rare_b = make_entry("b", ["甲"], ["こう"])
    common_c = make_entry("c", ["甲"], ["こう"], common_kana=("こう",))
    rare_d = make_entry("d", ["甲"], ["こう"])
    ordered = order_matches(
        [
            match(rare_b, "甲"),
            match(common_a, "甲"),
            match(rare_d, "甲"),
            match(common_c, "甲"),
        ]
    )
    assert ids(ordered) == ["a", "c", "b", "d"]


def test_ordering_keeps_every_match_object() -> None:
    entries = [
        make_entry("1", ["甲"], ["こう"]),
        make_entry("2", ["甲"], ["こう"], common_kanji=("甲",)),
    ]
    matches = [match(entry, "甲") for entry in entries]
    ordered = order_matches(matches)
    assert sorted(map(id, ordered)) == sorted(map(id, matches))


def test_empty_input_gives_empty_tuple() -> None:
    assert order_matches(()) == ()
    assert order_matches([]) == ()


def test_result_is_a_tuple_for_any_iterable() -> None:
    entry = make_entry("1", ["甲"], ["こう"])
    single = match(entry, "甲")
    assert order_matches([single]) == (single,)
    assert order_matches(found for found in [single]) == (single,)


def test_input_is_not_changed() -> None:
    first = match(make_entry("1", ["甲"], ["こう"]), "甲")
    second = match(make_entry("2", ["甲"], ["こう"], ("甲",)), "甲")
    matches = [first, second]
    order_matches(matches)
    assert matches == [first, second]
