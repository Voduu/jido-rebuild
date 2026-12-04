"""Tests for is_kana_only (design doc 4.2, kana input)."""

import pytest

from jido.kana import (
    is_kana_character,
    is_kana_letter,
    is_kana_mark,
    is_kana_only,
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
