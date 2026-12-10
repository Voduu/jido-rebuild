"""Tests for reading_to_kana (kana.py, design doc 6.5).

The Reading field holds furigana in bracket format. Each base
followed by a bracket becomes the bracket's contents, kana outside
the brackets stays, and every space is removed. The base is the run
of characters right before the bracket that are not whitespace or a
bracket, so it begins after the last space, the last `]` or the
start of the text (Rule B, task 17c; Anki's furigana filter reads it
the same way). Malformed input keeps the former helper's behavior
except where Rule B changes it; where a result looks wrong, a
comment above the test says so.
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


# ---------------------------------------------------------------------
# The base of a bracket
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("reading", "expected"),
    [
        # Rule B: with no space, the kana お joins the base of 風呂.
        ("お風呂[ふろ]", "ふろ"),
        # The generated format puts a space before a kanji that
        # follows kana, so the kana stays out of the base.
        ("お 風呂[ふろ]", "おふろ"),
        ("食[た]べ 物[もの]", "たべもの"),
        # A base begins after the previous `]`, so a kana ruby reads.
        ("何[なん]ヶ[か]月[げつ]", "なんかげつ"),
        # One segment whose base holds kana (ヶ).
        ("一ヶ月[いっかげつ]", "いっかげつ"),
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


# Real Reading fields from the export with no space between the kana
# and the next kanji. The stored fields are malformed (Anki shows
# them wrongly too) and are fixed by hand in Anki; under Rule B the
# kana joins the next base and is lost.
@pytest.mark.parametrize(
    ("reading", "expected"),
    [
        ("焼[や]き鳥[とり]", "やとり"),
        ("付[つ]き合[あ]う", "つあう"),
        ("風[か]邪[ぜ] を引[ひ]く", "かぜひく"),
    ],
)
def test_malformed_real_fields_without_a_space(
    reading: str, expected: str
) -> None:
    assert reading_to_kana(reading) == expected


# The same three fields with the space inserted before the kanji that
# follows the kana, as the fix in Anki writes them.
@pytest.mark.parametrize(
    ("reading", "expected"),
    [
        ("焼[や]き 鳥[とり]", "やきとり"),
        ("付[つ]き 合[あ]う", "つきあう"),
        ("風[か]邪[ぜ]を 引[ひ]く", "かぜをひく"),
    ],
)
def test_real_fields_with_the_space_inserted(
    reading: str, expected: str
) -> None:
    assert reading_to_kana(reading) == expected


def test_a_space_marks_where_a_base_starts() -> None:
    # The space keeps the half-width katakana, the wave dash 〜 and
    # the middle dot ・ out of the base.
    assert reading_to_kana("ｶﾀ 字[じ]") == "ｶﾀじ"
    assert reading_to_kana("〜 年[ねん]") == "〜ねん"
    assert reading_to_kana("・ 字[じ]") == "・じ"


# Without a space, half-width katakana become part of the base and
# are lost.
def test_half_width_katakana_before_a_kanji_without_a_space() -> None:
    assert reading_to_kana("ｶﾀ字[じ]") == "じ"


# Without a space, the wave dash 〜 becomes part of the base and is
# lost.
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
        # 17d: the tag before the bracket ends the base, so 食 has no
        # bracket and the bracket has no base.
        ("食<i>[た]</i>べる", "食[た]べる"),
        # 17d: the closing tag ends the base, so 漢 keeps no bracket.
        ('<span style="color: red">漢</span>[かん]', "漢[かん]"),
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
# Block-level tags
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("reading", "expected"),
    [
        # A block tag ends the base like a space does, so the kanji
        # without a bracket stays, as in 一 人[にん].
        ("一<br>人[にん]", "一にん"),
        ("<div>一</div><div>人[ひと]</div>", "一ひと"),
        # Self-closing, upper-case and closing forms.
        ("一<br/>人[にん]", "一にん"),
        ("一<br />人[にん]", "一にん"),
        ("一<BR />人[にん]", "一にん"),
        ("一<Br>人[にん]", "一にん"),
        ("一</div>人[にん]", "一にん"),
        ("一<DIV>人[にん]", "一にん"),
        ('一<div class="x">人[にん]', "一にん"),
        # A paragraph and a list item between two words.
        ("<p>食[た]べる</p><p>飲[の]む</p>", "たべるのむ"),
        ("一<p>人[にん]", "一にん"),
        ("<ul><li>一</li><li>人[にん]</li></ul>", "一にん"),
        ("<ol><li>食[た]べる</li><li>飲[の]む</li></ol>", "たべるのむ"),
        # Every other block tag of the list.
        ("一<hr>人[にん]", "一にん"),
        ("一<table><tr><td>人[にん]</td></tr></table>", "一にん"),
        ("一</td><td>人[にん]", "一にん"),
        ("一</th><th>人[にん]", "一にん"),
        ("一<h1>人[にん]</h1>", "一にん"),
        ("一<h2>人[にん]</h2>", "一にん"),
        ("一<h3>人[にん]</h3>", "一にん"),
        ("一<h4>人[にん]</h4>", "一にん"),
        ("一<h5>人[にん]</h5>", "一にん"),
        ("一<H6>人[にん]</H6>", "一にん"),
        # A block tag at the end of a field leaves no trace.
        ("食[た]べる<br>", "たべる"),
        ("<div>食[た]べる</div>", "たべる"),
    ],
)
def test_block_tag_becomes_a_space(reading: str, expected: str) -> None:
    assert reading_to_kana(reading) == expected


# The block tags added after the second review. Each one ends the base
# like a space does, so the result matches 一 人[にん].
@pytest.mark.parametrize(
    "tag",
    [
        "blockquote",
        "section",
        "article",
        "header",
        "footer",
        "nav",
        "aside",
        "main",
        "figure",
        "figcaption",
        "dl",
        "dt",
        "dd",
        "pre",
        "form",
        "fieldset",
        "address",
        "caption",
        "thead",
        "tbody",
        "tfoot",
    ],
)
def test_added_block_tag_becomes_a_space(tag: str) -> None:
    expected = reading_to_kana("一 人[にん]")
    assert expected == "一にん"
    assert reading_to_kana(f"一<{tag}>人[にん]") == expected
    assert reading_to_kana(f"一</{tag}>人[にん]") == expected
    assert reading_to_kana(f"一<{tag.upper()}>人[にん]") == expected


# 17d: an inline tag now ends the base like a block tag does, so 一
# stays, as in 一 人[にん]. It was deleted outright before, which
# lost 一.
@pytest.mark.parametrize(
    "reading",
    [
        "一<b>人[にん]",
        "一</b>人[にん]",
        "一<i>人[にん]",
        "一<u>人[にん]",
        "一<span>人[にん]",
        '一<font color="red">人[にん]',
        '一<a href="x">人[にん]',
    ],
)
def test_inline_tag_ends_a_base(reading: str) -> None:
    assert reading_to_kana(reading) == "一にん"


# 17d: there is no list of block tags any more, so a tag with any name
# ends the base. <prex> and <brx> were deleted like inline tags before.
def test_tag_with_any_name_ends_a_base() -> None:
    assert reading_to_kana("一<prex>人[にん]") == "一にん"
    assert reading_to_kana("一<brx>人[にん]") == "一にん"


# Kana wrapped in an inline tag stays out of the next base, as it
# does in Anki's furigana filter, which stops a base at `>`.
@pytest.mark.parametrize(
    "reading",
    [
        "<b>お</b>風呂[ふろ]",
        '<span style="color:red">お</span>風呂[ふろ]',
    ],
)
def test_tagged_kana_before_a_kanji_stays(reading: str) -> None:
    assert reading_to_kana(reading) == "おふろ"


# malformed: the tag splits the base, so the bracket covers べ物
# only and 食 keeps no reading. Anki also draws the ruby over べ物
# only.
def test_tag_inside_a_base_splits_it() -> None:
    assert reading_to_kana("<b>食</b>べ物[たべもの]") == "食たべもの"


def test_tag_inside_a_bracket_is_removed() -> None:
    assert reading_to_kana("食[<b>た</b>]べる") == "たべる"


# The Anki editor stores a typed space as &nbsp; in some cases, and
# Anki's furigana filter reads it as a space, so it ends the base.
def test_nbsp_between_kana_and_a_kanji_ends_the_base() -> None:
    assert reading_to_kana("焼[や]き&nbsp;鳥[とり]") == "やきとり"


# Escaped tag text is unescaped after the tags are handled, so an
# escaped <br> stays text and is not turned into a space.
def test_escaped_block_tag_stays_text() -> None:
    assert reading_to_kana("た&lt;br&gt;べる") == "た<br>べる"


# ---------------------------------------------------------------------
# Invisible characters
# ---------------------------------------------------------------------

INVISIBLE_CHARACTERS = [
    "\u00ad",  # soft hyphen
    "\u200b",  # zero-width space
    "\u200c",  # zero-width non-joiner
    "\u200d",  # zero-width joiner
    "\u200e",  # left-to-right mark
    "\u200f",  # right-to-left mark
    "\u2060",  # word joiner
    "\ufeff",  # byte order mark
]


@pytest.mark.parametrize("invisible", INVISIBLE_CHARACTERS)
def test_invisible_character_at_the_start_is_removed(
    invisible: str,
) -> None:
    assert reading_to_kana(invisible + "食[た]べる") == "たべる"


@pytest.mark.parametrize("invisible", INVISIBLE_CHARACTERS)
def test_invisible_character_in_the_middle_is_removed(
    invisible: str,
) -> None:
    assert reading_to_kana("食[た]" + invisible + "べる") == "たべる"


@pytest.mark.parametrize("invisible", INVISIBLE_CHARACTERS)
def test_invisible_character_at_the_end_is_removed(
    invisible: str,
) -> None:
    assert reading_to_kana("食[た]べる" + invisible) == "たべる"


# The character is removed, not turned into a space, so it neither
# splits a base from its bracket nor ends a base.
@pytest.mark.parametrize("invisible", INVISIBLE_CHARACTERS)
def test_invisible_character_does_not_end_a_base(invisible: str) -> None:
    assert reading_to_kana("食" + invisible + "[た]べる") == "たべる"
    assert reading_to_kana("一" + invisible + "人[にん]") == "にん"


@pytest.mark.parametrize(
    "reading",
    [
        "食[た]&#8203;べる",  # zero-width space, decimal
        "食[た]&#x200B;べる",  # zero-width space, hexadecimal
        "食[た]&zwnj;べる",
        "食[た]&zwj;べる",
        "食[た]&#8288;べる",  # word joiner
        "&#xFEFF;食[た]べる",  # byte order mark
        "食[た]べる&shy;",  # soft hyphen
        "&shy;食[た]べる",
        "食[た]&shy;べる",
        "食[た]べる&lrm;",  # left-to-right mark
        "&lrm;食[た]べる",
        "食[た]&lrm;べる",
        "食[た]べる&rlm;",  # right-to-left mark
        "&rlm;食[た]べる",
        "食[た]&rlm;べる",
    ],
)
def test_invisible_character_from_an_entity_is_removed(reading: str) -> None:
    assert reading_to_kana(reading) == "たべる"


# ---------------------------------------------------------------------
# Punctuation next to a base (Rule B, task 17c)
# ---------------------------------------------------------------------


# Unchanged by Rule B: （ is not a space, so it joins the base of 食.
def test_full_width_brackets_around_a_reading() -> None:
    assert reading_to_kana("（食[た]べる）") == "たべる）"


# Rule B: 、 is not a space, so お、 joins the base of 風呂 and is lost.
def test_ideographic_comma_before_a_kanji() -> None:
    assert reading_to_kana("お、風呂[ふろ]") == "ふろ"


# Rule B: the base 一ヶ月 includes ヶ, so the whole word is read.
def test_small_ke_inside_a_single_bracket_word() -> None:
    assert reading_to_kana("一ヶ月[いっかげつ]") == "いっかげつ"


# Rule B: the second base, ヶ月, begins after the first `]`.
def test_small_ke_between_two_brackets() -> None:
    assert reading_to_kana("一[いっ]ヶ月[かげつ]") == "いっかげつ"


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


# Rule B: kana can be part of a base, so 振り返る is the base.
def test_bracket_right_after_kana_reads_the_whole_base() -> None:
    assert reading_to_kana("振り返る[ふりかえる]") == "ふりかえる"


# Rule B: the base 振り返 includes り, so the reading is right.
def test_bracket_over_a_base_with_kana_inside() -> None:
    assert reading_to_kana("振り返[ふりかえ]る") == "ふりかえる"


# malformed: a bracket with no base, recorded as is
def test_space_between_a_base_and_its_bracket() -> None:
    assert reading_to_kana("漢 [かん]") == "漢[かん]"


# malformed: a bracket with no base, recorded as is
def test_block_tag_between_a_base_and_its_bracket() -> None:
    assert reading_to_kana("漢<br>[かん]") == "漢[かん]"


# An empty bracket replaces its base with nothing, so 食 is lost.
def test_empty_bracket_drops_its_base() -> None:
    assert reading_to_kana("食[]べる") == "べる"


# A nested bracket ends at the first `]`, so `[x]` is kept as text.
def test_nested_bracket_ends_at_the_first_closing_bracket() -> None:
    assert reading_to_kana("食[た[x]]べる") == "た[x]べる"
