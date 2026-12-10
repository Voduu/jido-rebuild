"""Tests for is_kana_only (design doc 4.2, kana input) and is_kanji.

The kanji test decides whether an Expression needs furigana
(design doc 7).
"""

import pytest

from jido.kana import (
    contains_kanji,
    is_in_ranges,
    is_kana_character,
    is_kana_letter,
    is_kana_mark,
    is_kana_only,
    is_kanji,
)


@pytest.mark.parametrize(
    "text",
    [
        "おいしい",  # hiragana
        "ルート",  # katakana with the long vowel mark
        "ー",  # the long vowel mark alone
        "ウソ・まこと",  # katakana, middle dot and hiragana
        "ひらカタ",  # hiragana and katakana mixed
        "ぁっゃゅょ",  # small kana
        "ゔ",
        "ゝゞヽヾ",  # kana iteration marks
        "が",  # か followed by the combining voiced mark
        "ぁ",  # first character of the Hiragana block (ぁ)
        "ゟ",  # last character of the Hiragana block (ゟ)
        "ヿ",  # last character of the Katakana block (ヿ)
        "あ",  # one character
        "え〜と",  # wave dash (U+301C)
        "う～ん",  # full-width tilde (U+FF5E)
        "ウ〜ン",
        "あ〜",
        "ﾀﾋぬ",  # half-width katakana mixed with hiragana
        "ﾙｰﾄ",  # half-width katakana with the half-width ー
        "ｱ",
        "ルートﾙ",  # full-width with one half-width character
        "ｶﾞ",  # half-width カ with the half-width voiced mark
        "ﾄﾞﾗｲ･ｱｲ",  # half-width middle dot
        "ㇷ",  # small フ (Katakana Phonetic Extensions)
        "ㇷ゚",  # small フ with the combining semi-voiced mark
        "カㇰ",
        "ㇰ",  # first character of the extensions block (U+31F0)
        "ㇿ",  # last character of the extensions block (U+31FF)
        "いのなかのかわず、たいかいをしらず",  # ideographic comma
        "わたし、ていじでかえります。",  # comma and full stop
        "オビ＝ワン・ケノービ",  # full-width equals sign
        "ミッキー゠マウス",  # katakana double hyphen
        "ゃ",  # one small kana is a letter
    ],
)
def test_kana_text_is_kana_only(text: str) -> None:
    assert is_kana_only(text) is True


@pytest.mark.parametrize(
    "text",
    [
        "",  # empty
        "登る",  # kanji and kana
        "上",  # one kanji
        "々",  # the kanji iteration mark
        "ひと々",
        "ご来光",  # kana prefix and kanji
        "うそを付く",
        "a",  # Latin letter
        "ruuto",
        "ａ",  # full-width Latin letter
        "1",  # digit
        "１",  # full-width digit
        "あ い",  # space between kana
        " あい",  # leading space
        "あい ",  # trailing space
        " ",
        "あ　い",  # ideographic space
        "〜",  # a mark alone
        "ルート!",
        "あい\n",  # newline
        "぀",  # just below the Hiragana block (unassigned)
        "㄀",  # just above the Katakana block (Bopomofo)
        "㇯",  # just below the extensions block (U+31EF, CJK stroke)
        "㈀",  # just above the extensions block (U+3200)
    ],
)
def test_other_text_is_not_kana_only(text: str) -> None:
    assert is_kana_only(text) is False


@pytest.mark.parametrize(
    ("character", "expected"),
    [
        ("あ", True),
        ("ア", True),
        ("ー", True),
        ("・", True),
        ("漢", False),
        ("ｱ", True),  # half-width katakana
        ("ㇷ", True),  # Katakana Phonetic Extensions
        ("〜", True),  # a mark allowed in kana text
        ("゠", True),
        ("、", True),
        ("\u3099", True),  # combining voiced mark
        ("々", False),
        ("〆", False),
        ("〇", False),
        (" ", False),
        ("~", False),  # ASCII tilde
        ("=", False),  # ASCII equals sign
        ("a", False),
    ],
)
def test_is_kana_character(character: str, expected: bool) -> None:
    assert is_kana_character(character) is expected


@pytest.mark.parametrize(
    "text",
    [
        "・",  # the middle dot alone
        "・・",
        "゠",  # the katakana double hyphen alone
        "\u3099",  # a lone combining voiced mark
        "\u309a",  # a lone combining semi-voiced mark
        "゛",  # spacing voiced mark
        "゜",
        "ﾞ",  # half-width voiced mark
        "ﾟ",
        "･",  # half-width middle dot
        "〜",  # wave dash
        "～",  # full-width tilde
        "、",
        "。",
        "＝",
        "〜・、。",  # several marks, no letter
    ],
)
def test_marks_alone_are_not_kana_only(text: str) -> None:
    assert is_kana_only(text) is False


@pytest.mark.parametrize(
    "text",
    [
        "田ぼ",
        "え〜と字",  # kanji after allowed marks
        "〜的",  # a mark and a kanji
        "ｱ漢",  # half-width katakana and a kanji
        "ㇷ漢",
        "々〜",
        "一ヶ月",  # ヶ is a letter, 一 and 月 are kanji
        "〆切",
        "〇",
    ],
)
def test_text_with_kanji_is_not_kana_only(text: str) -> None:
    assert is_kana_only(text) is False


@pytest.mark.parametrize(
    ("character", "expected"),
    [
        ("あ", True),
        ("ゖ", True),  # last hiragana letter (U+3096)
        ("ゝ", True),  # iteration marks stand for a sound
        ("ヾ", True),
        ("ゟ", True),  # digraph
        ("ヿ", True),
        ("ァ", True),  # first katakana letter (U+30A1)
        ("ヺ", True),  # last katakana letter before ・ (U+30FA)
        ("ー", True),
        ("ｰ", True),  # half-width long vowel mark
        ("ｦ", True),  # first half-width letter (U+FF66)
        ("ﾝ", True),  # last half-width letter (U+FF9D)
        ("ㇰ", True),
        ("ㇿ", True),
        ("・", False),
        ("゠", False),
        ("\u3099", False),
        ("\u309a", False),
        ("゛", False),
        ("゜", False),
        ("ﾞ", False),
        ("ﾟ", False),
        ("･", False),
        ("〜", False),
        ("～", False),
        ("、", False),
        ("。", False),
        ("＝", False),
        ("漢", False),
        ("a", False),
    ],
)
def test_is_kana_letter(character: str, expected: bool) -> None:
    assert is_kana_letter(character) is expected


@pytest.mark.parametrize(
    ("character", "expected"),
    [
        ("・", True),
        ("゠", True),
        ("\u3099", True),
        ("\u309a", True),
        ("゛", True),
        ("゜", True),
        ("ﾞ", True),
        ("ﾟ", True),
        ("･", True),
        ("〜", True),
        ("～", True),
        ("、", True),
        ("。", True),
        ("＝", True),
        ("あ", False),  # letters are not marks
        ("ー", False),
        ("ｱ", False),
        ("〃", False),  # ditto mark (U+3003), next to 。
        ("〛", False),  # just below the wave dash (U+301B)
        ("〝", False),  # just above the wave dash (U+301D)
        ("~", False),
        ("=", False),
        ("-", False),
        ("漢", False),
    ],
)
def test_is_kana_mark(character: str, expected: bool) -> None:
    assert is_kana_mark(character) is expected


# The character checks accept exactly one character. Before this
# rule, a longer string was compared in dictionary order, so
# "ぁ" <= "あa" <= "ゖ" made is_kana_letter("あa") True. Each list
# holds the empty string, two valid characters, one valid and one
# invalid character in both orders, and a longer string. The valid
# pairs are chosen to sort inside a range, so they would have
# passed the old range check.


@pytest.mark.parametrize(
    "text",
    [
        "",
        "ああ",  # two letters
        "あa",  # letter, then Latin letter
        "aあ",  # Latin letter, then letter
        "あいうえお",
        "が",  # か with a combining voiced mark (two characters)
        "ｱｱ",  # two half-width letters
    ],
)
def test_is_kana_letter_rejects_not_one_character(text: str) -> None:
    assert is_kana_letter(text) is False


@pytest.mark.parametrize(
    "text",
    [
        "",
        "、、",  # two marks, sorts between 、 and 。
        "、a",  # mark, then Latin letter
        "a、",  # Latin letter, then mark
        "、。、。",
        "゙゙",  # two combining voiced marks
    ],
)
def test_is_kana_mark_rejects_not_one_character(text: str) -> None:
    assert is_kana_mark(text) is False


@pytest.mark.parametrize(
    "text",
    [
        "",
        "ああ",  # two letters
        "、、",  # two marks
        "あ、",  # a letter and a mark
        "あa",  # letter, then Latin letter
        "aあ",  # Latin letter, then letter
        "あ、い。",
        "が",  # か with a combining voiced mark
    ],
)
def test_is_kana_character_rejects_not_one_character(text: str) -> None:
    assert is_kana_character(text) is False


LATIN_LOWERCASE_RANGES = (("a", "z"),)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("a", True),  # one character in the range still passes
        ("m", True),
        ("z", True),
        ("A", False),
        ("", False),
        ("ab", False),  # two characters in the range
        ("a1", False),  # one in the range, one outside
        ("1a", False),
        ("abc", False),
        ("ź", False),  # z with a combining accent
    ],
)
def test_is_in_ranges_accepts_only_one_character(
    text: str, expected: bool
) -> None:
    assert is_in_ranges(text, LATIN_LOWERCASE_RANGES) is expected


@pytest.mark.parametrize(
    "text",
    ["ああ", "ルート", "が", "、あ", "ｶﾞ"],
)
def test_is_kana_only_still_reads_strings(text: str) -> None:
    # is_kana_only checks one character at a time, so the new rule
    # does not change its result for kana strings.
    assert is_kana_only(text) is True


# ---------------------------------------------------------------------
# Kanji (design doc 7)
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "character",
    [
        "漢",
        "\u3005",  # 々, the iteration mark
        "\u3006",  # 〆, the closing mark
        "\u3007",  # 〇, the ideographic zero
        "\u3400",  # first of Extension A
        "\u4dbf",  # last of Extension A
        "\u4e00",  # 一, first of the unified ideographs
        "\u9fff",  # last of the unified ideographs
        "\uf900",  # first of the compatibility ideographs
        "\ufaff",  # last of the compatibility ideographs
        "\U00020000",  # first of Extension B
        "\U00020b9f",  # 𠮟, a common Extension B kanji
        "\U0002fa1f",  # last of the compatibility supplement
        "\U00030000",  # first of Extension G
        "\U000323af",  # last of Extension H
    ],
)
def test_is_kanji_true(character: str) -> None:
    assert is_kanji(character) is True


@pytest.mark.parametrize(
    "character",
    [
        "\u3003",  # 〃, the ditto mark, stays out
        "\u3004",  # 〄, just below the kanji marks
        "\u3008",  # 〈, just above the kanji marks
        "\u33ff",  # just below Extension A
        "\u4dc0",  # hexagram symbol, between Extension A and 一
        "\ua000",  # Yi syllable, just above the unified ideographs
        "\uf8ff",  # private use, just below the compatibility block
        "\ufb00",  # ligature ff, just above it
        "\U0001ffff",  # just below plane 2
        "\U0002fa20",  # just above the compatibility supplement
        "\U000323b0",  # just above Extension H
        "あ",
        "ア",
        "ー",
        "\u30f6",  # the small katakana ke of 一ヶ月 is not a kanji
        "ｶ",
        "A",
        "Ａ",
        "1",
        "・",
        "〜",
        " ",
    ],
)
def test_is_kanji_false(character: str) -> None:
    assert is_kanji(character) is False


@pytest.mark.parametrize("text", ["", "漢字", "々々", "漢あ", "あ漢"])
def test_is_kanji_rejects_not_one_character(text: str) -> None:
    assert is_kanji(text) is False


@pytest.mark.parametrize(
    "text",
    ["食べる", "漢字", "々", "〆切", "〇", "Tシャツ姿", "一ヶ月", "お風呂"],
)
def test_contains_kanji_true(text: str) -> None:
    assert contains_kanji(text) is True


@pytest.mark.parametrize(
    "text",
    ["", "ルート", "おいしい", "ツアー", "Tシャツ", "〃", "ヶ", "〜・ー"],
)
def test_contains_kanji_false(text: str) -> None:
    assert contains_kanji(text) is False
