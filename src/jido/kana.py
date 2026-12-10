"""Character checks for Japanese kana, and reading conversion.

A kana text is made of kana letters and the marks that appear in
kana texts. A kana letter stands for a sound: the hiragana and
katakana letters, the iteration marks (ゝ ゞ ヽ ヾ), the long vowel
mark ー, the digraphs ゟ and ヿ, the small katakana of the Katakana
Phonetic Extensions block and the half-width katakana. The marks
are punctuation and sound marks that never stand alone: ・, ゠,
the voiced sound marks, and the wave dash, tilde, comma, full stop
and equals sign found in dictionary readings.

is_kanji and contains_kanji tell whether an Expression needs
furigana (design 7).

reading_to_kana turns a card's Reading field, written with furigana
brackets, into plain kana (design 6.5).
"""

import html
import re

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


# ---------------------------------------------------------------------
# Kanji
# ---------------------------------------------------------------------

# The marks that stand for a kanji or are written like one: the
# iteration mark 々 (人々), the closing mark 〆 (〆切) and the
# ideographic zero 〇 (U+3005 to U+3007). The ditto mark 〃 (U+3003)
# is not a kanji and stays out.
KANJI_MARKS_RANGE: CharacterRange = ("\u3005", "\u3007")
CJK_EXTENSION_A_RANGE: CharacterRange = ("\u3400", "\u4dbf")
CJK_UNIFIED_IDEOGRAPHS_RANGE: CharacterRange = ("\u4e00", "\u9fff")
CJK_COMPATIBILITY_IDEOGRAPHS_RANGE: CharacterRange = ("\uf900", "\ufaff")
# Extensions B to F and the Compatibility Ideographs Supplement.
CJK_PLANE_2_RANGE: CharacterRange = ("\U00020000", "\U0002fa1f")
# Extensions G and H.
CJK_PLANE_3_RANGE: CharacterRange = ("\U00030000", "\U000323af")

KANJI_RANGES: tuple[CharacterRange, ...] = (
    KANJI_MARKS_RANGE,
    CJK_EXTENSION_A_RANGE,
    CJK_UNIFIED_IDEOGRAPHS_RANGE,
    CJK_COMPATIBILITY_IDEOGRAPHS_RANGE,
    CJK_PLANE_2_RANGE,
    CJK_PLANE_3_RANGE,
)


def is_kanji(character: str) -> bool:
    """Return True when one character counts as a kanji.

    That is a CJK ideograph or one of 々, 〆 and 〇. A string that is
    not exactly one character returns False.
    """
    return is_in_ranges(character, KANJI_RANGES)


def contains_kanji(text: str) -> bool:
    """Return True when a character of the text counts as a kanji."""
    return any(is_kanji(character) for character in text)


# Katakana that have a hiragana twin exactly 0x60 code points lower:
# small ァ to small ヶ, and the iteration marks ヽ ヾ (ゝ ゞ). ヷ to
# ヺ, the digraph ヿ, the extensions block and the half-width forms
# have no twin and are left as they are.
KATAKANA_WITH_HIRAGANA_TWIN_RANGES: tuple[CharacterRange, ...] = (
    ("ァ", "ヶ"),
    ("ヽ", "ヾ"),
)
KATAKANA_TO_HIRAGANA_OFFSET = 0x60

# Characters that only katakana uses. The long vowel mark ー and the
# middle dot ・ are left out, because hiragana texts use them too
# (すげー).
KATAKANA_ONLY_RANGES: tuple[CharacterRange, ...] = (
    # Katakana letters, from small ァ to ヺ.
    ("ァ", "ヺ"),
    # The katakana iteration marks ヽ ヾ and the digraph ヿ.
    ("ヽ", "ヿ"),
    # Katakana Phonetic Extensions.
    ("ㇰ", "ㇿ"),
    # Half-width katakana letters, around the half-width ｰ (U+FF70).
    ("ｦ", "ｯ"),
    ("ｱ", "ﾝ"),
)


def katakana_to_hiragana(text: str) -> str:
    """Return the text with each katakana that has a twin as hiragana.

    Every other character, including ー and kanji, stays as it is.
    アガる becomes あがる, and ルート becomes るーと.
    """
    return "".join(hiragana_twin(character) for character in text)


def hiragana_twin(character: str) -> str:
    """Return the hiragana twin of one katakana, or the character."""
    if is_in_ranges(character, KATAKANA_WITH_HIRAGANA_TWIN_RANGES):
        return chr(ord(character) - KATAKANA_TO_HIRAGANA_OFFSET)
    return character


def contains_katakana(text: str) -> bool:
    """Return True when a character of the text is katakana only.

    The long vowel mark ー and the middle dot ・ do not count.
    """
    return any(
        is_in_ranges(character, KATAKANA_ONLY_RANGES) for character in text
    )


# ---------------------------------------------------------------------
# Reading conversion (design 6.5)
# ---------------------------------------------------------------------

# Anki fields hold HTML (design 5.1), and the add-on sends the Reading
# field as it is, so tags and entities are removed before the brackets
# are read. An unescaped &nbsp; needs no step of its own: \s matches
# the non-breaking space, so it is removed with the other spaces.
HTML_TAG = re.compile(r"<[^>]*>")

# A block-level tag separates the text on its two sides, so it becomes
# a space and ends a furigana base: 一<br>人[にん] keeps 一 as
# 一 人[にん] does. Inline tags such as <b> and <span> can sit inside a
# word and are deleted outright. The `\b` keeps a longer name such as
# <param> from matching p.
BLOCK_LEVEL_TAG = re.compile(
    r"<\s*/?\s*(?:"
    r"br|hr|div|p|li|ul|ol|table|tr|td|th|h[1-6]"
    r"|blockquote|section|article|header|footer|nav|aside|main"
    r"|figure|figcaption|dl|dt|dd|pre|form|fieldset|address"
    r"|caption|thead|tbody|tfoot"
    r")\b[^>]*>",
    re.IGNORECASE,
)
BLOCK_TAG_REPLACEMENT = " "
INLINE_TAG_REPLACEMENT = ""

# Characters that show nothing and are not matched by \s: soft hyphen,
# zero-width space, zero-width non-joiner, zero-width joiner, the
# left-to-right and right-to-left marks, word joiner and the byte
# order mark. Pasted text often brings them into Anki fields. They are
# removed, not turned into spaces, so they never end a base.
INVISIBLE_CHARACTERS = re.compile(
    "[\u00ad\u200b\u200c\u200d\u200e\u200f\u2060\ufeff]"
)

# A furigana base followed by its bracket: the run of characters
# right before `[reading]` that are not whitespace or a bracket. A
# base therefore begins after the last space, the last `]`, or the
# start of the text, and may hold kana: 振り返[ふりかえ]る and
# 何[なん]ヶ[か]月[げつ] read as written. Kana before a kanji needs a
# space to stay out of the base (お 風呂[ふろ]), as in Anki's own
# furigana filter; the field builder writes that space.
FURIGANA_BASE_AND_BRACKET = re.compile(r"[^\s\[\]]+\[([^\]]*)\]")
BRACKET_CONTENTS = r"\1"
WHITESPACE = re.compile(r"\s+")


def reading_to_kana(reading: str) -> str:
    """Return a Reading field written with furigana as plain kana.

    Invisible characters are removed, block-level tags become a
    space, other tags are removed, and entities are unescaped. Each
    base followed by a bracket then becomes the bracket's contents,
    kana outside the brackets stays, and every space is removed:
    食[た]べる gives たべる, and お 風呂[ふろ] gives おふろ. A reading
    without brackets has nothing converted, but it is still cleaned
    of tags, entities, invisible characters and spaces, so ルート
    stays katakana and たべ る gives たべる.
    """
    visible = remove_invisible_characters(reading)
    without_block_tags = BLOCK_LEVEL_TAG.sub(BLOCK_TAG_REPLACEMENT, visible)
    without_tags = HTML_TAG.sub(INLINE_TAG_REPLACEMENT, without_block_tags)
    # Tags are removed before entities are unescaped, so escaped tag
    # text stays text. An entity such as &#8203; can produce an
    # invisible character, so they are removed once more.
    text = remove_invisible_characters(html.unescape(without_tags))
    kana = FURIGANA_BASE_AND_BRACKET.sub(BRACKET_CONTENTS, text)
    return WHITESPACE.sub("", kana)


def remove_invisible_characters(text: str) -> str:
    """Return the text without any of the INVISIBLE_CHARACTERS."""
    return INVISIBLE_CHARACTERS.sub("", text)
