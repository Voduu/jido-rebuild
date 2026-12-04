"""Character checks for Japanese kana."""

# The Unicode Hiragana block. It includes the small kana, ゔ, the
# combining voiced marks (U+3099, U+309A) and ゝ ゞ ゟ.
HIRAGANA_FIRST = "ぁ"
HIRAGANA_LAST = "ゟ"

# The Unicode Katakana block. It includes ゠, the long vowel mark ー
# (U+30FC) and the middle dot ・ (U+30FB). Half-width katakana
# (U+FF66 to U+FF9D) lie outside it.
KATAKANA_FIRST = "゠"
KATAKANA_LAST = "ヿ"


def is_kana_character(character: str) -> bool:
    """Return True when one character is hiragana or katakana."""
    is_hiragana = HIRAGANA_FIRST <= character <= HIRAGANA_LAST
    is_katakana = KATAKANA_FIRST <= character <= KATAKANA_LAST
    return is_hiragana or is_katakana


def is_kana_only(text: str) -> bool:
    """Return True when the text is not empty and is all kana.

    Every character must be in the Hiragana or Katakana block. A
    kanji (including 々), a Latin letter, a digit, a space or a
    half-width katakana makes the result False. The empty string is
    not kana.
    """
    if not text:
        return False
    return all(is_kana_character(character) for character in text)
