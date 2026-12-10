"""Tests for jido.cards.furigana: loader, lookup, Reading field.

All data is made up in this file and written to a temporary file;
the real JmdictFurigana.json is never read here.
"""

import json
from pathlib import Path

import pytest

from jido.cards.furigana import (
    DuplicateKey,
    FuriganaFormatError,
    FuriganaIndex,
    FuriganaResult,
    FuriganaSegment,
    FuriganaStatus,
    StepOutcome,
    bracket_format,
    contains_kanji,
    is_kanji,
    load_furigana,
    lookup_furigana,
    reading_field,
    step_outcome,
)
from jido.kana import reading_to_kana

BYTE_ORDER_MARK = "﻿"

# Made-up rows in the JmdictFurigana shape.
TABERU = {
    "text": "食べる",
    "reading": "たべる",
    "furigana": [{"ruby": "食", "rt": "た"}, {"ruby": "べ"}, {"ruby": "る"}],
}
KANJI = {
    "text": "漢字",
    "reading": "かんじ",
    "furigana": [{"ruby": "漢", "rt": "かん"}, {"ruby": "字", "rt": "じ"}],
}
# One part covers two kanji with a single rt (a jukujikun reading).
KYOU = {
    "text": "今日",
    "reading": "きょう",
    "furigana": [{"ruby": "今日", "rt": "きょう"}],
}
OFURO = {
    "text": "お風呂",
    "reading": "おふろ",
    "furigana": [{"ruby": "お"}, {"ruby": "風呂", "rt": "ふろ"}],
}
# Two rows for one text with different readings (the 開く case).
HIRAKU = {
    "text": "開く",
    "reading": "ひらく",
    "furigana": [{"ruby": "開", "rt": "ひら"}, {"ruby": "く"}],
}
AKU = {
    "text": "開く",
    "reading": "あく",
    "furigana": [{"ruby": "開", "rt": "あ"}, {"ruby": "く"}],
}
HITOBITO = {
    "text": "人々",
    "reading": "ひとびと",
    "furigana": [{"ruby": "人", "rt": "ひと"}, {"ruby": "々", "rt": "びと"}],
}
# A kana-only text with a row, to show the Expression decides.
OISHII_ROW = {
    "text": "おいしい",
    "reading": "おいしい",
    "furigana": [{"ruby": "おいしい"}],
}
# Kanji, then kana, then kanji: the space goes only before 物.
TABEMONO_SPACED = {
    "text": "食べ物",
    "reading": "たべもの",
    "furigana": [
        {"ruby": "食", "rt": "た"},
        {"ruby": "べ"},
        {"ruby": "物", "rt": "もの"},
    ],
}

ALL_ROWS = [
    TABERU,
    KANJI,
    KYOU,
    OFURO,
    HIRAKU,
    AKU,
    HITOBITO,
    OISHII_ROW,
    TABEMONO_SPACED,
]


def write_json(path: Path, data: object, prefix: str = "") -> Path:
    """Write data as JSON, with an optional text prefix."""
    path.write_text(prefix + json.dumps(data, ensure_ascii=False), "utf-8")
    return path


@pytest.fixture
def index(tmp_path: Path) -> FuriganaIndex:
    return load_furigana(write_json(tmp_path / "furigana.json", ALL_ROWS))


def found(index: FuriganaIndex, expression: str, reading: str) -> str:
    """Look up and build the field, asserting the status is FOUND."""
    result = lookup_furigana(index, expression, reading)
    assert result.status is FuriganaStatus.FOUND
    return reading_field(reading, result)


# ---------------------------------------------------------------------
# FOUND and the bracket format
# ---------------------------------------------------------------------


def test_taberu_segments(index: FuriganaIndex) -> None:
    result = lookup_furigana(index, "食べる", "たべる")
    assert result == FuriganaResult(
        FuriganaStatus.FOUND,
        (
            FuriganaSegment("食", "た"),
            FuriganaSegment("べ", None),
            FuriganaSegment("る", None),
        ),
    )


def test_taberu_field_and_round_trip(index: FuriganaIndex) -> None:
    field = found(index, "食べる", "たべる")
    assert field == "食[た]べる"
    assert reading_to_kana(field) == "たべる"


def test_kanji_field_has_no_space_between_brackets(
    index: FuriganaIndex,
) -> None:
    field = found(index, "漢字", "かんじ")
    assert field == "漢[かん]字[じ]"
    assert reading_to_kana(field) == "かんじ"


def test_segment_with_several_kanji_and_one_rt(index: FuriganaIndex) -> None:
    result = lookup_furigana(index, "今日", "きょう")
    assert result.segments == (FuriganaSegment("今日", "きょう"),)
    field = reading_field("きょう", result)
    assert field == "今日[きょう]"
    assert reading_to_kana(field) == "きょう"


def test_space_before_bracket_after_leading_kana(
    index: FuriganaIndex,
) -> None:
    field = found(index, "お風呂", "おふろ")
    assert field == "お 風呂[ふろ]"
    assert reading_to_kana(field) == "おふろ"


def test_space_before_bracket_after_kana_in_the_middle(
    index: FuriganaIndex,
) -> None:
    field = found(index, "食べ物", "たべもの")
    assert field == "食[た]べ 物[もの]"
    assert reading_to_kana(field) == "たべもの"


def test_each_reading_of_one_text_finds_its_own_row(
    index: FuriganaIndex,
) -> None:
    assert found(index, "開く", "ひらく") == "開[ひら]く"
    assert found(index, "開く", "あく") == "開[あ]く"


def test_iteration_mark_counts_as_kanji_in_lookup(
    index: FuriganaIndex,
) -> None:
    field = found(index, "人々", "ひとびと")
    assert field == "人[ひと]々[びと]"
    assert reading_to_kana(field) == "ひとびと"


def test_bracket_format_of_no_segments_is_empty() -> None:
    assert bracket_format(()) == ""


def test_bracket_format_kana_only_segments() -> None:
    segments = (FuriganaSegment("お", None), FuriganaSegment("い", None))
    assert bracket_format(segments) == "おい"


def test_bracket_format_kana_after_bracket_gets_no_space() -> None:
    segments = (FuriganaSegment("見", "み"), FuriganaSegment("る", None))
    assert bracket_format(segments) == "見[み]る"


def test_bracket_format_writes_empty_rt_as_given() -> None:
    # The reference wrote any rt that was present, even an empty one.
    assert bracket_format((FuriganaSegment("字", ""),)) == "字[]"


# ---------------------------------------------------------------------
# NOT_APPLICABLE
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("expression", "reading"),
    [
        ("ルート", "ルート"),
        ("おいしい", "おいしい"),
        ("ツアー", "ツアー"),
        ("ダウンジャケット", "ダウンジャケット"),
        ("Tシャツ", "ティーシャツ"),
    ],
)
def test_kana_only_expression_is_not_applicable(
    index: FuriganaIndex, expression: str, reading: str
) -> None:
    result = lookup_furigana(index, expression, reading)
    assert result == FuriganaResult(FuriganaStatus.NOT_APPLICABLE)
    assert result.segments == ()
    assert reading_field(reading, result) == reading


def test_not_applicable_even_when_the_file_has_a_row(
    index: FuriganaIndex,
) -> None:
    # おいしい has a row in the made-up data; the Expression decides.
    result = lookup_furigana(index, "おいしい", "おいしい")
    assert result.status is FuriganaStatus.NOT_APPLICABLE


def test_empty_expression_is_not_applicable(index: FuriganaIndex) -> None:
    result = lookup_furigana(index, "", "")
    assert result.status is FuriganaStatus.NOT_APPLICABLE


# ---------------------------------------------------------------------
# NO_DATA and MISMATCHED_READING
# ---------------------------------------------------------------------


def test_text_without_row_is_no_data(index: FuriganaIndex) -> None:
    result = lookup_furigana(index, "山", "やま")
    assert result == FuriganaResult(FuriganaStatus.NO_DATA)
    assert reading_field("やま", result) == "やま"


def test_other_written_form_is_not_tried(index: FuriganaIndex) -> None:
    # 喰べる is another spelling of 食べる; there is no fallback.
    result = lookup_furigana(index, "喰べる", "たべる")
    assert result.status is FuriganaStatus.NO_DATA


def test_rows_for_other_readings_only_is_mismatched(
    index: FuriganaIndex,
) -> None:
    result = lookup_furigana(index, "開く", "ひらける")
    assert result == FuriganaResult(FuriganaStatus.MISMATCHED_READING)
    assert reading_field("ひらける", result) == "ひらける"


def test_reading_in_katakana_does_not_match_hiragana_row(
    index: FuriganaIndex,
) -> None:
    # The reading must match exactly, as in the reference.
    result = lookup_furigana(index, "漢字", "カンジ")
    assert result.status is FuriganaStatus.MISMATCHED_READING
    assert reading_field("カンジ", result) == "カンジ"


def test_expression_must_match_exactly(index: FuriganaIndex) -> None:
    result = lookup_furigana(index, "食べる ", "たべる")
    assert result.status is FuriganaStatus.NO_DATA


def test_empty_index_gives_no_data(tmp_path: Path) -> None:
    empty = load_furigana(write_json(tmp_path / "empty.json", []))
    assert lookup_furigana(empty, "漢字", "かんじ").status is (
        FuriganaStatus.NO_DATA
    )


# ---------------------------------------------------------------------
# Kanji test
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "character",
    ["漢", "々", "㐀", "一", "鿿", "豈", "\U00020b9f"],
)
def test_is_kanji_true(character: str) -> None:
    assert is_kanji(character)


@pytest.mark.parametrize(
    "character",
    ["あ", "ア", "ー", "ヶ", "〆", "〇", "〃", "A", "1", "・", "", "漢字"],
)
def test_is_kanji_false(character: str) -> None:
    assert not is_kanji(character)


def test_contains_kanji() -> None:
    assert contains_kanji("食べる")
    assert contains_kanji("々")
    assert contains_kanji("Tシャツ姿")
    assert not contains_kanji("ルート")
    assert not contains_kanji("")


def test_lone_iteration_mark_expression_is_looked_up(
    index: FuriganaIndex,
) -> None:
    # 々 alone has no row here, so it is NO_DATA, not NOT_APPLICABLE.
    result = lookup_furigana(index, "々", "のま")
    assert result.status is FuriganaStatus.NO_DATA


# ---------------------------------------------------------------------
# Loader
# ---------------------------------------------------------------------


def test_loader_counts(index: FuriganaIndex) -> None:
    assert index.row_count == len(ALL_ROWS)
    # 開く has two rows, so there is one text fewer than rows.
    assert index.text_count == len(ALL_ROWS) - 1
    assert index.duplicate_keys == ()


def test_loader_accepts_byte_order_mark(tmp_path: Path) -> None:
    path = write_json(tmp_path / "bom.json", [KANJI], BYTE_ORDER_MARK)
    loaded = load_furigana(path)
    assert loaded.row_count == 1
    assert found(loaded, "漢字", "かんじ") == "漢[かん]字[じ]"


def test_loader_keeps_first_of_duplicate_keys(tmp_path: Path) -> None:
    second = {
        "text": "漢字",
        "reading": "かんじ",
        "furigana": [{"ruby": "漢字", "rt": "かんじ"}],
    }
    path = write_json(tmp_path / "dupes.json", [KANJI, TABERU, second])
    loaded = load_furigana(path)
    assert loaded.row_count == 3
    assert loaded.text_count == 2
    assert loaded.duplicate_keys == (DuplicateKey("漢字", "かんじ", 1, 3),)
    assert found(loaded, "漢字", "かんじ") == "漢[かん]字[じ]"


def test_loader_keeps_row_order_of_readings(index: FuriganaIndex) -> None:
    assert list(index.rows_by_text["開く"]) == ["ひらく", "あく"]


def test_index_mappings_are_read_only(index: FuriganaIndex) -> None:
    with pytest.raises(TypeError):
        index.rows_by_text["新"] = {}  # type: ignore[index]
    with pytest.raises(TypeError):
        index.rows_by_text["開く"]["新"] = ()  # type: ignore[index]


@pytest.mark.parametrize(
    ("data", "found_type"),
    [
        ({"rows": []}, "dict"),
        ("text", "str"),
        (42, "int"),
        (None, "NoneType"),
    ],
)
def test_loader_rejects_non_array(
    tmp_path: Path, data: object, found_type: str
) -> None:
    path = write_json(tmp_path / "bad.json", data)
    with pytest.raises(FuriganaFormatError) as caught:
        load_furigana(path)
    message = str(caught.value)
    assert "expected a JSON array of rows" in message
    assert f"found {found_type}" in message
    assert str(path) in message


def test_loader_rejects_invalid_json(tmp_path: Path) -> None:
    path = tmp_path / "broken.json"
    path.write_text('[{"text": "漢字",', encoding="utf-8")
    with pytest.raises(FuriganaFormatError, match="not valid JSON"):
        load_furigana(path)


def test_loader_error_is_a_value_error() -> None:
    assert issubclass(FuriganaFormatError, ValueError)


def test_loader_missing_file_raises_os_error(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_furigana(tmp_path / "absent.json")


@pytest.mark.parametrize("missing", ["text", "reading", "furigana"])
def test_loader_missing_field_names_row(tmp_path: Path, missing: str) -> None:
    broken = {key: value for key, value in KANJI.items() if key != missing}
    path = write_json(tmp_path / "missing.json", [TABERU, broken])
    with pytest.raises(FuriganaFormatError) as caught:
        load_furigana(path)
    assert f"row 2: missing field {missing!r}" in str(caught.value)


def test_loader_missing_ruby_names_row_and_part(tmp_path: Path) -> None:
    broken = {
        "text": "漢字",
        "reading": "かんじ",
        "furigana": [{"ruby": "漢", "rt": "かん"}, {"rt": "じ"}],
    }
    path = write_json(tmp_path / "ruby.json", [broken])
    with pytest.raises(FuriganaFormatError) as caught:
        load_furigana(path)
    assert "row 1, part 2: missing field 'ruby'" in str(caught.value)


def test_loader_rejects_row_that_is_not_object(tmp_path: Path) -> None:
    path = write_json(tmp_path / "list.json", [TABERU, ["漢字"]])
    with pytest.raises(FuriganaFormatError) as caught:
        load_furigana(path)
    assert "row 2: expected an object, found list" in str(caught.value)


def test_loader_rejects_part_that_is_not_object(tmp_path: Path) -> None:
    broken = {"text": "漢字", "reading": "かんじ", "furigana": ["漢"]}
    path = write_json(tmp_path / "part.json", [broken])
    with pytest.raises(FuriganaFormatError) as caught:
        load_furigana(path)
    assert "row 1, part 1: expected an object, found str" in str(caught.value)


@pytest.mark.parametrize(
    ("field", "value", "expected"),
    [
        ("text", 1, "a string"),
        ("reading", None, "a string"),
        ("furigana", "漢[かん]", "a list"),
    ],
)
def test_loader_rejects_wrong_field_type(
    tmp_path: Path, field: str, value: object, expected: str
) -> None:
    broken = dict(KANJI, **{field: value})
    path = write_json(tmp_path / "type.json", [broken])
    with pytest.raises(FuriganaFormatError) as caught:
        load_furigana(path)
    assert f"row 1: field {field!r} must be {expected}" in str(caught.value)


@pytest.mark.parametrize("value", [None, 5, ["か"]])
def test_loader_rejects_rt_that_is_not_string(
    tmp_path: Path, value: object
) -> None:
    broken = {
        "text": "字",
        "reading": "じ",
        "furigana": [{"ruby": "字", "rt": value}],
    }
    path = write_json(tmp_path / "rt.json", [broken])
    with pytest.raises(FuriganaFormatError) as caught:
        load_furigana(path)
    assert "row 1, part 1: field 'rt' must be a string" in str(caught.value)


def test_loader_ignores_extra_keys(tmp_path: Path) -> None:
    extra = dict(KANJI, note="ignored")
    loaded = load_furigana(write_json(tmp_path / "extra.json", [extra]))
    assert found(loaded, "漢字", "かんじ") == "漢[かん]字[じ]"


def test_loader_accepts_row_with_no_parts(tmp_path: Path) -> None:
    # The real file has no such row; an empty list gives an empty
    # field, and nothing in the design rules it out.
    empty = {"text": "字", "reading": "じ", "furigana": []}
    loaded = load_furigana(write_json(tmp_path / "noparts.json", [empty]))
    result = lookup_furigana(loaded, "字", "じ")
    assert result == FuriganaResult(FuriganaStatus.FOUND, ())
    assert reading_field("じ", result) == ""


# ---------------------------------------------------------------------
# Step marks and log wording (design doc 12.1)
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "mark", "wording"),
    [
        (FuriganaStatus.FOUND, "✓", ""),
        (FuriganaStatus.NOT_APPLICABLE, "–", "not applicable"),
        (FuriganaStatus.NO_DATA, "✗", "no data found"),
        (FuriganaStatus.MISMATCHED_READING, "✗", "mismatched reading"),
    ],
)
def test_step_outcome(status: FuriganaStatus, mark: str, wording: str) -> None:
    assert step_outcome(status) == StepOutcome(mark, wording)


def test_every_status_has_an_outcome() -> None:
    for status in FuriganaStatus:
        assert isinstance(step_outcome(status), StepOutcome)


def test_result_is_frozen() -> None:
    result = FuriganaResult(FuriganaStatus.NO_DATA)
    with pytest.raises(AttributeError):
        result.status = FuriganaStatus.FOUND  # type: ignore[misc]
