"""The kanji info block for the Notes field (design doc 9 and 5.1).

The meanings come from KANJIDIC2, in the English JSON release of the
jmdict-simplified project. The file is a JSON object with `version`,
`dictDate` and `characters`, a list of entries. An entry has a
`literal` (the character) and, usually, a `readingMeaning` with
`groups`. Each group has `meanings`, objects with `lang` and
`value`, listed with the main meaning first.

An optional hand-edited override file (kanji_overrides.txt) replaces
the meanings of the kanji it lists, one line per kanji:

    両: both, pair

The block has one line per kanji of the word, in the order the kanji
appear, inside a div so a later script can split it out of Notes:

    <div class="jido-kanji" style="margin-bottom:0.6em">
    <b>青</b>: blue, green<br>...</div>

(shown on two lines here; the block itself has no newline).
"""

import html
import json
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from ..kana import is_kanji

# The inline style of the block's div: space below the block, so
# what follows it in Notes does not touch its last line.
BLOCK_STYLE = "margin-bottom:0.6em"

# ---------------------------------------------------------------------
# Data types
# ---------------------------------------------------------------------


class KanjidicFormatError(ValueError):
    """The KANJIDIC2 file does not have the shape described above."""


class KanjidicMissingError(FileNotFoundError):
    """The KANJIDIC2 file is not at the path given."""


class OverrideFormatError(ValueError):
    """A line of the override file does not have the right form."""


# The meanings of one kanji, in the order they are shown.
Meanings = tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Kanjidic:
    """The English meanings of each KANJIDIC2 character.

    `meanings_by_character` maps a character to its English meanings
    in file order, main meaning first; the tuple is empty for a
    character without one. `version` and `dict_date` are the file's
    own (`dict_date` is None when the file has none), and
    `character_count` is the number of entries in the file. The
    mapping is read-only.
    """

    meanings_by_character: Mapping[str, Meanings]
    version: str
    dict_date: str | None
    character_count: int

    def meanings(self, character: str) -> Meanings:
        """Return the meanings of a character, or () without any.

        A character missing from the file has no meanings either.
        """
        return self.meanings_by_character.get(character, ())


# The override file's content: a kanji and the meanings to show.
Overrides = Mapping[str, Meanings]


# ---------------------------------------------------------------------
# Loading KANJIDIC2
# ---------------------------------------------------------------------

# A byte order mark at the start of the file is accepted.
FILE_ENCODING = "utf-8-sig"

VERSION_KEY = "version"
DICT_DATE_KEY = "dictDate"
CHARACTERS_KEY = "characters"
LITERAL_KEY = "literal"
READING_MEANING_KEY = "readingMeaning"
GROUPS_KEY = "groups"
MEANINGS_KEY = "meanings"
LANG_KEY = "lang"
VALUE_KEY = "value"

ENGLISH = "en"

# A literal, an override key and a character of a word are all one
# character long.
SINGLE_CHARACTER_LENGTH = 1

# Entries, groups, meanings and lines are numbered from 1 in error
# messages, so they match a person's counting.
FIRST_NUMBER = 1


def load_kanjidic(path: Path) -> Kanjidic:
    """Read a jmdict-simplified KANJIDIC2 file and return its meanings.

    Raises KanjidicMissingError when the file does not exist, and
    KanjidicFormatError when it is not valid UTF-8 JSON, or when a
    key is missing or holds a value of the wrong type; the message
    names the key and, inside an entry, its number (from 1). Other
    OSErrors are raised as they are. When a character occurs twice,
    the first entry is kept, as in the other loaders.
    """
    raw = read_json(path)
    if not isinstance(raw, dict):
        found = type(raw).__name__
        message = f"{path}: expected a JSON object, found {found}"
        raise KanjidicFormatError(message)
    place = str(path)
    version = required_string(place, raw, VERSION_KEY)
    dict_date = optional_string(place, raw, DICT_DATE_KEY)
    raw_characters = required_list(place, raw, CHARACTERS_KEY)
    meanings_by_character: dict[str, Meanings] = {}
    for number, raw_entry in enumerate(raw_characters, start=FIRST_NUMBER):
        literal, meanings = parse_entry(f"{path}: entry {number}", raw_entry)
        # The first entry of a character wins.
        meanings_by_character.setdefault(literal, meanings)
    return Kanjidic(
        meanings_by_character=MappingProxyType(meanings_by_character),
        version=version,
        dict_date=dict_date,
        character_count=len(raw_characters),
    )


def read_json(path: Path) -> object:
    """Return the parsed file, with clear errors for common faults."""
    try:
        with path.open(encoding=FILE_ENCODING) as kanjidic_file:
            return json.load(kanjidic_file)
    except FileNotFoundError as error:
        message = f"the KANJIDIC2 file is not at {path}"
        raise KanjidicMissingError(message) from error
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        message = f"{path}: not valid UTF-8 JSON: {error}"
        raise KanjidicFormatError(message) from error


def parse_entry(place: str, raw_entry: object) -> tuple[str, Meanings]:
    """Return the literal of one entry and its English meanings."""
    entry = required_object(place, raw_entry)
    literal = required_string(place, entry, LITERAL_KEY)
    if len(literal) != SINGLE_CHARACTER_LENGTH:
        message = (
            f"{place}: field {LITERAL_KEY!r} must be one character, "
            f"found {literal!r}"
        )
        raise KanjidicFormatError(message)
    place = f"{place} ({literal})"
    # A missing or null readingMeaning means no meanings.
    raw_reading_meaning = entry.get(READING_MEANING_KEY)
    if raw_reading_meaning is None:
        return literal, ()
    reading_meaning = required_object(
        f"{place}, field {READING_MEANING_KEY!r}", raw_reading_meaning
    )
    raw_groups = required_list(place, reading_meaning, GROUPS_KEY)
    meanings: list[str] = []
    for number, raw_group in enumerate(raw_groups, start=FIRST_NUMBER):
        group_place = f"{place}, group {number}"
        meanings.extend(english_meanings(group_place, raw_group))
    return literal, tuple(meanings)


def english_meanings(place: str, raw_group: object) -> Iterator[str]:
    """Yield the English meanings of one group, in file order."""
    group = required_object(place, raw_group)
    raw_meanings = required_list(place, group, MEANINGS_KEY)
    for number, raw_meaning in enumerate(raw_meanings, start=FIRST_NUMBER):
        meaning_place = f"{place}, meaning {number}"
        meaning = required_object(meaning_place, raw_meaning)
        lang = required_string(meaning_place, meaning, LANG_KEY)
        value = required_string(meaning_place, meaning, VALUE_KEY)
        if lang == ENGLISH:
            yield value


def required_object(place: str, value: object) -> dict[str, object]:
    """Return a value that must be a JSON object."""
    if not isinstance(value, dict):
        found = type(value).__name__
        message = f"{place}: expected an object, found {found}"
        raise KanjidicFormatError(message)
    return value


def required_field(place: str, raw: Mapping[str, object], key: str) -> object:
    """Return a field that must be present."""
    if key not in raw:
        message = f"{place}: missing field {key!r}"
        raise KanjidicFormatError(message)
    return raw[key]


def required_string(place: str, raw: Mapping[str, object], key: str) -> str:
    """Return a field that must be present and a string."""
    value = required_field(place, raw, key)
    if not isinstance(value, str):
        raise wrong_type_error(place, key, "a string", value)
    return value


def optional_string(
    place: str, raw: Mapping[str, object], key: str
) -> str | None:
    """Return a field that may be absent, but is a string if present."""
    if key not in raw:
        return None
    return required_string(place, raw, key)


def required_list(
    place: str, raw: Mapping[str, object], key: str
) -> list[object]:
    """Return a field that must be present and a list."""
    value = required_field(place, raw, key)
    if not isinstance(value, list):
        raise wrong_type_error(place, key, "a list", value)
    return value


def wrong_type_error(
    place: str, key: str, expected: str, value: object
) -> KanjidicFormatError:
    """Return the error for a field of the wrong type."""
    found = type(value).__name__
    message = f"{place}: field {key!r} must be {expected}, found {found}"
    return KanjidicFormatError(message)


# ---------------------------------------------------------------------
# Loading the override file
# ---------------------------------------------------------------------

OVERRIDES_FILE_NAME = "kanji_overrides.txt"

KEY_SEPARATOR = ":"
MEANING_SEPARATOR = ","
LINE_END = "\n"
# The form a line must have, quoted in error messages.
LINE_FORM = "KANJI: meaning, meaning"


def load_overrides(path: Path) -> Overrides:
    """Read the override file and return each kanji's meanings.

    A missing file gives an empty mapping, and blank lines are
    skipped. Raises OverrideFormatError, naming the line number
    (from 1), for a line without a colon, a key that is not exactly
    one character, a line with no meanings or an empty meaning, and
    a kanji listed twice. Raises OSError when the file cannot be
    read, and UnicodeDecodeError when it is not UTF-8.
    """
    try:
        with path.open(encoding=FILE_ENCODING) as overrides_file:
            lines = list(overrides_file)
    except FileNotFoundError:
        return MappingProxyType({})
    return MappingProxyType(parse_overrides(path, lines))


def parse_overrides(path: Path, lines: Sequence[str]) -> dict[str, Meanings]:
    """Return the overrides of the lines, checking each one."""
    overrides: dict[str, Meanings] = {}
    first_lines: dict[str, int] = {}
    for line_number, line in enumerate(lines, start=FIRST_NUMBER):
        text = line.removesuffix(LINE_END).strip()
        if not text:
            continue
        place = f"{path}: line {line_number}"
        kanji, meanings = parse_override_line(place, text)
        if kanji in overrides:
            message = (
                f"{place}: {kanji} is listed twice "
                f"(first on line {first_lines[kanji]})"
            )
            raise OverrideFormatError(message)
        overrides[kanji] = meanings
        first_lines[kanji] = line_number
    return overrides


def parse_override_line(place: str, text: str) -> tuple[str, Meanings]:
    """Return the kanji and the meanings of one non-blank line."""
    key, separator, rest = text.partition(KEY_SEPARATOR)
    if not separator:
        message = f"{place}: no colon; expected {LINE_FORM!r}"
        raise OverrideFormatError(message)
    kanji = key.strip()
    if len(kanji) != SINGLE_CHARACTER_LENGTH:
        message = (
            f"{place}: the part before the colon must be one "
            f"character, found {kanji!r}"
        )
        raise OverrideFormatError(message)
    if not rest.strip():
        message = f"{place}: no meanings after the colon"
        raise OverrideFormatError(message)
    meanings = tuple(part.strip() for part in rest.split(MEANING_SEPARATOR))
    if not all(meanings):
        # An empty meaning comes from ",," or a trailing comma, and
        # would show as an empty item on the card.
        message = f"{place}: empty meaning between commas"
        raise OverrideFormatError(message)
    return kanji, meanings


# ---------------------------------------------------------------------
# The block
# ---------------------------------------------------------------------

BLOCK_START = f'<div class="jido-kanji" style="{BLOCK_STYLE}">'
BLOCK_END = "</div>"
LINE_BREAK = "<br>"
KANJI_START = "<b>"
KANJI_END = "</b>"
# Between the kanji and its meanings, and between two meanings.
LINE_KANJI_SEPARATOR = ": "
LINE_MEANING_SEPARATOR = ", "

# Quote marks need no escaping in text between tags, and 145
# KANJIDIC2 meanings contain one (one's, "the"). Left as they are,
# they stay readable in Anki's field editor.
ESCAPE_QUOTES = False

# The smallest useful cap; a line with no meaning would say nothing.
MINIMUM_MAX_MEANINGS = 1


def kanji_block(
    word: str, kanjidic: Kanjidic, overrides: Overrides, max_meanings: int
) -> str | None:
    """Return the kanji info block of a word, or None without a line.

    Each kanji of the word gets one line at its first appearance:
    its override meanings as written, or else its first
    `max_meanings` KANJIDIC2 meanings. Kana and other characters
    that are not kanji are skipped, and so is a kanji with neither
    an override nor a KANJIDIC2 meaning. Raises ValueError when
    max_meanings is below 1.
    """
    if max_meanings < MINIMUM_MAX_MEANINGS:
        message = (
            f"max_meanings must be {MINIMUM_MAX_MEANINGS} or more, "
            f"found {max_meanings}"
        )
        raise ValueError(message)
    lines = [
        block_line(kanji, meanings)
        for kanji, meanings in kanji_lines(
            word, kanjidic, overrides, max_meanings
        )
    ]
    if not lines:
        return None
    return BLOCK_START + LINE_BREAK.join(lines) + BLOCK_END


def kanji_lines(
    word: str, kanjidic: Kanjidic, overrides: Overrides, max_meanings: int
) -> list[tuple[str, Meanings]]:
    """Return each kanji of the word that gets a line, and its meanings.

    The kanji are in the order of their first appearance. The
    meanings are plain text, not yet escaped.
    """
    lines: list[tuple[str, Meanings]] = []
    seen: set[str] = set()
    for character in word:
        if not is_kanji(character) or character in seen:
            continue
        seen.add(character)
        meanings = line_meanings(character, kanjidic, overrides, max_meanings)
        if meanings:
            lines.append((character, meanings))
    return lines


def line_meanings(
    kanji: str, kanjidic: Kanjidic, overrides: Overrides, max_meanings: int
) -> Meanings:
    """Return the meanings a kanji's line shows, or () for no line.

    An override is shown as written, without the cap.
    """
    if kanji in overrides:
        return overrides[kanji]
    return kanjidic.meanings(kanji)[:max_meanings]


def line_text(kanji: str, meanings: Meanings) -> str:
    """Return a line as plain text, as in `青: blue, green`."""
    return kanji + LINE_KANJI_SEPARATOR + LINE_MEANING_SEPARATOR.join(meanings)


def block_line(kanji: str, meanings: Meanings) -> str:
    """Return one line of the block as HTML, the kanji in bold.

    The meanings come from outside the program, so they are escaped
    (design doc 5.1): &, < and >. The kanji is escaped too, though a
    kanji never needs it.
    """
    escaped = LINE_MEANING_SEPARATOR.join(
        html.escape(meaning, quote=ESCAPE_QUOTES) for meaning in meanings
    )
    escaped_kanji = html.escape(kanji, quote=ESCAPE_QUOTES)
    bold_kanji = KANJI_START + escaped_kanji + KANJI_END
    return bold_kanji + LINE_KANJI_SEPARATOR + escaped
