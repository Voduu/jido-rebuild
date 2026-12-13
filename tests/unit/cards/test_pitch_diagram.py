"""Tests for jido.cards.pitch_diagram: morae, Pitch Type and SVG.

The expected SVG strings below were written by the reference's
fetch_pitch_accent (jido/pitch.py at commit 65acd37) for the same
reading and downstep, so these tests pin the new diagram to the old
one, character for character.
"""

import re

import pytest

from jido.cards.pitch_diagram import (
    ATAMADAKA,
    HEIBAN,
    NAKADAKA,
    ODAKA,
    pitch_svg,
    pitch_type,
    split_morae,
)

# Written by the reference for ごみばこ with downstep 0.
HEIBAN_GOMIBAKO_SVG = (
    '<svg class="pitch" width="172px" height="75px" '
    'viewBox="0 0 172 75">'
    '<text x="5" y="67.5" '
    'style="font-size:20px;font-family:sans-serif;fill:#000;">ご</text>'
    '<text x="40" y="67.5" '
    'style="font-size:20px;font-family:sans-serif;fill:#000;">み</text>'
    '<text x="75" y="67.5" '
    'style="font-size:20px;font-family:sans-serif;fill:#000;">ば</text>'
    '<text x="110" y="67.5" '
    'style="font-size:20px;font-family:sans-serif;fill:#000;">こ</text>'
    '<path d="m 16,30 35,-25" '
    'style="fill:none;stroke:#000;stroke-width:1.5;"></path>'
    '<path d="m 51,5 35,0" '
    'style="fill:none;stroke:#000;stroke-width:1.5;"></path>'
    '<path d="m 86,5 35,0" '
    'style="fill:none;stroke:#000;stroke-width:1.5;"></path>'
    '<path d="m 121,5 35,0" '
    'style="fill:none;stroke:#000;stroke-width:1.5;"></path>'
    '<circle r="5" cx="16" cy="30" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="51" cy="5" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="86" cy="5" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="121" cy="5" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="156" cy="5" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="3.25" cx="156" cy="5" '
    'style="opacity:1;fill:#fff;"></circle>'
    "</svg>"
)

# Written by the reference for はし with downstep 1.
ATAMADAKA_HASHI_SVG = (
    '<svg class="pitch" width="102px" height="75px" '
    'viewBox="0 0 102 75">'
    '<text x="5" y="67.5" '
    'style="font-size:20px;font-family:sans-serif;fill:#000;">は</text>'
    '<text x="40" y="67.5" '
    'style="font-size:20px;font-family:sans-serif;fill:#000;">し</text>'
    '<path d="m 16,5 35,25" '
    'style="fill:none;stroke:#000;stroke-width:1.5;"></path>'
    '<path d="m 51,30 35,0" '
    'style="fill:none;stroke:#000;stroke-width:1.5;"></path>'
    '<circle r="5" cx="16" cy="5" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="51" cy="30" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="86" cy="30" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="3.25" cx="86" cy="30" '
    'style="opacity:1;fill:#fff;"></circle>'
    "</svg>"
)

# Written by the reference for あなた with downstep 2.
NAKADAKA_ANATA_SVG = (
    '<svg class="pitch" width="137px" height="75px" '
    'viewBox="0 0 137 75">'
    '<text x="5" y="67.5" '
    'style="font-size:20px;font-family:sans-serif;fill:#000;">あ</text>'
    '<text x="40" y="67.5" '
    'style="font-size:20px;font-family:sans-serif;fill:#000;">な</text>'
    '<text x="75" y="67.5" '
    'style="font-size:20px;font-family:sans-serif;fill:#000;">た</text>'
    '<path d="m 16,30 35,-25" '
    'style="fill:none;stroke:#000;stroke-width:1.5;"></path>'
    '<path d="m 51,5 35,25" '
    'style="fill:none;stroke:#000;stroke-width:1.5;"></path>'
    '<path d="m 86,30 35,0" '
    'style="fill:none;stroke:#000;stroke-width:1.5;"></path>'
    '<circle r="5" cx="16" cy="30" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="51" cy="5" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="86" cy="30" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="121" cy="30" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="3.25" cx="121" cy="30" '
    'style="opacity:1;fill:#fff;"></circle>'
    "</svg>"
)

# Written by the reference for おとうと with downstep 4.
ODAKA_OTOUTO_SVG = (
    '<svg class="pitch" width="172px" height="75px" '
    'viewBox="0 0 172 75">'
    '<text x="5" y="67.5" '
    'style="font-size:20px;font-family:sans-serif;fill:#000;">お</text>'
    '<text x="40" y="67.5" '
    'style="font-size:20px;font-family:sans-serif;fill:#000;">と</text>'
    '<text x="75" y="67.5" '
    'style="font-size:20px;font-family:sans-serif;fill:#000;">う</text>'
    '<text x="110" y="67.5" '
    'style="font-size:20px;font-family:sans-serif;fill:#000;">と</text>'
    '<path d="m 16,30 35,-25" '
    'style="fill:none;stroke:#000;stroke-width:1.5;"></path>'
    '<path d="m 51,5 35,0" '
    'style="fill:none;stroke:#000;stroke-width:1.5;"></path>'
    '<path d="m 86,5 35,0" '
    'style="fill:none;stroke:#000;stroke-width:1.5;"></path>'
    '<path d="m 121,5 35,25" '
    'style="fill:none;stroke:#000;stroke-width:1.5;"></path>'
    '<circle r="5" cx="16" cy="30" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="51" cy="5" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="86" cy="5" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="121" cy="5" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="156" cy="30" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="3.25" cx="156" cy="30" '
    'style="opacity:1;fill:#fff;"></circle>'
    "</svg>"
)

# Written by the reference for がっこう with downstep 0.
SOKUON_GAKKOU_SVG = (
    '<svg class="pitch" width="172px" height="75px" '
    'viewBox="0 0 172 75">'
    '<text x="5" y="67.5" '
    'style="font-size:20px;font-family:sans-serif;fill:#000;">が</text>'
    '<text x="40" y="67.5" '
    'style="font-size:20px;font-family:sans-serif;fill:#000;">っ</text>'
    '<text x="75" y="67.5" '
    'style="font-size:20px;font-family:sans-serif;fill:#000;">こ</text>'
    '<text x="110" y="67.5" '
    'style="font-size:20px;font-family:sans-serif;fill:#000;">う</text>'
    '<path d="m 16,30 35,-25" '
    'style="fill:none;stroke:#000;stroke-width:1.5;"></path>'
    '<path d="m 51,5 35,0" '
    'style="fill:none;stroke:#000;stroke-width:1.5;"></path>'
    '<path d="m 86,5 35,0" '
    'style="fill:none;stroke:#000;stroke-width:1.5;"></path>'
    '<path d="m 121,5 35,0" '
    'style="fill:none;stroke:#000;stroke-width:1.5;"></path>'
    '<circle r="5" cx="16" cy="30" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="51" cy="5" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="86" cy="5" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="121" cy="5" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="156" cy="5" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="3.25" cx="156" cy="5" '
    'style="opacity:1;fill:#fff;"></circle>'
    "</svg>"
)

# Written by the reference for べんきょう with downstep 0.
YOUON_BENKYOU_SVG = (
    '<svg class="pitch" width="172px" height="75px" '
    'viewBox="0 0 172 75">'
    '<text x="5" y="67.5" '
    'style="font-size:20px;font-family:sans-serif;fill:#000;">べ</text>'
    '<text x="40" y="67.5" '
    'style="font-size:20px;font-family:sans-serif;fill:#000;">ん</text>'
    '<text x="70" y="67.5" '
    'style="font-size:20px;font-family:sans-serif;fill:#000;">き</text>'
    '<text x="87" y="67.5" '
    'style="font-size:14px;font-family:sans-serif;fill:#000;">ょ</text>'
    '<text x="110" y="67.5" '
    'style="font-size:20px;font-family:sans-serif;fill:#000;">う</text>'
    '<path d="m 16,30 35,-25" '
    'style="fill:none;stroke:#000;stroke-width:1.5;"></path>'
    '<path d="m 51,5 35,0" '
    'style="fill:none;stroke:#000;stroke-width:1.5;"></path>'
    '<path d="m 86,5 35,0" '
    'style="fill:none;stroke:#000;stroke-width:1.5;"></path>'
    '<path d="m 121,5 35,0" '
    'style="fill:none;stroke:#000;stroke-width:1.5;"></path>'
    '<circle r="5" cx="16" cy="30" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="51" cy="5" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="86" cy="5" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="121" cy="5" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="156" cy="5" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="3.25" cx="156" cy="5" '
    'style="opacity:1;fill:#fff;"></circle>'
    "</svg>"
)

# Written by the reference for きょう with downstep 1.
YOUON_KYOU_SVG = (
    '<svg class="pitch" width="102px" height="75px" '
    'viewBox="0 0 102 75">'
    '<text x="0" y="67.5" '
    'style="font-size:20px;font-family:sans-serif;fill:#000;">き</text>'
    '<text x="17" y="67.5" '
    'style="font-size:14px;font-family:sans-serif;fill:#000;">ょ</text>'
    '<text x="40" y="67.5" '
    'style="font-size:20px;font-family:sans-serif;fill:#000;">う</text>'
    '<path d="m 16,5 35,25" '
    'style="fill:none;stroke:#000;stroke-width:1.5;"></path>'
    '<path d="m 51,30 35,0" '
    'style="fill:none;stroke:#000;stroke-width:1.5;"></path>'
    '<circle r="5" cx="16" cy="5" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="51" cy="30" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="86" cy="30" '
    'style="opacity:1;fill:#000;"></circle>'
    '<circle r="3.25" cx="86" cy="30" '
    'style="opacity:1;fill:#fff;"></circle>'
    "</svg>"
)

# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------

DOT = re.compile(r'<circle r="5" cx="(\d+)" cy="(\d+)"')
HOLLOW = re.compile(r'<circle r="3\.25" cx="(\d+)" cy="(\d+)"')
TEXT = re.compile(r'<text x="(\d+)" y="67\.5" style="font-size:(\d+)px;')
HIGH_Y = "5"


def dot_heights(svg: str) -> str:
    # The filled dots as H and L, the particle's dot included.
    return "".join("H" if y == HIGH_Y else "L" for _, y in DOT.findall(svg))


def kana_texts(svg: str) -> list[tuple[str, str]]:
    # Each kana text element as (x, font size).
    return TEXT.findall(svg)


# ---------------------------------------------------------------------
# split_morae
# ---------------------------------------------------------------------


def test_plain_kana_are_one_mora_each() -> None:
    assert split_morae("ひらく") == ("ひ", "ら", "く")


@pytest.mark.parametrize(
    ("reading", "morae"),
    [
        ("きゃく", ("きゃ", "く")),
        ("しゅくだい", ("しゅ", "く", "だ", "い")),
        ("きょう", ("きょ", "う")),
        ("キャンプ", ("キャ", "ン", "プ")),
        ("ジュース", ("ジュ", "ー", "ス")),
        ("ショック", ("ショ", "ッ", "ク")),
    ],
)
def test_small_ya_yu_yo_join_the_kana_before(
    reading: str, morae: tuple[str, ...]
) -> None:
    assert split_morae(reading) == morae


def test_small_tsu_is_a_mora() -> None:
    assert split_morae("がっこう") == ("が", "っ", "こ", "う")
    assert split_morae("ベッド") == ("ベ", "ッ", "ド")


def test_long_vowel_mark_is_a_mora() -> None:
    assert split_morae("ルート") == ("ル", "ー", "ト")


def test_n_is_a_mora() -> None:
    assert split_morae("ほん") == ("ほ", "ん")
    assert split_morae("パン") == ("パ", "ン")
    assert split_morae("ん") == ("ん",)


@pytest.mark.parametrize(
    ("reading", "morae"),
    [
        ("ファン", ("ファ", "ン")),
        ("ティーシャツ", ("ティ", "ー", "シャ", "ツ")),
        ("ウィーク", ("ウィ", "ー", "ク")),
        ("チェック", ("チェ", "ッ", "ク")),
        ("フォーク", ("フォ", "ー", "ク")),
        ("ヴォーカル", ("ヴォ", "ー", "カ", "ル")),
        ("ドゥ", ("ドゥ",)),
    ],
)
def test_small_vowels_join_the_kana_before(
    reading: str, morae: tuple[str, ...]
) -> None:
    # As in the reference, which left them out of the mora count.
    assert split_morae(reading) == morae


def test_small_vowels_join_in_hiragana_too() -> None:
    assert split_morae("ふぁん") == ("ふぁ", "ん")


def test_small_wa_and_katakana_ka_ke_join_as_in_the_reference() -> None:
    # The reference's small-kana list includes ゎ ヮ ヵ ヶ.
    assert split_morae("くゎ") == ("くゎ",)
    assert split_morae("クヮ") == ("クヮ",)
    assert split_morae("いヵ") == ("いヵ",)
    assert split_morae("いヶ") == ("いヶ",)


def test_full_size_ya_yu_yo_are_morae() -> None:
    assert split_morae("やゆよ") == ("や", "ゆ", "よ")


def test_hiragana_and_katakana_split_alike() -> None:
    assert len(split_morae("しゃっきん")) == len(split_morae("シャッキン"))
    assert split_morae("シャッキン") == ("シャ", "ッ", "キ", "ン")


def test_mixed_script_reading() -> None:
    assert split_morae("ごみバコ") == ("ご", "み", "バ", "コ")


def test_small_kana_at_the_start_is_its_own_mora() -> None:
    # No reading starts this way; the reference would not count it.
    assert split_morae("ゃあ") == ("ゃ", "あ")


def test_two_small_kana_join_the_same_mora() -> None:
    assert split_morae("いぇぃ") == ("いぇぃ",)


def test_empty_reading_has_no_morae() -> None:
    assert split_morae("") == ()


@pytest.mark.parametrize(
    ("reading", "count"),
    [
        ("ごみばこ", 4),
        ("おいしい", 4),
        ("ルート", 3),
        ("ツアー", 3),
        ("ダウンジャケット", 7),
        ("にごす", 3),
        ("うそをつく", 5),
        ("どうし", 3),
        ("のぼる", 3),
        ("ごらいこう", 5),
        ("ひらく", 3),
        ("きょう", 2),
        ("こんにち", 4),
        ("あした", 3),
        ("べんきょう", 4),
        ("せかいぶんかいさん", 9),
    ],
)
def test_golden_example_mora_counts(reading: str, count: int) -> None:
    assert len(split_morae(reading)) == count


def test_golden_example_morae() -> None:
    assert split_morae("ダウンジャケット") == (
        "ダ",
        "ウ",
        "ン",
        "ジャ",
        "ケ",
        "ッ",
        "ト",
    )


# ---------------------------------------------------------------------
# pitch_type
# ---------------------------------------------------------------------


def test_downstep_zero_is_heiban() -> None:
    assert pitch_type(0, 4) == HEIBAN == 1


def test_downstep_one_is_atamadaka() -> None:
    assert pitch_type(1, 2) == ATAMADAKA == 2


def test_downstep_between_is_nakadaka() -> None:
    assert pitch_type(2, 3) == NAKADAKA == 3
    assert pitch_type(2, 4) == NAKADAKA
    assert pitch_type(3, 4) == NAKADAKA


def test_downstep_on_the_last_mora_is_odaka() -> None:
    assert pitch_type(4, 4) == ODAKA == 4
    assert pitch_type(2, 2) == ODAKA


def test_one_mora_word_with_downstep_zero_is_heiban() -> None:
    assert pitch_type(0, 1) == HEIBAN


def test_one_mora_word_with_downstep_one_is_atamadaka() -> None:
    # The last mora is also the first; atamadaka wins, as in the
    # reference, whose atamadaka branch came before the odaka one.
    assert pitch_type(1, 1) == ATAMADAKA


def test_long_word_types() -> None:
    types = [pitch_type(downstep, 9) for downstep in range(10)]
    assert types == [1, 2, 3, 3, 3, 3, 3, 3, 3, 4]


def test_downstep_larger_than_the_mora_count_raises() -> None:
    with pytest.raises(ValueError, match="found 5"):
        pitch_type(5, 4)


def test_downstep_one_above_a_one_mora_word_raises() -> None:
    with pytest.raises(ValueError):
        pitch_type(2, 1)


def test_negative_downstep_raises() -> None:
    with pytest.raises(ValueError):
        pitch_type(-1, 4)


def test_zero_mora_count_raises() -> None:
    with pytest.raises(ValueError, match="at least one mora"):
        pitch_type(0, 0)


# ---------------------------------------------------------------------
# pitch_svg: saved output of the reference
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("reading", "downstep", "expected"),
    [
        pytest.param("ごみばこ", 0, HEIBAN_GOMIBAKO_SVG, id="heiban"),
        pytest.param("はし", 1, ATAMADAKA_HASHI_SVG, id="atamadaka"),
        pytest.param("あなた", 2, NAKADAKA_ANATA_SVG, id="nakadaka"),
        pytest.param("おとうと", 4, ODAKA_OTOUTO_SVG, id="odaka"),
        pytest.param("がっこう", 0, SOKUON_GAKKOU_SVG, id="small-tsu"),
        pytest.param("べんきょう", 0, YOUON_BENKYOU_SVG, id="small-yo"),
        pytest.param("きょう", 1, YOUON_KYOU_SVG, id="small-yo-first"),
    ],
)
def test_svg_matches_the_reference(
    reading: str, downstep: int, expected: str
) -> None:
    assert pitch_svg(reading, downstep) == expected


# ---------------------------------------------------------------------
# pitch_svg: the parts of the diagram
# ---------------------------------------------------------------------


def test_heiban_rises_and_stays_high_through_the_particle() -> None:
    assert dot_heights(pitch_svg("ごみばこ", 0)) == "LHHHH"


def test_atamadaka_starts_high_and_falls() -> None:
    assert dot_heights(pitch_svg("いのち", 1)) == "HLLL"


def test_nakadaka_falls_after_the_downstep_mora() -> None:
    assert dot_heights(pitch_svg("おかあさん", 2)) == "LHLLLL"
    assert dot_heights(pitch_svg("おかあさん", 4)) == "LHHHLL"


def test_odaka_falls_on_the_particle() -> None:
    assert dot_heights(pitch_svg("おとうと", 4)) == "LHHHL"


def test_one_mora_words() -> None:
    assert dot_heights(pitch_svg("き", 0)) == "LH"
    assert dot_heights(pitch_svg("き", 1)) == "HL"


def test_one_dot_per_mora_plus_the_particle() -> None:
    svg = pitch_svg("しゅっちょう", 0)
    assert len(split_morae("しゅっちょう")) == 4
    assert len(DOT.findall(svg)) == 5


def test_hollow_dot_sits_on_the_last_dot() -> None:
    svg = pitch_svg("おとうと", 4)
    assert HOLLOW.findall(svg) == [DOT.findall(svg)[-1]]


def test_hollow_dot_is_the_last_element() -> None:
    svg = pitch_svg("はし", 2)
    assert svg.endswith(
        '<circle r="3.25" cx="86" cy="30" '
        'style="opacity:1;fill:#fff;"></circle></svg>'
    )


def test_one_line_between_each_pair_of_dots() -> None:
    svg = pitch_svg("ごみばこ", 0)
    assert svg.count("<path ") == 4


def test_lines_follow_the_dots() -> None:
    svg = pitch_svg("あなた", 2)
    assert 'd="m 16,30 35,-25"' in svg
    assert 'd="m 51,5 35,25"' in svg
    assert 'd="m 86,30 35,0"' in svg


def test_width_grows_by_one_step_per_mora() -> None:
    assert 'width="67px"' in pitch_svg("き", 0)
    assert 'width="102px"' in pitch_svg("はし", 0)
    assert 'viewBox="0 0 102 75"' in pitch_svg("はし", 0)
    assert 'width="172px"' in pitch_svg("ごみばこ", 0)


def test_small_kana_is_drawn_smaller_beside_its_kana() -> None:
    svg = pitch_svg("きょう", 1)
    assert kana_texts(svg) == [("0", "20"), ("17", "14"), ("40", "20")]


def test_small_tsu_is_drawn_at_full_size_on_its_own_step() -> None:
    svg = pitch_svg("がっこう", 0)
    assert kana_texts(svg) == [
        ("5", "20"),
        ("40", "20"),
        ("75", "20"),
        ("110", "20"),
    ]


def test_small_vowel_is_drawn_like_small_ya_yu_yo() -> None:
    svg = pitch_svg("ファン", 1)
    assert kana_texts(svg) == [("0", "20"), ("17", "14"), ("40", "20")]
    assert ">ァ</text>" in svg


def test_katakana_reading_keeps_its_script() -> None:
    svg = pitch_svg("ルート", 1)
    assert ">ル</text>" in svg
    assert ">ー</text>" in svg


def test_second_small_kana_in_a_mora_is_placed_after_the_first() -> None:
    # The reference never drew this; the new code keeps the next
    # mora on its own step.
    svg = pitch_svg("いぇぃあ", 0)
    assert kana_texts(svg) == [
        ("0", "20"),
        ("17", "14"),
        ("31", "14"),
        ("40", "20"),
    ]


def test_special_html_characters_are_escaped() -> None:
    svg = pitch_svg("a&b", 0)
    assert ">&amp;</text>" in svg


def test_empty_reading_raises() -> None:
    with pytest.raises(ValueError):
        pitch_svg("", 0)


def test_downstep_beyond_the_reading_raises() -> None:
    with pytest.raises(ValueError):
        pitch_svg("はし", 3)


def test_negative_downstep_in_svg_raises() -> None:
    with pytest.raises(ValueError):
        pitch_svg("はし", -1)
