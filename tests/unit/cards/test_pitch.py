"""Tests for jido.cards.pitch: the accents.txt loader and lookup.

The pitch rows are made up in this file and written to a temporary
file; the real accents.txt is never read here (the golden tests on
the real file are in tests/integration/test_pitch_golden.py). The
entries are either built here or taken from the pinned JMdict
extract.
"""

import dataclasses
from pathlib import Path

import pytest

from jido.cards.pitch import (
    PitchFormatError,
    PitchIndex,
    PitchMatch,
    empty_reading_row,
    fallback_forms,
    fits_reading,
    load_pitch,
    lookup_pitch,
    reading_kana_forms,
    reading_row,
    spelling_owner_count,
    usable,
)
from jido.lookup.index import LookupIndexes, index_by_texts
from jido.lookup.jmdict import Dictionary, Entry, KanaForm, KanjiForm

BYTE_ORDER_MARK = "﻿"

GOMIBAKO_ID = "1005010"
OISHII_ID = "1486650"


# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------


def write_rows(tmp_path: Path, *rows: str, text: str | None = None) -> Path:
    # Each row is one line; `text` replaces the whole file when given.
    path = tmp_path / "accents.txt"
    if text is None:
        text = "".join(row + "\n" for row in rows)
    path.write_text(text, encoding="utf-8", newline="")
    return path


def index_of(tmp_path: Path, *rows: str) -> PitchIndex:
    return load_pitch(write_rows(tmp_path, *rows))


def kanji(text: str, common: bool = False) -> KanjiForm:
    return KanjiForm(text=text, common=common, tags=())


def kana(
    text: str, common: bool = False, applies_to: tuple[str, ...] = ("*",)
) -> KanaForm:
    return KanaForm(
        text=text, common=common, tags=(), applies_to_kanji=applies_to
    )


def make_entry(
    kanji_forms: tuple[KanjiForm, ...], kana_forms: tuple[KanaForm, ...]
) -> Entry:
    return Entry(id="1", kanji=kanji_forms, kana=kana_forms, senses=())


def owners(*entries: Entry) -> LookupIndexes:
    # The lookup indexes of just these entries, so a spelling belongs
    # to as many entries as list it here.
    return LookupIndexes(
        written_form=index_by_texts(entries, include_kanji=True),
        kana=index_by_texts(entries, include_kanji=False),
    )


def load_error(tmp_path: Path, *rows: str) -> str:
    with pytest.raises(PitchFormatError) as caught:
        index_of(tmp_path, *rows)
    return str(caught.value)


# A made-up entry with four spellings of one reading, none common.
FOUR_SPELLINGS = make_entry(
    (kanji("甲"), kanji("乙"), kanji("丙"), kanji("丁")),
    (kana("こう"),),
)


# ---------------------------------------------------------------------
# Loading: the pitch column
# ---------------------------------------------------------------------


def test_single_number_is_loaded(tmp_path: Path) -> None:
    index = index_of(tmp_path, "箸\tはし\t1")
    assert index.downsteps[("箸", "はし")] == 1


def test_first_of_several_numbers_is_kept(tmp_path: Path) -> None:
    index = index_of(tmp_path, "ごみ箱\tごみばこ\t0,2,3")
    assert index.downsteps[("ごみ箱", "ごみばこ")] == 0


def test_first_number_is_kept_when_later_ones_are_smaller(
    tmp_path: Path,
) -> None:
    # Not the smallest number: the first one.
    index = index_of(tmp_path, "塵箱\tごみばこ\t3,0")
    assert index.downsteps[("塵箱", "ごみばこ")] == 3


def test_label_before_the_first_number_is_dropped(tmp_path: Path) -> None:
    index = index_of(tmp_path, "２つ\tふたつ\t(副)0,(名)3")
    assert index.downsteps[("２つ", "ふたつ")] == 0


def test_label_with_two_parts_of_speech_is_dropped(tmp_path: Path) -> None:
    index = index_of(tmp_path, "楽\tらく\t(名;形動)2,(名)1")
    assert index.downsteps[("楽", "らく")] == 2


def test_label_on_a_later_number_only(tmp_path: Path) -> None:
    index = index_of(tmp_path, "お手前\tおてまえ\t0,(名)2")
    assert index.downsteps[("お手前", "おてまえ")] == 0


def test_two_digit_number(tmp_path: Path) -> None:
    index = index_of(tmp_path, "長い語\tながいご\t12")
    assert index.downsteps[("長い語", "ながいご")] == 12


def test_leading_zero_reads_as_its_value(tmp_path: Path) -> None:
    index = index_of(tmp_path, "語\tご\t01")
    assert index.downsteps[("語", "ご")] == 1


def test_only_the_first_number_is_checked(tmp_path: Path) -> None:
    # A bad later token does not stop the load, since it is unused.
    index = index_of(tmp_path, "語\tご\t1,x")
    assert index.downsteps[("語", "ご")] == 1


# ---------------------------------------------------------------------
# Loading: keys, repeats and file details
# ---------------------------------------------------------------------


def test_empty_reading_is_kept_as_an_empty_key(tmp_path: Path) -> None:
    index = index_of(tmp_path, "ああ\t\t0")
    assert index.downsteps[("ああ", "")] == 0


def test_katakana_reading_is_stored_in_hiragana(tmp_path: Path) -> None:
    index = index_of(tmp_path, "２\tアル\t1")
    assert index.downsteps == {("２", "ある"): 1}


def test_mixed_reading_is_stored_in_hiragana(tmp_path: Path) -> None:
    index = index_of(tmp_path, "Ａ４判\tエーよんばん\t0")
    assert index.downsteps == {("Ａ４判", "えーよんばん"): 0}


def test_expression_is_not_converted(tmp_path: Path) -> None:
    # Only the reading is normalized; the expression stays as typed.
    index = index_of(tmp_path, "ルート\t\t0")
    assert index.downsteps == {("ルート", ""): 0}


def test_repeated_key_keeps_the_first_row(tmp_path: Path) -> None:
    index = index_of(tmp_path, "語\tご\t1", "語\tご\t0")
    assert index.downsteps[("語", "ご")] == 1


def test_repeat_after_hiragana_normalization_keeps_the_first_row(
    tmp_path: Path,
) -> None:
    # The two readings differ in script only, so they share a key.
    index = index_of(tmp_path, "Ａ\tエー\t1", "Ａ\tえー\t0")
    assert index.downsteps == {("Ａ", "えー"): 1}


def test_row_count_includes_repeats(tmp_path: Path) -> None:
    index = index_of(tmp_path, "語\tご\t1", "語\tご\t0", "箸\tはし\t1")
    assert index.row_count == 3
    assert len(index.downsteps) == 2


def test_same_expression_with_two_readings_gives_two_keys(
    tmp_path: Path,
) -> None:
    index = index_of(tmp_path, "開く\tひらく\t2", "開く\tあく\t0")
    assert index.downsteps[("開く", "ひらく")] == 2
    assert index.downsteps[("開く", "あく")] == 0


def test_empty_file_gives_an_empty_index(tmp_path: Path) -> None:
    index = load_pitch(write_rows(tmp_path, text=""))
    assert index.row_count == 0
    assert index.downsteps == {}


def test_byte_order_mark_is_accepted(tmp_path: Path) -> None:
    path = write_rows(tmp_path, text=BYTE_ORDER_MARK + "箸\tはし\t1\n")
    assert load_pitch(path).downsteps == {("箸", "はし"): 1}


def test_windows_line_ends_are_accepted(tmp_path: Path) -> None:
    path = write_rows(tmp_path, text="箸\tはし\t1\r\n橋\tはし\t2\r\n")
    assert load_pitch(path).downsteps == {("箸", "はし"): 1, ("橋", "はし"): 2}


def test_last_row_without_a_line_end_is_read(tmp_path: Path) -> None:
    path = write_rows(tmp_path, text="箸\tはし\t1\n橋\tはし\t2")
    assert load_pitch(path).downsteps[("橋", "はし")] == 2


def test_index_mapping_is_read_only(tmp_path: Path) -> None:
    index = index_of(tmp_path, "箸\tはし\t1")
    with pytest.raises(TypeError):
        index.downsteps[("橋", "はし")] = 2  # type: ignore[index]


# ---------------------------------------------------------------------
# Loading: errors
# ---------------------------------------------------------------------


def test_two_columns_is_an_error(tmp_path: Path) -> None:
    message = load_error(tmp_path, "箸\tはし")
    assert "row 1" in message
    assert "found 2" in message


def test_four_columns_is_an_error(tmp_path: Path) -> None:
    message = load_error(tmp_path, "箸\tはし\t1\textra")
    assert "found 4" in message


def test_blank_line_is_an_error(tmp_path: Path) -> None:
    message = load_error(tmp_path, "箸\tはし\t1", "", "橋\tはし\t2")
    assert "row 2" in message
    assert "found 1" in message


def test_error_names_the_row_number_and_the_file(tmp_path: Path) -> None:
    message = load_error(tmp_path, "箸\tはし\t1", "橋\tはし\t2", "bad")
    assert "row 3" in message
    assert "accents.txt" in message


def test_empty_expression_is_an_error(tmp_path: Path) -> None:
    message = load_error(tmp_path, "\tはし\t1")
    assert "expression column is empty" in message


def test_empty_pitch_column_is_an_error(tmp_path: Path) -> None:
    message = load_error(tmp_path, "箸\tはし\t")
    assert "not a whole number" in message


@pytest.mark.parametrize(
    "pitch_column",
    [
        "x",
        "-1",
        "1.5",
        " 1",
        "1 ",
        "０",
        "(副)",
        "(副)x",
        "副)1",
        "(副1",
        ",1",
    ],
)
def test_first_pitch_number_that_is_not_a_whole_number_is_an_error(
    tmp_path: Path, pitch_column: str
) -> None:
    message = load_error(tmp_path, f"箸\tはし\t{pitch_column}")
    assert "not a whole number" in message


def test_file_that_is_not_utf8_raises(tmp_path: Path) -> None:
    path = tmp_path / "accents.txt"
    path.write_bytes("箸\tはし\t1\n".encode("shift_jis"))
    with pytest.raises(UnicodeDecodeError):
        load_pitch(path)


def test_missing_file_raises_os_error(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_pitch(tmp_path / "missing.txt")


# ---------------------------------------------------------------------
# Lookup: the typed form
# ---------------------------------------------------------------------


HASHI = make_entry((kanji("箸", common=True),), (kana("はし", common=True),))


def test_direct_hit(tmp_path: Path) -> None:
    index = index_of(tmp_path, "箸\tはし\t1")
    assert lookup_pitch(
        index, HASHI, "箸", "はし", owners(HASHI)
    ) == PitchMatch(downstep=1, source_form="箸", used_fallback=False)


def test_direct_hit_uses_the_first_number(tmp_path: Path) -> None:
    index = index_of(tmp_path, "箸\tはし\t1,0")
    result = lookup_pitch(index, HASHI, "箸", "はし", owners(HASHI))
    assert result is not None
    assert result.downstep == 1


def test_direct_hit_needs_the_reading(tmp_path: Path) -> None:
    # A row for another reading of the same expression is no match.
    index = index_of(tmp_path, "箸\tばし\t1")
    assert lookup_pitch(index, HASHI, "箸", "はし", owners(HASHI)) is None


def test_reading_picks_the_row_among_several(tmp_path: Path) -> None:
    hiraku = make_entry((kanji("開く"),), (kana("ひらく"), kana("あく")))
    index = index_of(tmp_path, "開く\tひらく\t2", "開く\tあく\t0")
    hiraku_result = lookup_pitch(
        index, hiraku, "開く", "ひらく", owners(hiraku)
    )
    aku_result = lookup_pitch(index, hiraku, "開く", "あく", owners(hiraku))
    assert hiraku_result is not None
    assert aku_result is not None
    assert hiraku_result.downstep == 2
    assert aku_result.downstep == 0


def test_kana_only_word_matches_a_row_with_an_empty_reading(
    tmp_path: Path,
) -> None:
    aa = make_entry((), (kana("ああ"),))
    index = index_of(tmp_path, "ああ\t\t0")
    assert lookup_pitch(index, aa, "ああ", "ああ", owners(aa)) == PitchMatch(
        downstep=0, source_form="ああ", used_fallback=False
    )


def test_katakana_word_matches_a_row_with_an_empty_reading(
    tmp_path: Path,
) -> None:
    route = make_entry((), (kana("ルート"),))
    index = index_of(tmp_path, "ルート\t\t0")
    result = lookup_pitch(index, route, "ルート", "ルート", owners(route))
    assert result == PitchMatch(0, "ルート", used_fallback=False)


def test_kana_word_prefers_its_reading_row_over_the_empty_one(
    tmp_path: Path,
) -> None:
    # Both rows match a word without kanji; the row with the reading
    # comes first, whatever the file order.
    word = make_entry((), (kana("かな"),))
    index = index_of(tmp_path, "かな\t\t1", "かな\tかな\t2")
    result = lookup_pitch(index, word, "かな", "かな", owners(word))
    assert result is not None
    assert result.downstep == 2


def test_digit_expression_without_kanji_matches_its_reading_row(
    tmp_path: Path,
) -> None:
    # The file gives readings to some expressions without kanji.
    two = make_entry((), (kana("ふたつ"),))
    index = index_of(tmp_path, "２つ\tふたつ\t(副)0,(名)3")
    result = lookup_pitch(index, two, "２つ", "ふたつ", owners(two))
    assert result == PitchMatch(0, "２つ", used_fallback=False)


def test_kanji_word_does_not_match_a_row_with_an_empty_reading(
    tmp_path: Path,
) -> None:
    index = index_of(tmp_path, "箸\t\t1")
    assert lookup_pitch(index, HASHI, "箸", "はし", owners(HASHI)) is None


def test_mixed_kanji_and_kana_word_does_not_match_an_empty_reading(
    tmp_path: Path,
) -> None:
    taberu = make_entry((kanji("食べる"),), (kana("たべる"),))
    index = index_of(tmp_path, "食べる\t\t2")
    assert (
        lookup_pitch(index, taberu, "食べる", "たべる", owners(taberu)) is None
    )


def test_iteration_mark_counts_as_kanji_for_the_empty_reading_rule(
    tmp_path: Path,
) -> None:
    # 々 counts as a kanji (jido.kana), so 〆 and 々 forms need a
    # reading on the row.
    word = make_entry((kanji("〆切"),), (kana("しめきり"),))
    index = index_of(tmp_path, "〆切\t\t0")
    assert lookup_pitch(index, word, "〆切", "しめきり", owners(word)) is None


def test_hiragana_reading_finds_a_katakana_row(tmp_path: Path) -> None:
    word = make_entry((kanji("Ａ４判"),), (kana("えーよんばん"),))
    index = index_of(tmp_path, "Ａ４判\tエーよんばん\t0")
    result = lookup_pitch(index, word, "Ａ４判", "えーよんばん", owners(word))
    assert result == PitchMatch(0, "Ａ４判", used_fallback=False)


def test_katakana_reading_finds_a_hiragana_row(tmp_path: Path) -> None:
    word = make_entry((kanji("Ｔ字"),), (kana("ティーじ"),))
    index = index_of(tmp_path, "Ｔ字\tてぃーじ\t0")
    result = lookup_pitch(index, word, "Ｔ字", "ティーじ", owners(word))
    assert result == PitchMatch(0, "Ｔ字", used_fallback=False)


def test_typed_form_outside_the_entry_is_still_looked_up(
    tmp_path: Path,
) -> None:
    index = index_of(tmp_path, "橋\tはし\t2")
    result = lookup_pitch(index, HASHI, "橋", "はし", owners(HASHI))
    assert result == PitchMatch(2, "橋", used_fallback=False)


def test_no_row_anywhere_returns_none(tmp_path: Path) -> None:
    index = index_of(tmp_path, "箸\tばし\t1", "端\tはし\t0")
    assert lookup_pitch(index, HASHI, "箸", "はし", owners(HASHI)) is None


def test_empty_index_returns_none(tmp_path: Path) -> None:
    index = load_pitch(write_rows(tmp_path, text=""))
    assert lookup_pitch(index, HASHI, "箸", "はし", owners(HASHI)) is None


# ---------------------------------------------------------------------
# Lookup: the fallback to sibling forms
# ---------------------------------------------------------------------


def test_fallback_takes_a_common_sibling_before_an_uncommon_one(
    tmp_path: Path,
) -> None:
    # 乙 is listed first but uncommon; the common 丙 wins.
    entry = make_entry(
        (kanji("甲"), kanji("乙"), kanji("丙", common=True)),
        (kana("こう"),),
    )
    index = index_of(tmp_path, "乙\tこう\t1", "丙\tこう\t2")
    result = lookup_pitch(index, entry, "甲", "こう", owners(entry))
    assert result == PitchMatch(2, "丙", used_fallback=True)


def test_fallback_goes_to_uncommon_forms_after_common_ones_fail(
    tmp_path: Path,
) -> None:
    entry = make_entry(
        (kanji("甲"), kanji("乙"), kanji("丙", common=True)),
        (kana("こう"),),
    )
    index = index_of(tmp_path, "乙\tこう\t1")
    result = lookup_pitch(index, entry, "甲", "こう", owners(entry))
    assert result == PitchMatch(1, "乙", used_fallback=True)


def test_fallback_uses_listed_order_when_no_form_is_common(
    tmp_path: Path,
) -> None:
    # 丙 and 丁 have rows; 丙 is listed first.
    index = index_of(tmp_path, "丁\tこう\t3", "丙\tこう\t2")
    result = lookup_pitch(
        index, FOUR_SPELLINGS, "甲", "こう", owners(FOUR_SPELLINGS)
    )
    assert result == PitchMatch(2, "丙", used_fallback=True)


def test_fallback_uses_listed_order_among_common_forms(
    tmp_path: Path,
) -> None:
    entry = make_entry(
        (kanji("甲"), kanji("乙", common=True), kanji("丙", common=True)),
        (kana("こう"),),
    )
    index = index_of(tmp_path, "丙\tこう\t2", "乙\tこう\t1")
    result = lookup_pitch(index, entry, "甲", "こう", owners(entry))
    assert result == PitchMatch(1, "乙", used_fallback=True)


def test_fallback_needs_the_same_reading(tmp_path: Path) -> None:
    # The sibling has a row, but for another reading.
    entry = make_entry(
        (kanji("甲"), kanji("乙")), (kana("こう"), kana("おつ"))
    )
    index = index_of(tmp_path, "乙\tおつ\t1")
    assert lookup_pitch(index, entry, "甲", "こう", owners(entry)) is None


def test_fallback_skips_a_sibling_the_reading_does_not_apply_to(
    tmp_path: Path,
) -> None:
    # こう applies to 甲 only, so 乙 does not have that reading, even
    # though the file has a row for it.
    entry = make_entry(
        (kanji("甲"), kanji("乙")),
        (kana("こう", applies_to=("甲",)), kana("おつ", applies_to=("乙",))),
    )
    index = index_of(tmp_path, "乙\tこう\t1")
    assert lookup_pitch(index, entry, "甲", "こう", owners(entry)) is None


def test_fallback_takes_a_sibling_named_in_the_applies_to_list(
    tmp_path: Path,
) -> None:
    entry = make_entry(
        (kanji("甲"), kanji("乙"), kanji("丙")),
        (kana("こう", applies_to=("甲", "丙")),),
    )
    index = index_of(tmp_path, "乙\tこう\t1", "丙\tこう\t2")
    result = lookup_pitch(index, entry, "甲", "こう", owners(entry))
    assert result == PitchMatch(2, "丙", used_fallback=True)


def test_fallback_does_not_use_an_empty_reading_row_of_a_kanji_sibling(
    tmp_path: Path,
) -> None:
    index = index_of(tmp_path, "乙\t\t1")
    assert (
        lookup_pitch(
            index, FOUR_SPELLINGS, "甲", "こう", owners(FOUR_SPELLINGS)
        )
        is None
    )


def test_typed_kana_falls_back_to_a_kanji_sibling(tmp_path: Path) -> None:
    oishii = make_entry(
        (kanji("美味しい", common=True), kanji("旨味しい")),
        (kana("おいしい", common=True), kana("オイシイ")),
    )
    index = index_of(tmp_path, "美味しい\tおいしい\t0,3")
    result = lookup_pitch(
        index, oishii, "おいしい", "おいしい", owners(oishii)
    )
    assert result == PitchMatch(0, "美味しい", used_fallback=True)


def test_typed_kanji_falls_back_to_the_kana_form_of_the_reading(
    tmp_path: Path,
) -> None:
    # The kana form spelled as the reading is a sibling, and as a
    # form without kanji it matches a row with an empty reading.
    entry = make_entry((kanji("甲"),), (kana("こう"),))
    index = index_of(tmp_path, "こう\t\t1")
    result = lookup_pitch(index, entry, "甲", "こう", owners(entry))
    assert result == PitchMatch(1, "こう", used_fallback=True)


def test_kana_form_with_another_spelling_is_not_a_sibling(
    tmp_path: Path,
) -> None:
    # コウ is a katakana spelling, not the reading こう itself.
    entry = make_entry((kanji("甲"),), (kana("こう"), kana("コウ")))
    index = index_of(tmp_path, "コウ\t\t1")
    assert lookup_pitch(index, entry, "甲", "こう", owners(entry)) is None


def test_fallback_hiragana_reading_finds_a_katakana_entry_sibling(
    tmp_path: Path,
) -> None:
    # The entry lists the reading as コウ; the hiragana reading こう
    # still applies to 乙, so 乙's row is found.
    entry = make_entry((kanji("甲"), kanji("乙")), (kana("コウ"),))
    index = index_of(tmp_path, "乙\tこう\t1")
    result = lookup_pitch(index, entry, "甲", "こう", owners(entry))
    assert result == PitchMatch(1, "乙", used_fallback=True)


def test_fallback_katakana_reading_finds_a_hiragana_entry_sibling(
    tmp_path: Path,
) -> None:
    entry = make_entry((kanji("甲"), kanji("乙")), (kana("こう"),))
    index = index_of(tmp_path, "乙\tこう\t1")
    result = lookup_pitch(index, entry, "甲", "コウ", owners(entry))
    assert result == PitchMatch(1, "乙", used_fallback=True)


def test_fallback_script_insensitive_reading_keeps_the_applies_to_list(
    tmp_path: Path,
) -> None:
    # Comparing in hiragana does not widen the applies-to rule: コウ
    # applies to 甲 only, so 乙 is still not a sibling.
    entry = make_entry(
        (kanji("甲"), kanji("乙")),
        (kana("コウ", applies_to=("甲",)), kana("おつ", applies_to=("乙",))),
    )
    index = index_of(tmp_path, "乙\tこう\t1")
    assert lookup_pitch(index, entry, "甲", "こう", owners(entry)) is None


def test_fallback_exact_reading_form_decides_the_applies_to_list(
    tmp_path: Path,
) -> None:
    # こう is spelled exactly as the reading and applies to 甲 only;
    # コウ, which applies to every kanji form, is another spelling,
    # so its list does not make 乙 a sibling.
    entry = make_entry(
        (kanji("甲"), kanji("乙")),
        (kana("こう", applies_to=("甲",)), kana("コウ")),
    )
    index = index_of(tmp_path, "乙\tこう\t1")
    assert lookup_pitch(index, entry, "甲", "こう", owners(entry)) is None


def test_typed_form_row_wins_over_a_common_sibling(tmp_path: Path) -> None:
    # The fallback runs only when the typed form has no row, so the
    # typed form is never replaced by a sibling that also has one.
    entry = make_entry(
        (kanji("甲"), kanji("乙", common=True)), (kana("こう"),)
    )
    index = index_of(tmp_path, "乙\tこう\t1", "甲\tこう\t2")
    result = lookup_pitch(index, entry, "甲", "こう", owners(entry))
    assert result == PitchMatch(2, "甲", used_fallback=False)


def test_fallback_result_names_the_source_and_not_a_new_expression(
    tmp_path: Path,
) -> None:
    # The result carries the downstep, the source form and the flag
    # only; nothing in it replaces the card's Expression.
    index = index_of(tmp_path, "乙\tこう\t1")
    result = lookup_pitch(
        index, FOUR_SPELLINGS, "甲", "こう", owners(FOUR_SPELLINGS)
    )
    fields = [field.name for field in dataclasses.fields(PitchMatch)]
    assert fields == ["downstep", "source_form", "used_fallback"]
    assert result == PitchMatch(1, "乙", used_fallback=True)


def test_result_is_immutable(tmp_path: Path) -> None:
    index = index_of(tmp_path, "箸\tはし\t1")
    result = lookup_pitch(index, HASHI, "箸", "はし", owners(HASHI))
    assert result is not None
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.downstep = 2  # type: ignore[misc]


# ---------------------------------------------------------------------
# Lookup: the order of the four steps (rule R1u)
# ---------------------------------------------------------------------

# The これ case: a pronoun entry with kanji forms, and a kana-only
# interjection entry with the same spelling.
KORE_PRONOUN = make_entry(
    (kanji("此れ"), kanji("是")), (kana("これ", common=True),)
)
KORE_INTERJECTION = make_entry((), (kana("これ"),))
KORE_ROWS = ("これ\t\t1", "此れ\tこれ\t0")


def test_step_1_typed_reading_row_comes_first(tmp_path: Path) -> None:
    index = index_of(tmp_path, *KORE_ROWS, "是\tこれ\t2")
    result = lookup_pitch(
        index, KORE_PRONOUN, "是", "これ", owners(KORE_PRONOUN)
    )
    assert result == PitchMatch(2, "是", used_fallback=False)


def test_step_2_sibling_reading_row_beats_the_typed_empty_row(
    tmp_path: Path,
) -> None:
    # The pronoun これ typed in kana takes 此れ's row, not the
    # empty-reading row that the interjection shares.
    index = index_of(tmp_path, *KORE_ROWS)
    both = owners(KORE_PRONOUN, KORE_INTERJECTION)
    result = lookup_pitch(index, KORE_PRONOUN, "これ", "これ", both)
    assert result == PitchMatch(0, "此れ", used_fallback=True)


def test_step_3_typed_empty_row_when_no_sibling_has_a_reading_row(
    tmp_path: Path,
) -> None:
    # The interjection has no kanji forms, so its own row is used.
    index = index_of(tmp_path, *KORE_ROWS)
    both = owners(KORE_PRONOUN, KORE_INTERJECTION)
    result = lookup_pitch(index, KORE_INTERJECTION, "これ", "これ", both)
    assert result == PitchMatch(1, "これ", used_fallback=False)


def test_step_3_is_used_even_when_the_spelling_has_several_owners(
    tmp_path: Path,
) -> None:
    # The owner count limits step 4 only.
    index = index_of(tmp_path, "これ\t\t1")
    both = owners(KORE_PRONOUN, KORE_INTERJECTION)
    result = lookup_pitch(index, KORE_PRONOUN, "これ", "これ", both)
    assert result == PitchMatch(1, "これ", used_fallback=False)


def test_step_2_uncommon_kanji_row_beats_a_common_kana_empty_row(
    tmp_path: Path,
) -> None:
    # The 於乎 case: the common kana form ああ comes first in the
    # fallback order, but its row has no reading, so the uncommon
    # kanji form's row with the reading wins.
    entry = make_entry(
        (kanji("嗚呼"), kanji("於乎")), (kana("ああ", common=True),)
    )
    index = index_of(tmp_path, "ああ\t\t0", "嗚呼\tああ\t1")
    result = lookup_pitch(index, entry, "於乎", "ああ", owners(entry))
    assert result == PitchMatch(1, "嗚呼", used_fallback=True)


def test_step_2_takes_a_kana_sibling_row_that_has_the_reading(
    tmp_path: Path,
) -> None:
    # A row with the reading belongs to that reading, so the owner
    # count does not apply to it.
    entry = make_entry((kanji("甲"),), (kana("こう"),))
    other = make_entry((), (kana("こう"),))
    index = index_of(tmp_path, "こう\tこう\t2")
    result = lookup_pitch(index, entry, "甲", "こう", owners(entry, other))
    assert result == PitchMatch(2, "こう", used_fallback=True)


def test_step_3_typed_katakana_row_beats_a_kana_sibling(
    tmp_path: Path,
) -> None:
    entry = make_entry((), (kana("おいしい"), kana("オイシイ")))
    index = index_of(tmp_path, "おいしい\t\t0", "オイシイ\t\t3")
    result = lookup_pitch(index, entry, "オイシイ", "おいしい", owners(entry))
    assert result == PitchMatch(3, "オイシイ", used_fallback=False)


def test_step_4_uses_a_kana_spelling_with_one_owner(tmp_path: Path) -> None:
    # The 遇う case: あしらう belongs to this entry alone.
    entry = make_entry((kanji("遇う"),), (kana("あしらう"),))
    index = index_of(tmp_path, "あしらう\t\t3")
    result = lookup_pitch(index, entry, "遇う", "あしらう", owners(entry))
    assert result == PitchMatch(3, "あしらう", used_fallback=True)


def test_step_4_refuses_a_kana_spelling_with_two_owners(
    tmp_path: Path,
) -> None:
    # The 麦酒 case: another entry is also spelled ビール, so the
    # empty-reading row could be either word's.
    beer = make_entry((kanji("麦酒"),), (kana("ばくしゅ"), kana("ビール")))
    other_beer = make_entry((), (kana("ビール"),))
    index = index_of(tmp_path, "ビール\t\t1")
    result = lookup_pitch(
        index, beer, "麦酒", "ビール", owners(beer, other_beer)
    )
    assert result is None


def test_step_4_counts_an_owner_that_has_the_spelling_as_kanji_text(
    tmp_path: Path,
) -> None:
    # Some entries list kana in their kanji forms; they own it too.
    entry = make_entry((kanji("甲"),), (kana("こう"),))
    other = make_entry((kanji("こう"),), (kana("こう"),))
    index = index_of(tmp_path, "こう\t\t1")
    assert (
        lookup_pitch(index, entry, "甲", "こう", owners(entry, other)) is None
    )


def test_step_4_ignores_another_script_of_the_spelling(
    tmp_path: Path,
) -> None:
    # Owners are counted by the exact text, so an entry spelled コウ
    # does not share こう.
    entry = make_entry((kanji("甲"),), (kana("こう"),))
    other = make_entry((), (kana("コウ"),))
    index = index_of(tmp_path, "こう\t\t1")
    result = lookup_pitch(index, entry, "甲", "こう", owners(entry, other))
    assert result == PitchMatch(1, "こう", used_fallback=True)


def test_step_4_comes_after_the_typed_empty_row(tmp_path: Path) -> None:
    entry = make_entry((), (kana("おいしい"), kana("オイシイ")))
    index = index_of(tmp_path, "おいしい\t\t0")
    result = lookup_pitch(index, entry, "オイシイ", "おいしい", owners(entry))
    assert result == PitchMatch(0, "おいしい", used_fallback=True)


def test_no_step_finds_a_row(tmp_path: Path) -> None:
    index = index_of(tmp_path, *KORE_ROWS)
    assert lookup_pitch(index, HASHI, "箸", "はし", owners(HASHI)) is None


def test_reading_row_ignores_empty_reading_rows(tmp_path: Path) -> None:
    index = index_of(tmp_path, "これ\t\t1")
    assert reading_row(index, "これ", "これ") is None
    assert reading_row(index, "これ", "") is None


def test_reading_row_normalizes_the_reading(tmp_path: Path) -> None:
    index = index_of(tmp_path, "Ａ\tエー\t1")
    assert reading_row(index, "Ａ", "えー") == 1


def test_empty_reading_row_needs_a_form_without_kanji(
    tmp_path: Path,
) -> None:
    index = index_of(tmp_path, "これ\t\t1", "此れ\t\t0")
    assert empty_reading_row(index, "これ") == 1
    assert empty_reading_row(index, "此れ") is None


def test_spelling_owner_count() -> None:
    indexes = owners(KORE_PRONOUN, KORE_INTERJECTION, HASHI)
    assert spelling_owner_count(indexes, "これ") == 2
    assert spelling_owner_count(indexes, "此れ") == 1
    assert spelling_owner_count(indexes, "はし") == 1
    assert spelling_owner_count(indexes, "コレ") == 0


def test_spelling_owner_count_counts_an_entry_once() -> None:
    # An entry with the text as both a kanji text and a kana text.
    entry = make_entry((kanji("ルート"),), (kana("ルート"),))
    assert spelling_owner_count(owners(entry), "ルート") == 1


# ---------------------------------------------------------------------
# Lookup: a downstep larger than the reading's mora count
# ---------------------------------------------------------------------
# Such a row cannot describe the reading. It counts as missing at its
# step, and the lookup goes on with the next candidate and the next
# steps.


def test_step_1_row_too_large_falls_through_to_step_2(
    tmp_path: Path,
) -> None:
    # これ has two morae, so 3 does not fit.
    index = index_of(tmp_path, "是\tこれ\t3", "此れ\tこれ\t0")
    result = lookup_pitch(
        index, KORE_PRONOUN, "是", "これ", owners(KORE_PRONOUN)
    )
    assert result == PitchMatch(0, "此れ", used_fallback=True)


def test_step_1_row_too_large_with_no_other_row_is_none(
    tmp_path: Path,
) -> None:
    # The one such row in the real file: げんろんきかん has 7 morae.
    entry = make_entry((kanji("言論機関"),), (kana("げんろんきかん"),))
    index = index_of(tmp_path, "言論機関\tげんろんきかん\t8,7")
    result = lookup_pitch(
        index, entry, "言論機関", "げんろんきかん", owners(entry)
    )
    assert result is None


def test_typed_kana_does_not_take_a_sibling_row_that_is_too_large(
    tmp_path: Path,
) -> None:
    # The second real pair: げんろんきかん typed in kana reached the
    # same row through step 2.
    entry = make_entry((kanji("言論機関"),), (kana("げんろんきかん"),))
    index = index_of(tmp_path, "言論機関\tげんろんきかん\t8,7")
    result = lookup_pitch(
        index, entry, "げんろんきかん", "げんろんきかん", owners(entry)
    )
    assert result is None


def test_step_2_skips_a_sibling_row_too_large_and_takes_the_next(
    tmp_path: Path,
) -> None:
    # こう has two morae.
    index = index_of(tmp_path, "乙\tこう\t5", "丙\tこう\t1")
    result = lookup_pitch(
        index, FOUR_SPELLINGS, "甲", "こう", owners(FOUR_SPELLINGS)
    )
    assert result == PitchMatch(1, "丙", used_fallback=True)


def test_step_2_rows_all_too_large_fall_through_to_step_3(
    tmp_path: Path,
) -> None:
    index = index_of(tmp_path, *KORE_ROWS[:1], "此れ\tこれ\t3")
    both = owners(KORE_PRONOUN, KORE_INTERJECTION)
    result = lookup_pitch(index, KORE_PRONOUN, "これ", "これ", both)
    assert result == PitchMatch(1, "これ", used_fallback=False)


def test_step_3_row_too_large_falls_through_to_step_4(
    tmp_path: Path,
) -> None:
    # おいしい has four morae, so オイシイ's 5 does not fit.
    entry = make_entry((), (kana("おいしい"), kana("オイシイ")))
    index = index_of(tmp_path, "オイシイ\t\t5", "おいしい\t\t0")
    result = lookup_pitch(index, entry, "オイシイ", "おいしい", owners(entry))
    assert result == PitchMatch(0, "おいしい", used_fallback=True)


def test_step_3_row_too_large_with_no_step_4_row_is_none(
    tmp_path: Path,
) -> None:
    entry = make_entry((), (kana("ルート"),))
    index = index_of(tmp_path, "ルート\t\t4")
    assert (
        lookup_pitch(index, entry, "ルート", "ルート", owners(entry)) is None
    )


def test_step_3_row_too_large_and_step_4_row_too_large_is_none(
    tmp_path: Path,
) -> None:
    entry = make_entry((), (kana("おいしい"), kana("オイシイ")))
    index = index_of(tmp_path, "オイシイ\t\t5", "おいしい\t\t6")
    result = lookup_pitch(index, entry, "オイシイ", "おいしい", owners(entry))
    assert result is None


def test_step_4_row_too_large_is_none(tmp_path: Path) -> None:
    # あしらう has four morae.
    entry = make_entry((kanji("遇う"),), (kana("あしらう"),))
    index = index_of(tmp_path, "あしらう\t\t5")
    result = lookup_pitch(index, entry, "遇う", "あしらう", owners(entry))
    assert result is None


def test_step_4_row_equal_to_the_mora_count_is_used(tmp_path: Path) -> None:
    entry = make_entry((kanji("遇う"),), (kana("あしらう"),))
    index = index_of(tmp_path, "あしらう\t\t4")
    result = lookup_pitch(index, entry, "遇う", "あしらう", owners(entry))
    assert result == PitchMatch(4, "あしらう", used_fallback=True)


def test_row_equal_to_the_mora_count_is_used(tmp_path: Path) -> None:
    # Odaka: the downstep is on the last mora.
    index = index_of(tmp_path, "箸\tはし\t2")
    result = lookup_pitch(index, HASHI, "箸", "はし", owners(HASHI))
    assert result == PitchMatch(2, "箸", used_fallback=False)


def test_heiban_row_fits_every_reading(tmp_path: Path) -> None:
    index = index_of(tmp_path, "箸\tはし\t0")
    result = lookup_pitch(index, HASHI, "箸", "はし", owners(HASHI))
    assert result == PitchMatch(0, "箸", used_fallback=False)


def test_mora_count_and_not_the_character_count_decides(
    tmp_path: Path,
) -> None:
    # きょう is three characters but two morae (きょ, う).
    entry = make_entry((kanji("今日"),), (kana("きょう"),))
    too_large = index_of(tmp_path, "今日\tきょう\t3")
    assert (
        lookup_pitch(too_large, entry, "今日", "きょう", owners(entry)) is None
    )
    fits = index_of(tmp_path, "今日\tきょう\t2")
    result = lookup_pitch(fits, entry, "今日", "きょう", owners(entry))
    assert result == PitchMatch(2, "今日", used_fallback=False)


def test_the_chosen_reading_gives_the_mora_count(tmp_path: Path) -> None:
    # The typed form's empty-reading row is checked against the
    # chosen reading's morae, here おいしい (4), not the row's spelling.
    entry = make_entry((), (kana("おいしい"), kana("オイシイ")))
    index = index_of(tmp_path, "オイシイ\t\t4")
    result = lookup_pitch(index, entry, "オイシイ", "おいしい", owners(entry))
    assert result == PitchMatch(4, "オイシイ", used_fallback=False)


@pytest.mark.parametrize(
    ("downstep", "reading", "expected"),
    [
        pytest.param(0, "はし", True, id="heiban"),
        pytest.param(2, "はし", True, id="odaka"),
        pytest.param(3, "はし", False, id="one-above"),
        pytest.param(2, "きょう", True, id="small-kana-odaka"),
        pytest.param(3, "きょう", False, id="small-kana-one-above"),
        pytest.param(3, "ビール", True, id="long-vowel-mark"),
        pytest.param(3, "がっこう", True, id="small-tsu"),
        pytest.param(5, "がっこう", False, id="small-tsu-above"),
        pytest.param(0, "", True, id="empty-reading-heiban"),
        pytest.param(1, "", False, id="empty-reading-above"),
    ],
)
def test_fits_reading(downstep: int, reading: str, expected: bool) -> None:
    assert fits_reading(downstep, reading) is expected


def test_usable_keeps_a_downstep_that_fits() -> None:
    assert usable(2, "はし") == 2


def test_usable_drops_a_downstep_too_large() -> None:
    assert usable(3, "はし") is None


def test_usable_keeps_none() -> None:
    assert usable(None, "はし") is None


def test_usable_keeps_zero() -> None:
    # 0 is a downstep, not a missing row.
    assert usable(0, "はし") == 0


def test_extract_kore_owners_match_the_full_dictionary(
    jmdict_extract_indexes: LookupIndexes,
) -> None:
    # The extract keeps every entry with these spellings, so its
    # counts are the full dictionary's (scripts/cut_jmdict_extract.py).
    counts = {
        text: spelling_owner_count(jmdict_extract_indexes, text)
        for text in ("これ", "それ", "ああ", "あしらう", "ビール", "は")
    }
    assert counts == {
        "これ": 2,
        "それ": 2,
        "ああ": 3,
        "あしらう": 1,
        "ビール": 2,
        "は": 11,
    }


# ---------------------------------------------------------------------
# fallback_forms
# ---------------------------------------------------------------------


def test_fallback_forms_leave_out_the_typed_form() -> None:
    assert fallback_forms(FOUR_SPELLINGS, "乙", "こう") == (
        "甲",
        "丙",
        "丁",
        "こう",
    )


def test_fallback_forms_put_common_forms_first() -> None:
    entry = make_entry(
        (kanji("甲"), kanji("乙"), kanji("丙", common=True)),
        (kana("こう", common=True),),
    )
    assert fallback_forms(entry, "甲", "こう") == ("丙", "こう", "乙")


def test_fallback_forms_put_kanji_forms_before_kana_forms() -> None:
    entry = make_entry((kanji("甲"), kanji("乙")), (kana("こう"),))
    assert fallback_forms(entry, "甲", "こう") == ("乙", "こう")


def test_fallback_forms_for_a_typed_kana_form() -> None:
    entry = make_entry(
        (kanji("甲"), kanji("乙", common=True)), (kana("こう"), kana("コウ"))
    )
    assert fallback_forms(entry, "こう", "こう") == ("乙", "甲")


def test_fallback_forms_for_a_reading_the_entry_lacks() -> None:
    # A reading that is none of the entry's kana forms gives no form.
    assert fallback_forms(FOUR_SPELLINGS, "甲", "おつ") == ()


def test_fallback_forms_hiragana_reading_katakana_entry() -> None:
    entry = make_entry((kanji("甲"), kanji("乙")), (kana("コウ"),))
    assert fallback_forms(entry, "甲", "こう") == ("乙", "コウ")


def test_fallback_forms_katakana_reading_hiragana_entry() -> None:
    entry = make_entry((kanji("甲"), kanji("乙")), (kana("こう"),))
    assert fallback_forms(entry, "甲", "コウ") == ("乙", "こう")


def test_fallback_forms_other_script_reading_with_a_typed_kana_form() -> None:
    # The entry lists コウ alone and the card was typed as コウ, so the
    # typed form is left out even though it is the reading.
    entry = make_entry((kanji("甲"),), (kana("コウ"),))
    assert fallback_forms(entry, "コウ", "こう") == ("甲",)


def test_fallback_forms_other_script_kana_form_keeps_its_commonness() -> None:
    entry = make_entry(
        (kanji("甲"), kanji("乙")), (kana("コウ", common=True),)
    )
    assert fallback_forms(entry, "甲", "こう") == ("コウ", "乙")


def test_reading_kana_forms_exact_spelling_only_when_present() -> None:
    entry = make_entry((), (kana("こう"), kana("コウ")))
    assert reading_kana_forms(entry, "こう") == (kana("こう"),)
    assert reading_kana_forms(entry, "コウ") == (kana("コウ"),)


def test_reading_kana_forms_other_script_when_no_exact_spelling() -> None:
    entry = make_entry((), (kana("コウ"), kana("おつ")))
    assert reading_kana_forms(entry, "こう") == (kana("コウ"),)


def test_reading_kana_forms_mixed_script_reading() -> None:
    # The reading mixes both scripts, as some card readings do.
    entry = make_entry((), (kana("えーよんばん"),))
    assert reading_kana_forms(entry, "エーよんばん") == (kana("えーよんばん"),)


def test_reading_kana_forms_keeps_every_other_script_match_in_order() -> None:
    # Two forms that both match in hiragana (a hiragana and a
    # katakana spelling of a mixed reading) are kept in listed order.
    entry = make_entry((), (kana("ゴミばこ"), kana("ごみバコ")))
    assert reading_kana_forms(entry, "ごみばこ") == (
        kana("ゴミばこ"),
        kana("ごみバコ"),
    )


def test_reading_kana_forms_for_a_reading_the_entry_lacks() -> None:
    assert reading_kana_forms(FOUR_SPELLINGS, "おつ") == ()


def test_fallback_forms_for_a_kana_only_entry() -> None:
    entry = make_entry((), (kana("ああ"), kana("あー")))
    assert fallback_forms(entry, "ああ", "ああ") == ()


# ---------------------------------------------------------------------
# The pinned JMdict extract
# ---------------------------------------------------------------------


def test_extract_gomibako_falls_back_in_listed_order(
    tmp_path: Path, jmdict_extract: Dictionary
) -> None:
    # ゴミ箱 is the only common form; ごみ箱 comes before 塵箱 in the
    # entry, so its row is used.
    gomibako = jmdict_extract.entry(GOMIBAKO_ID)
    index = index_of(
        tmp_path, "塵箱\tごみばこ\t3,0", "ごみ箱\tごみばこ\t0,2,3"
    )
    result = lookup_pitch(
        index, gomibako, "ゴミ箱", "ごみばこ", owners(gomibako)
    )
    assert result == PitchMatch(0, "ごみ箱", used_fallback=True)


def test_extract_gomibako_fallback_order(jmdict_extract: Dictionary) -> None:
    gomibako = jmdict_extract.entry(GOMIBAKO_ID)
    assert fallback_forms(gomibako, "ゴミ箱", "ごみばこ") == (
        "ごみばこ",
        "ごみ箱",
        "護美箱",
        "塵箱",
        "芥箱",
    )


def test_extract_oishii_typed_in_kana_takes_the_kanji_row(
    tmp_path: Path, jmdict_extract: Dictionary
) -> None:
    oishii = jmdict_extract.entry(OISHII_ID)
    index = index_of(tmp_path, "美味しい\tおいしい\t0,3")
    result = lookup_pitch(
        index, oishii, "おいしい", "おいしい", owners(oishii)
    )
    assert result == PitchMatch(0, "美味しい", used_fallback=True)


def test_extract_oishii_typed_in_kanji_is_a_direct_hit(
    tmp_path: Path, jmdict_extract: Dictionary
) -> None:
    oishii = jmdict_extract.entry(OISHII_ID)
    index = index_of(tmp_path, "美味しい\tおいしい\t0,3")
    result = lookup_pitch(
        index, oishii, "美味しい", "おいしい", owners(oishii)
    )
    assert result == PitchMatch(0, "美味しい", used_fallback=False)


def test_extract_oishii_katakana_spelling_is_not_a_sibling(
    jmdict_extract: Dictionary,
) -> None:
    oishii = jmdict_extract.entry(OISHII_ID)
    assert fallback_forms(oishii, "おいしい", "おいしい") == (
        "美味しい",
        "旨味しい",
    )


def test_extract_gomibako_without_any_row_returns_none(
    tmp_path: Path, jmdict_extract: Dictionary
) -> None:
    gomibako = jmdict_extract.entry(GOMIBAKO_ID)
    index = index_of(tmp_path, "箸\tはし\t1")
    assert (
        lookup_pitch(index, gomibako, "ゴミ箱", "ごみばこ", owners(gomibako))
        is None
    )
