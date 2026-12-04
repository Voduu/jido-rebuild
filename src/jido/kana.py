"""Character checks for Japanese kana.

A kana text is made of kana letters and the marks that appear in
kana texts. A kana letter stands for a sound: the hiragana and
katakana letters, the iteration marks (ゝ ゞ ヽ ヾ), the long vowel
mark ー, the digraphs ゟ and ヿ, the small katakana of the Katakana
Phonetic Extensions block and the half-width katakana. The marks
are punctuation and sound marks that never stand alone: ・, ゠,
the voiced sound marks, and the wave dash, tilde, comma, full stop
and equals sign found in dictionary readings.
"""

# Each range is inclusive, (first, last).
CharacterRange = tuple[str, str]

# The character checks accept exactly one character. A longer
# string would be compared in dictionary order and could fall
# inside a range ("ぁ" <= "あa" <= "ゖ").
SINGLE_CHARACTER_LENGTH = 1

KANA_LETTER_RANGES: tuple[CharacterRange, ...] = (
    # Hiragana letters, from small ぁ to small ゖ.
    ("ぁ", "ゖ"),
    # The hiragana iteration marks ゝ ゞ and the digraph ゟ.
    ("ゝ", "ゟ"),
    # Katakana letters, from small ァ to ヺ.
    ("ァ", "ヺ"),
    # The long vowel mark ー, the katakana iteration marks ヽ ヾ
    # and the digraph ヿ.
    ("ー", "ヿ"),
    # Katakana Phonetic Extensions: small ㇰ to small ㇿ (Ainu).
    ("ㇰ", "ㇿ"),
    # Half-width katakana letters, from ｦ to ﾝ, with the
    # half-width long vowel mark ｰ (U+FF70).
    ("ｦ", "ﾝ"),
)

KANA_MARK_RANGES: tuple[CharacterRange, ...] = (
    # The combining voiced marks (U+3099, U+309A) and the spacing
    # voiced marks ゛ ゜.
    ("゙", "゜"),
    # The katakana double hyphen ゠.
    ("゠", "゠"),
    # The katakana middle dot ・.
    ("・", "・"),
    # The half-width middle dot ･.
    ("･", "･"),
    # The half-width voiced marks ﾞ ﾟ.
    ("ﾞ", "ﾟ"),
    # The ideographic comma 、 and full stop 。.
    ("、", "。"),
    # The wave dash 〜.
    ("〜", "〜"),
    # The full-width tilde ～.
    ("～", "～"),
    # The full-width equals sign ＝, used as a word separator.
    ("＝", "＝"),
)


def is_in_ranges(character: str, ranges: tuple[CharacterRange, ...]) -> bool:
    """Return True when the character lies in one of the ranges.

    A string that is not exactly one character (the empty string,
    or two or more characters) returns False.
    """
    if len(character) != SINGLE_CHARACTER_LENGTH:
        return False
    return any(first <= character <= last for first, last in ranges)


def is_kana_letter(character: str) -> bool:
    """Return True when one character is a kana letter.

    See the module docstring for what counts as a letter. A string
    that is not exactly one character returns False.
    """
    return is_in_ranges(character, KANA_LETTER_RANGES)


def is_kana_mark(character: str) -> bool:
    """Return True when one character is a mark allowed in kana text.

    A string that is not exactly one character returns False.
    """
    return is_in_ranges(character, KANA_MARK_RANGES)


def is_kana_character(character: str) -> bool:
    """Return True when one character may appear in a kana text.

    That is a kana letter or a kana mark. A string that is not
    exactly one character returns False.
    """
    return is_kana_letter(character) or is_kana_mark(character)


def is_kana_only(text: str) -> bool:
    """Return True when the text is kana.

    Every character must be a kana letter or a kana mark, and at
    least one must be a letter, so a text of marks alone (・, 〜, a
    lone voiced mark) is not kana. A kanji (including 々), a Latin
    letter, a digit or a space makes the result False. The empty
    string is not kana.
    """
    if not all(is_kana_character(character) for character in text):
        return False
    return any(is_kana_letter(character) for character in text)
