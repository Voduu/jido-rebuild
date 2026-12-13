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
    fallback_forms,
    load_pitch,
    lookup_pitch,
)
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
    assert lookup_pitch(index, HASHI, "箸", "はし") == PitchMatch(
        downstep=1, source_form="箸", used_fallback=False
    )


def test_direct_hit_uses_the_first_number(tmp_path: Path) -> None:
    index = index_of(tmp_path, "箸\tはし\t1,0")
    result = lookup_pitch(index, HASHI, "箸", "はし")
    assert result is not None
    assert result.downstep == 1


def test_direct_hit_needs_the_reading(tmp_path: Path) -> None:
    # A row for another reading of the same expression is no match.
    index = index_of(tmp_path, "箸\tばし\t1")
    assert lookup_pitch(index, HASHI, "箸", "はし") is None


def test_reading_picks_the_row_among_several(tmp_path: Path) -> None:
    hiraku = make_entry((kanji("開く"),), (kana("ひらく"), kana("あく")))
    index = index_of(tmp_path, "開く\tひらく\t2", "開く\tあく\t0")
    hiraku_result = lookup_pitch(index, hiraku, "開く", "ひらく")
    aku_result = lookup_pitch(index, hiraku, "開く", "あく")
    assert hiraku_result is not None
    assert aku_result is not None
    assert hiraku_result.downstep == 2
    assert aku_result.downstep == 0


def test_kana_only_word_matches_a_row_with_an_empty_reading(
    tmp_path: Path,
) -> None:
    aa = make_entry((), (kana("ああ"),))
    index = index_of(tmp_path, "ああ\t\t0")
    assert lookup_pitch(index, aa, "ああ", "ああ") == PitchMatch(
        downstep=0, source_form="ああ", used_fallback=False
    )


def test_katakana_word_matches_a_row_with_an_empty_reading(
    tmp_path: Path,
) -> None:
    route = make_entry((), (kana("ルート"),))
    index = index_of(tmp_path, "ルート\t\t0")
    result = lookup_pitch(index, route, "ルート", "ルート")
    assert result == PitchMatch(0, "ルート", used_fallback=False)


def test_kana_word_prefers_its_reading_row_over_the_empty_one(
    tmp_path: Path,
) -> None:
    # Both rows match a word without kanji; the row with the reading
    # comes first, whatever the file order.
    word = make_entry((), (kana("かな"),))
    index = index_of(tmp_path, "かな\t\t1", "かな\tかな\t2")
    result = lookup_pitch(index, word, "かな", "かな")
    assert result is not None
    assert result.downstep == 2


def test_digit_expression_without_kanji_matches_its_reading_row(
    tmp_path: Path,
) -> None:
    # The file gives readings to some expressions without kanji.
    two = make_entry((), (kana("ふたつ"),))
    index = index_of(tmp_path, "２つ\tふたつ\t(副)0,(名)3")
    result = lookup_pitch(index, two, "２つ", "ふたつ")
    assert result == PitchMatch(0, "２つ", used_fallback=False)


def test_kanji_word_does_not_match_a_row_with_an_empty_reading(
    tmp_path: Path,
) -> None:
    index = index_of(tmp_path, "箸\t\t1")
    assert lookup_pitch(index, HASHI, "箸", "はし") is None


def test_mixed_kanji_and_kana_word_does_not_match_an_empty_reading(
    tmp_path: Path,
) -> None:
    taberu = make_entry((kanji("食べる"),), (kana("たべる"),))
    index = index_of(tmp_path, "食べる\t\t2")
    assert lookup_pitch(index, taberu, "食べる", "たべる") is None


def test_iteration_mark_counts_as_kanji_for_the_empty_reading_rule(
    tmp_path: Path,
) -> None:
    # 々 counts as a kanji (jido.kana), so 〆 and 々 forms need a
    # reading on the row.
    word = make_entry((kanji("〆切"),), (kana("しめきり"),))
    index = index_of(tmp_path, "〆切\t\t0")
    assert lookup_pitch(index, word, "〆切", "しめきり") is None


def test_hiragana_reading_finds_a_katakana_row(tmp_path: Path) -> None:
    word = make_entry((kanji("Ａ４判"),), (kana("えーよんばん"),))
    index = index_of(tmp_path, "Ａ４判\tエーよんばん\t0")
    result = lookup_pitch(index, word, "Ａ４判", "えーよんばん")
    assert result == PitchMatch(0, "Ａ４判", used_fallback=False)


def test_katakana_reading_finds_a_hiragana_row(tmp_path: Path) -> None:
    word = make_entry((kanji("Ｔ字"),), (kana("ティーじ"),))
    index = index_of(tmp_path, "Ｔ字\tてぃーじ\t0")
    result = lookup_pitch(index, word, "Ｔ字", "ティーじ")
    assert result == PitchMatch(0, "Ｔ字", used_fallback=False)


def test_typed_form_outside_the_entry_is_still_looked_up(
    tmp_path: Path,
) -> None:
    index = index_of(tmp_path, "橋\tはし\t2")
    result = lookup_pitch(index, HASHI, "橋", "はし")
    assert result == PitchMatch(2, "橋", used_fallback=False)


def test_no_row_anywhere_returns_none(tmp_path: Path) -> None:
    index = index_of(tmp_path, "箸\tばし\t1", "端\tはし\t0")
    assert lookup_pitch(index, HASHI, "箸", "はし") is None


def test_empty_index_returns_none(tmp_path: Path) -> None:
    index = load_pitch(write_rows(tmp_path, text=""))
    assert lookup_pitch(index, HASHI, "箸", "はし") is None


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
    result = lookup_pitch(index, entry, "甲", "こう")
    assert result == PitchMatch(2, "丙", used_fallback=True)


def test_fallback_goes_to_uncommon_forms_after_common_ones_fail(
    tmp_path: Path,
) -> None:
    entry = make_entry(
        (kanji("甲"), kanji("乙"), kanji("丙", common=True)),
        (kana("こう"),),
    )
    index = index_of(tmp_path, "乙\tこう\t1")
    result = lookup_pitch(index, entry, "甲", "こう")
    assert result == PitchMatch(1, "乙", used_fallback=True)


def test_fallback_uses_listed_order_when_no_form_is_common(
    tmp_path: Path,
) -> None:
    # 丙 and 丁 have rows; 丙 is listed first.
    index = index_of(tmp_path, "丁\tこう\t3", "丙\tこう\t2")
    result = lookup_pitch(index, FOUR_SPELLINGS, "甲", "こう")
    assert result == PitchMatch(2, "丙", used_fallback=True)


def test_fallback_uses_listed_order_among_common_forms(
    tmp_path: Path,
) -> None:
    entry = make_entry(
        (kanji("甲"), kanji("乙", common=True), kanji("丙", common=True)),
        (kana("こう"),),
    )
    index = index_of(tmp_path, "丙\tこう\t2", "乙\tこう\t1")
    result = lookup_pitch(index, entry, "甲", "こう")
    assert result == PitchMatch(1, "乙", used_fallback=True)


def test_fallback_needs_the_same_reading(tmp_path: Path) -> None:
    # The sibling has a row, but for another reading.
    entry = make_entry(
        (kanji("甲"), kanji("乙")), (kana("こう"), kana("おつ"))
    )
    index = index_of(tmp_path, "乙\tおつ\t1")
    assert lookup_pitch(index, entry, "甲", "こう") is None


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
    assert lookup_pitch(index, entry, "甲", "こう") is None


def test_fallback_takes_a_sibling_named_in_the_applies_to_list(
    tmp_path: Path,
) -> None:
    entry = make_entry(
        (kanji("甲"), kanji("乙"), kanji("丙")),
        (kana("こう", applies_to=("甲", "丙")),),
    )
    index = index_of(tmp_path, "乙\tこう\t1", "丙\tこう\t2")
    result = lookup_pitch(index, entry, "甲", "こう")
    assert result == PitchMatch(2, "丙", used_fallback=True)


def test_fallback_does_not_use_an_empty_reading_row_of_a_kanji_sibling(
    tmp_path: Path,
) -> None:
    index = index_of(tmp_path, "乙\t\t1")
    assert lookup_pitch(index, FOUR_SPELLINGS, "甲", "こう") is None


def test_typed_kana_falls_back_to_a_kanji_sibling(tmp_path: Path) -> None:
    oishii = make_entry(
        (kanji("美味しい", common=True), kanji("旨味しい")),
        (kana("おいしい", common=True), kana("オイシイ")),
    )
    index = index_of(tmp_path, "美味しい\tおいしい\t0,3")
    result = lookup_pitch(index, oishii, "おいしい", "おいしい")
    assert result == PitchMatch(0, "美味しい", used_fallback=True)


def test_typed_kanji_falls_back_to_the_kana_form_of_the_reading(
    tmp_path: Path,
) -> None:
    # The kana form spelled as the reading is a sibling, and as a
    # form without kanji it matches a row with an empty reading.
    entry = make_entry((kanji("甲"),), (kana("こう"),))
    index = index_of(tmp_path, "こう\t\t1")
    result = lookup_pitch(index, entry, "甲", "こう")
    assert result == PitchMatch(1, "こう", used_fallback=True)


def test_kana_form_with_another_spelling_is_not_a_sibling(
    tmp_path: Path,
) -> None:
    # コウ is a katakana spelling, not the reading こう itself.
    entry = make_entry((kanji("甲"),), (kana("こう"), kana("コウ")))
    index = index_of(tmp_path, "コウ\t\t1")
    assert lookup_pitch(index, entry, "甲", "こう") is None


def test_typed_form_row_wins_over_a_common_sibling(tmp_path: Path) -> None:
    # The fallback runs only when the typed form has no row, so the
    # typed form is never replaced by a sibling that also has one.
    entry = make_entry(
        (kanji("甲"), kanji("乙", common=True)), (kana("こう"),)
    )
    index = index_of(tmp_path, "乙\tこう\t1", "甲\tこう\t2")
    result = lookup_pitch(index, entry, "甲", "こう")
    assert result == PitchMatch(2, "甲", used_fallback=False)


def test_fallback_result_names_the_source_and_not_a_new_expression(
    tmp_path: Path,
) -> None:
    # The result carries the downstep, the source form and the flag
    # only; nothing in it replaces the card's Expression.
    index = index_of(tmp_path, "乙\tこう\t1")
    result = lookup_pitch(index, FOUR_SPELLINGS, "甲", "こう")
    fields = [field.name for field in dataclasses.fields(PitchMatch)]
    assert fields == ["downstep", "source_form", "used_fallback"]
    assert result == PitchMatch(1, "乙", used_fallback=True)


def test_result_is_immutable(tmp_path: Path) -> None:
    index = index_of(tmp_path, "箸\tはし\t1")
    result = lookup_pitch(index, HASHI, "箸", "はし")
    assert result is not None
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.downstep = 2  # type: ignore[misc]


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
    result = lookup_pitch(index, gomibako, "ゴミ箱", "ごみばこ")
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
    result = lookup_pitch(index, oishii, "おいしい", "おいしい")
    assert result == PitchMatch(0, "美味しい", used_fallback=True)


def test_extract_oishii_typed_in_kanji_is_a_direct_hit(
    tmp_path: Path, jmdict_extract: Dictionary
) -> None:
    oishii = jmdict_extract.entry(OISHII_ID)
    index = index_of(tmp_path, "美味しい\tおいしい\t0,3")
    result = lookup_pitch(index, oishii, "美味しい", "おいしい")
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
    assert lookup_pitch(index, gomibako, "ゴミ箱", "ごみばこ") is None
