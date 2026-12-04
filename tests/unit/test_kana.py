"""Tests for is_kana_only (design doc 4.2, kana input)."""

import pytest

from jido.kana import is_kana_character, is_kana_only


@pytest.mark.parametrize(
    "text",
    [
        "おいしい",  # hiragana
        "ルート",  # katakana with the long vowel mark
        "ー",  # the long vowel mark alone
        "・",  # the middle dot alone
        "ウソ・まこと",  # katakana, middle dot and hiragana
        "ひらカタ",  # hiragana and katakana mixed
        "ぁっゃゅょ",  # small kana
        "ゔ",
        "ゝゞヽヾ",  # kana iteration marks
        "が",  # か followed by the combining voiced mark
        "ぁ",  # first character of the Hiragana block (ぁ)
        "ゟ",  # last character of the Hiragana block (ゟ)
        "゠",  # first character of the Katakana block (゠)
        "ヿ",  # last character of the Katakana block (ヿ)
        "あ",  # one character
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
        "ﾙｰﾄ",  # half-width katakana
        "ｱ",
        "ルートﾙ",  # full-width with one half-width character
        "〜",  # wave dash (U+301C), not in the kana blocks
        "あ〜",
        "ルート!",
        "あい\n",  # newline
        "぀",  # just below the Hiragana block (unassigned)
        "㄀",  # just above the Katakana block (Bopomofo)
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
        ("ｱ", False),
        ("a", False),
    ],
)
def test_is_kana_character(character: str, expected: bool) -> None:
    assert is_kana_character(character) is expected
