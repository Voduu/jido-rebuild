"""Tests for reading_to_kana (kana.py, design doc 6.5).

The Reading field holds furigana in bracket format. Each base
followed by a bracket becomes the bracket's contents, kana outside
the brackets stays, and every space is removed. The base is the run
of characters before the bracket that are not whitespace, a bracket
or kana (U+3040 to U+30FF), the rule of the parity script's former
helper (furigana_to_kana). Malformed input keeps the helper's
behavior; where that result looks wrong, a comment above the test
says so.
"""

import pytest

from jido.kana import reading_to_kana

# ---------------------------------------------------------------------
# The worked examples of the task
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("reading", "expected"),
    [
        ("食[た]べる", "たべる"),
        ("漢[かん]字[じ]", "かんじ"),
        ("漢[かん] 字[じ]", "かんじ"),
        (" 食[た]べる", "たべる"),
        ("お 風呂[ふろ]", "おふろ"),
        ("飲[の]み 物[もの]", "のみもの"),
        ("ルート", "ルート"),
        ("おいしい", "おいしい"),
        ("", ""),
    ],
)
def test_worked_examples(reading: str, expected: str) -> None:
    assert reading_to_kana(reading) == expected


# ---------------------------------------------------------------------
# The inputs of the former helper's tests, with the same results
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("reading", "expected"),
    [
        ("食[た]べる", "たべる"),
        ("漢[かん]字[じ]", "かんじ"),
        ("晩[ばん]ご 飯[はん]", "ばんごはん"),
        ("今[こん]晩[ばん]", "こんばん"),
        ("コーヒー", "コーヒー"),
        ("たべる", "たべる"),
    ],
)
def test_former_helper_examples(reading: str, expected: str) -> None:
    assert reading_to_kana(reading) == expected


def test_a_multi_kanji_base_is_read_as_one() -> None:
    assert reading_to_kana("母親[ははおや]") == "ははおや"


def test_katakana_before_a_kanji_stays() -> None:
    assert reading_to_kana("ゴミ 箱[ばこ]") == "ゴミばこ"


# The kanji 一 has no bracket, so it stays and the result is not
# plain kana.
def test_a_kanji_without_a_bracket_stays() -> None:
    assert reading_to_kana("一 人[にん]") == "一にん"


def test_html_and_spaces_are_removed() -> None:
    assert reading_to_kana("<b>食[た]</b>&nbsp;べる ") == "たべる"


def test_empty_field() -> None:
    assert reading_to_kana("") == ""


# ---------------------------------------------------------------------
# The base of a bracket
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("reading", "expected"),
    [
        # Kana is never part of the base, so a missing space before a
        # kanji does not swallow the kana before it. The last three
        # are real Reading fields from the export.
        ("お風呂[ふろ]", "おふろ"),
        ("焼[や]き鳥[とり]", "やきとり"),
        ("付[つ]き合[あ]う", "つきあう"),
        ("風[か]邪[ぜ] を引[ひ]く", "かぜをひく"),
        # Okurigana after the bracket.
        ("大[おお]きい", "おおきい"),
        ("一[ひと]つ", "ひとつ"),
        # Katakana after the bracket stays katakana.
        ("消[け]しゴム", "けしゴム"),
        # The iteration mark 々 is not kana, so it belongs to the base.
        ("時々[ときどき]", "ときどき"),
        ("日本語[にほんご]", "にほんご"),
        # A Latin letter, half-width or full-width, can be a base.
        ("T[てぃー]シャツ", "てぃーシャツ"),
        ("Ｔ[てぃー]シャツ", "てぃーシャツ"),
    ],
)
def test_base_rule(reading: str, expected: str) -> None:
    assert reading_to_kana(reading) == expected


def test_a_space_marks_where_a_base_starts() -> None:
    # The half-width katakana are outside U+3040 to U+30FF; the space
    # keeps them out of the base.
    assert reading_to_kana("ｶﾀ 字[じ]") == "ｶﾀじ"
    assert reading_to_kana("・ 字[じ]") == "・じ"
    assert reading_to_kana("〜 年[ねん]") == "〜ねん"


# Half-width katakana are outside U+3040 to U+30FF, so without a space
# they become part of the base and are lost.
def test_half_width_katakana_before_a_kanji_without_a_space() -> None:
    assert reading_to_kana("ｶﾀ字[じ]") == "じ"


# The wave dash 〜 is outside U+3040 to U+30FF, so without a space it
# becomes part of the base and is lost.
def test_wave_dash_before_a_kanji_without_a_space() -> None:
    assert reading_to_kana("〜年[ねん]") == "ねん"


# ---------------------------------------------------------------------
# Kana without brackets
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "reading",
    ["ルート", "おいしい", "コーヒー", "ﾙｰﾄ", "ダウンジャケット", "すげー"],
)
def test_reading_without_brackets_comes_back_unchanged(reading: str) -> None:
    assert reading_to_kana(reading) == reading


def test_no_conversion_between_hiragana_and_katakana() -> None:
    # A katakana bracket stays katakana, next to hiragana okurigana.
    assert reading_to_kana("食[タ]べる") == "タべる"


# ---------------------------------------------------------------------
# Whitespace
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("reading", "expected"),
    [
        ("食[た]べる  ", "たべる"),  # trailing spaces
        ("  食[た]べる  ", "たべる"),  # both ends
        ("食[た]べる\n", "たべる"),  # newline
        ("食[た]\tべる", "たべる"),  # tab
        ("お　風呂[ふろ]", "おふろ"),  # ideographic space
        ("お 風呂[ふろ]", "おふろ"),  # non-breaking space
        ("たべ る", "たべる"),  # a space between kana
        ("食[た べ]る", "たべる"),  # a space inside a bracket
        ("   ", ""),  # spaces only
    ],
)
def test_every_space_is_removed(reading: str, expected: str) -> None:
    assert reading_to_kana(reading) == expected


# ---------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("reading", "expected"),
    [
        # A real Reading field from the export: the bold tag closes
        # inside the bracket.
        ("目[もく<b>]</b>次[じ]", "もくじ"),
        ("食[た]べる<br>", "たべる"),
        ("食<i>[た]</i>べる", "たべる"),
        ('<span style="color: red">漢</span>[かん]', "かん"),
        ("食[た]&nbsp;べる", "たべる"),
        ("食[&#12383;]べる", "たべる"),  # numeric entity for た
        ("食[た]べる&amp;", "たべる&"),
    ],
)
def test_html_is_removed_before_the_brackets_are_read(
    reading: str, expected: str
) -> None:
    assert reading_to_kana(reading) == expected


# Entities are unescaped after the tags are removed, so escaped tag
# text becomes `<b>` and is then swallowed into the base of 食.
def test_escaped_tag_text_joins_the_base() -> None:
    assert reading_to_kana("&lt;b&gt;食[た]べる") == "たべる"


# ---------------------------------------------------------------------
# Malformed input (the former helper's behavior, recorded)
# ---------------------------------------------------------------------


# An unclosed bracket is not read, so the kanji and the bracket stay.
def test_unclosed_bracket_stays() -> None:
    assert reading_to_kana("食[た") == "食[た"


# Only the closed bracket is read; the unclosed one stays.
def test_closed_then_unclosed_bracket() -> None:
    assert reading_to_kana("食[た]べ[る") == "たべ[る"


def test_stray_closing_bracket_stays() -> None:
    assert reading_to_kana("食]べる") == "食]べる"


# A bracket with no base before it is not read and stays.
def test_bracket_without_a_base_stays() -> None:
    assert reading_to_kana("[た]べる") == "[た]べる"


# A bracket right after kana has no base (kana is never a base), so
# the whole field stays with its bracket.
def test_bracket_right_after_kana_stays() -> None:
    assert reading_to_kana("振り返る[ふりかえる]") == "振り返る[ふりかえる]"


# An empty bracket replaces its base with nothing, so 食 is lost.
def test_empty_bracket_drops_its_base() -> None:
    assert reading_to_kana("食[]べる") == "べる"


# A nested bracket ends at the first `]`, so `[x]` is kept as text.
def test_nested_bracket_ends_at_the_first_closing_bracket() -> None:
    assert reading_to_kana("食[た[x]]べる") == "た[x]べる"
