"""Tests for katakana_to_hiragana and contains_katakana (kana.py)."""

import pytest

from jido.kana import contains_katakana, hiragana_twin, katakana_to_hiragana


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("アガる", "あがる"),  # katakana and hiragana mixed
        ("オイシイ", "おいしい"),
        ("ヒラく", "ひらく"),
        ("ルート", "るーと"),  # ー stays
        ("ァィゥェォッャュョヮヵヶ", "ぁぃぅぇぉっゃゅょゎゕゖ"),  # small
        ("ア", "あ"),
        ("ヴ", "ゔ"),  # the last pair with a twin is ヶ / ゖ
        ("ヽヾ", "ゝゞ"),  # iteration marks
        ("ガギグゲゴパピプペポ", "がぎぐげごぱぴぷぺぽ"),
        ("あいう", "あいう"),  # hiragana unchanged
        ("漢字", "漢字"),  # kanji unchanged
        ("ウソを付く", "うそを付く"),
        ("", ""),
        ("abc", "abc"),
        ("ー", "ー"),
        ("・", "・"),
    ],
)
def test_katakana_to_hiragana(text: str, expected: str) -> None:
    assert katakana_to_hiragana(text) == expected


@pytest.mark.parametrize(
    "character",
    [
        "ヷ",  # U+30F7, no hiragana twin
        "ヸ",
        "ヹ",
        "ヺ",
        "ヿ",  # the katakana digraph koto
        "ㇰ",  # Katakana Phonetic Extensions
        "ｱ",  # half-width
        "ｰ",
        "゠",
        "・",
        "ー",
    ],
)
def test_katakana_without_twin_is_unchanged(character: str) -> None:
    assert katakana_to_hiragana(character) == character
    assert hiragana_twin(character) == character


def test_hiragana_twin_of_one_character() -> None:
    assert hiragana_twin("カ") == "か"
    assert hiragana_twin("か") == "か"


@pytest.mark.parametrize(
    "text",
    [
        "アガる",
        "ルート",
        "ア",
        "ァ",  # first katakana letter
        "ヺ",  # last katakana letter
        "ヽ",
        "ヾ",
        "ヿ",
        "ㇰ",
        "ㇿ",
        "ｦ",  # first half-width letter
        "ｯ",
        "ｱ",
        "ﾝ",  # last half-width letter
        "あア",
        "漢カ",
    ],
)
def test_contains_katakana(text: str) -> None:
    assert contains_katakana(text) is True


@pytest.mark.parametrize(
    "text",
    [
        "",
        "あがる",
        "すげー",  # ー is shared with hiragana
        "ー",
        "・",
        "ｰ",  # half-width long vowel mark
        "゠",
        "ゝゞ",  # hiragana iteration marks
        "漢字",
        "abc",
        "〜",
    ],
)
def test_text_without_katakana(text: str) -> None:
    assert contains_katakana(text) is False
