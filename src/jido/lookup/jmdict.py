"""Load the JMdict-simplified JSON file into frozen dataclasses.

The loader keeps only the fields the design reads (design doc 4.2 and
4.5) and ignores the rest. It does not check the dictDate or the entry
count; the pin check lives in the extract cutting script.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Top-level keys the loader needs. The file has more
# (`dictRevisions`), and those are ignored.
REQUIRED_TOP_LEVEL_KEYS = (
    "words",
    "version",
    "dictDate",
    "tags",
    "languages",
    "commonOnly",
)

# The edition the design uses (design doc 4.5): the full English
# file. A file with more languages would put other languages' glosses
# into the Meaning field, and a common-only file would drop entries
# without a word.
REQUIRED_LANGUAGES = ["eng"]
REQUIRED_COMMON_ONLY = False
EDITION_NEEDED = (
    "the loader needs the full English file "
    "('languages' [\"eng\"], 'commonOnly' false)"
)

# Sense numbers count from 1, as the dictionary prints them.
FIRST_SENSE_NUMBER = 1

# Positions in error messages (of an entry in `words`, of a form, a
# gloss or a list item) also count from 1, as a person counts them.
FIRST_POSITION = 1

# JSON names of the Python types json.load produces, so an error
# message describes the file in the file's own terms.
JSON_TYPE_NAMES: dict[type, str] = {
    dict: "an object",
    list: "a list",
    str: "a string",
    bool: "a boolean",
    int: "a number",
    float: "a number",
    type(None): "null",
}


class JmdictFormatError(ValueError):
    """The dictionary file does not have the expected shape."""


@dataclass(frozen=True, slots=True)
class KanjiForm:
    """A written form of an entry that uses kanji."""

    text: str
    common: bool
    tags: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class KanaForm:
    """A reading of an entry, written in kana.

    `applies_to_kanji` holds the kanji texts the reading belongs to,
    or `*` for all of them. An empty tuple means the reading belongs
    to no kanji form (design doc 4.2).
    """

    text: str
    common: bool
    tags: tuple[str, ...]
    applies_to_kanji: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Sense:
    """One meaning of an entry.

    `number` is the 1-based position of the sense in its entry. It is
    kept so a filtered list shows the dictionary's numbering.
    """

    number: int
    part_of_speech: tuple[str, ...]
    applies_to_kanji: tuple[str, ...]
    applies_to_kana: tuple[str, ...]
    misc: tuple[str, ...]
    glosses: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Entry:
    """One JMdict entry.

    `id` is a string, as the JMdict-simplified file stores it.
    """

    id: str
    kanji: tuple[KanjiForm, ...]
    kana: tuple[KanaForm, ...]
    senses: tuple[Sense, ...]


@dataclass(frozen=True, slots=True)
class Dictionary:
    """The loaded dictionary file.

    `tags` maps a tag code (such as `uk`) to its description. The
    entries keep the order of the file.
    """

    version: str
    dict_date: str
    tags: Mapping[str, str]
    entries: tuple[Entry, ...]
    entries_by_id: Mapping[str, Entry]

    def entry(self, entry_id: str) -> Entry:
        """Return the entry with this id.

        Raises KeyError with a clear message when the id is unknown.
        """
        try:
            return self.entries_by_id[entry_id]
        except KeyError:
            message = f"no JMdict entry with id {entry_id!r}"
            raise KeyError(message) from None


def format_jmdict_version(version: str, dict_date: str) -> str:
    """Return the version with its dictDate: "3.6.2 (2026-11-23)".

    The log header and every attempt row use this text (design doc
    11.2, 12.2). The date is part of it because two files with the
    same version can hold different entries (4.5).
    """
    return f"{version} ({dict_date})"


def load_jmdict(path: Path) -> Dictionary:
    """Read a JMdict-simplified JSON file and return its contents.

    Problems with opening the file propagate as Python raises them: a
    missing file raises FileNotFoundError, and a folder or a missing
    permission raises the matching OSError.

    Every problem with the file's content raises JmdictFormatError,
    and its message starts with the path:

    - the file is not valid UTF-8, or not valid JSON;
    - the top level is not an object, or lacks `words`, `version`,
      `dictDate`, `tags`, `languages` or `commonOnly`;
    - `words` is not a list, `version` or `dictDate` is not a
      string, or `tags` is not an object whose values are strings;
    - the file is not the full English edition: `languages` is not
      the list ["eng"], or `commonOnly` is not the boolean false;
    - an entry is not an object, has no string `id`, or has no list
      `kanji`, `kana` or `sense`;
    - a kanji form lacks `text` (string), `common` (boolean) or
      `tags` (list of strings); a kana form lacks the same three or
      `appliesToKanji` (list of strings);
    - a sense lacks `partOfSpeech`, `appliesToKanji`,
      `appliesToKana` or `misc` (each a list of strings), or `gloss`
      (a list of objects, each with a string `text`);
    - an entry's `id`, a kanji form's `text` or a kana form's `text`
      is the empty string;
    - a sense's `partOfSpeech` list is empty;
    - two entries have the same id.

    A boolean is not accepted where a string or a list belongs, and a
    number is not accepted where a boolean belongs. A message about
    an entry names its id and its position in `words`, or only the
    position when the entry has no usable id.
    """
    data = read_json_object(path)
    for key in REQUIRED_TOP_LEVEL_KEYS:
        if key not in data:
            message = f"{path}: the top-level key {key!r} is missing"
            raise JmdictFormatError(message)

    file_place = str(path)
    check_edition(data, file_place)
    version = require_str(data, "version", file_place)
    dict_date = require_str(data, "dictDate", file_place)
    tags = parse_tags(data["tags"], file_place)
    raw_entries = require_list(data, "words", file_place)
    entries = tuple(
        parse_entry(raw_entry, position, file_place)
        for position, raw_entry in enumerate(raw_entries, start=FIRST_POSITION)
    )
    return Dictionary(
        version=version,
        dict_date=dict_date,
        tags=tags,
        entries=entries,
        entries_by_id=index_entries_by_id(entries, file_place),
    )


def read_json_object(path: Path) -> dict[str, Any]:
    """Read the file as UTF-8 JSON and return its top-level object."""
    with path.open(encoding="utf-8") as dictionary_file:
        try:
            data = json.load(dictionary_file)
        except UnicodeDecodeError as error:
            message = f"{path} is not valid UTF-8: {error}"
            raise JmdictFormatError(message) from error
        except json.JSONDecodeError as error:
            message = f"{path} is not valid JSON: {error}"
            raise JmdictFormatError(message) from error

    if not isinstance(data, dict):
        message = f"{path}: the top level is not a JSON object"
        raise JmdictFormatError(message)
    return data


def check_edition(data: dict[str, Any], file_place: str) -> None:
    """Raise unless the file is the full English edition.

    `commonOnly` must be the boolean false itself: the number 0
    equals False in Python, and it is refused.
    """
    languages = data["languages"]
    if languages != REQUIRED_LANGUAGES:
        message = (
            f"{file_place}: {EDITION_NEEDED}, but 'languages' is "
            f"{describe_json_value(languages)}"
        )
        raise JmdictFormatError(message)
    common_only = data["commonOnly"]
    if common_only is not REQUIRED_COMMON_ONLY:
        message = (
            f"{file_place}: {EDITION_NEEDED}, but 'commonOnly' is "
            f"{describe_json_value(common_only)}"
        )
        raise JmdictFormatError(message)


def parse_tags(raw_tags: object, file_place: str) -> dict[str, str]:
    """Check the `tags` table and return it as a new dict."""
    if not isinstance(raw_tags, dict):
        raise wrong_type_error(file_place, "tags", "an object", raw_tags)
    for code, description in raw_tags.items():
        if not isinstance(description, str):
            message = (
                f"{file_place}: 'tags' value for {code!r} must be a "
                f"string, not {json_type_name(description)}"
            )
            raise JmdictFormatError(message)
    return dict(raw_tags)


def index_entries_by_id(
    entries: tuple[Entry, ...], file_place: str
) -> dict[str, Entry]:
    """Map each id to its entry; raise when an id occurs twice."""
    entries_by_id: dict[str, Entry] = {}
    positions_by_id: dict[str, int] = {}
    for position, entry in enumerate(entries, start=FIRST_POSITION):
        first_position = positions_by_id.get(entry.id)
        if first_position is not None:
            message = (
                f"{file_place}: entry {entry.id} (position {position}) "
                f"has the same id as the entry at position "
                f"{first_position}"
            )
            raise JmdictFormatError(message)
        positions_by_id[entry.id] = position
        entries_by_id[entry.id] = entry
    return entries_by_id


def parse_entry(raw_entry: object, position: int, file_place: str) -> Entry:
    """Build an Entry from one item of the file's `words` list.

    `position` is the 1-based position of the item in `words`. Until
    the id is known, messages name the position only.
    """
    position_place = f"{file_place}: entry at position {position}"
    raw = require_object(raw_entry, position_place)
    entry_id = require_non_empty_str(raw, "id", position_place)
    place = f"{file_place}: entry {entry_id} (position {position})"
    # `kanji` may be an empty list, because kana-only words such as
    # ルート have no kanji forms, but the key itself is required.
    raw_kanji_forms = require_list(raw, "kanji", place)
    raw_kana_forms = require_list(raw, "kana", place)
    raw_senses = require_list(raw, "sense", place)
    return Entry(
        id=entry_id,
        kanji=tuple(
            parse_kanji_form(raw_form, f"{place}: kanji form {number}")
            for number, raw_form in enumerate(
                raw_kanji_forms, start=FIRST_POSITION
            )
        ),
        kana=tuple(
            parse_kana_form(raw_form, f"{place}: kana form {number}")
            for number, raw_form in enumerate(
                raw_kana_forms, start=FIRST_POSITION
            )
        ),
        senses=tuple(
            parse_sense(raw_sense, number, f"{place}: sense {number}")
            for number, raw_sense in enumerate(
                raw_senses, start=FIRST_SENSE_NUMBER
            )
        ),
    )


def parse_kanji_form(raw_form: object, place: str) -> KanjiForm:
    """Build a KanjiForm from one item of an entry's `kanji` list."""
    raw = require_object(raw_form, place)
    return KanjiForm(
        text=require_non_empty_str(raw, "text", place),
        common=require_bool(raw, "common", place),
        tags=require_str_list(raw, "tags", place),
    )


def parse_kana_form(raw_form: object, place: str) -> KanaForm:
    """Build a KanaForm from one item of an entry's `kana` list."""
    raw = require_object(raw_form, place)
    return KanaForm(
        text=require_non_empty_str(raw, "text", place),
        common=require_bool(raw, "common", place),
        tags=require_str_list(raw, "tags", place),
        applies_to_kanji=require_str_list(raw, "appliesToKanji", place),
    )


def parse_sense(raw_sense: object, number: int, place: str) -> Sense:
    """Build a Sense from one item of an entry's `sense` list."""
    raw = require_object(raw_sense, place)
    return Sense(
        number=number,
        part_of_speech=require_non_empty_str_list(raw, "partOfSpeech", place),
        applies_to_kanji=require_str_list(raw, "appliesToKanji", place),
        applies_to_kana=require_str_list(raw, "appliesToKana", place),
        misc=require_str_list(raw, "misc", place),
        glosses=parse_glosses(require_list(raw, "gloss", place), place),
    )


def parse_glosses(raw_glosses: list[Any], sense_place: str) -> tuple[str, ...]:
    """Return the `text` of each gloss object of a sense."""
    texts = []
    for number, raw_gloss in enumerate(raw_glosses, start=FIRST_POSITION):
        place = f"{sense_place}: gloss {number}"
        gloss = require_object(raw_gloss, place)
        texts.append(require_str(gloss, "text", place))
    return tuple(texts)


# ---------------------------------------------------------------------
# Shape checks. `place` says where a value sits, starting with the
# file path, for example "<path>: entry 1352570 (position 12): sense
# 3". Each check returns the value when it has the expected shape and
# raises JmdictFormatError otherwise.
# ---------------------------------------------------------------------


def json_type_name(value: object) -> str:
    """Return the JSON name of a parsed value's type, with article."""
    return JSON_TYPE_NAMES.get(type(value), type(value).__name__)


def describe_json_value(value: object) -> str:
    """Return a value as the file writes it, for an error message."""
    return json.dumps(value, ensure_ascii=False)


def wrong_type_error(
    place: str, key: str, expected: str, value: object
) -> JmdictFormatError:
    """Return the error for a key whose value has the wrong type."""
    message = (
        f"{place}: {key!r} must be {expected}, not {json_type_name(value)}"
    )
    return JmdictFormatError(message)


def require_object(value: object, place: str) -> dict[str, Any]:
    """Return the value if it is a JSON object."""
    if not isinstance(value, dict):
        message = f"{place} must be an object, not {json_type_name(value)}"
        raise JmdictFormatError(message)
    return value


def require_key(raw: dict[str, Any], key: str, place: str) -> object:
    """Return the value of a key that must be present."""
    if key not in raw:
        message = f"{place} has no {key!r}"
        raise JmdictFormatError(message)
    return raw[key]


def require_str(raw: dict[str, Any], key: str, place: str) -> str:
    """Return the value of a key that must hold a string."""
    value = require_key(raw, key, place)
    if not isinstance(value, str):
        raise wrong_type_error(place, key, "a string", value)
    return value


def require_non_empty_str(raw: dict[str, Any], key: str, place: str) -> str:
    """Return the value of a key that must hold a non-empty string.

    An empty id or text would be indexed under the key '', and an
    empty query would then match an entry.
    """
    value = require_str(raw, key, place)
    if not value:
        message = f"{place}: {key!r} must not be empty"
        raise JmdictFormatError(message)
    return value


def require_bool(raw: dict[str, Any], key: str, place: str) -> bool:
    """Return the value of a key that must hold a boolean.

    A number is refused, although Python accepts 1 and 0 as truth
    values.
    """
    value = require_key(raw, key, place)
    if not isinstance(value, bool):
        raise wrong_type_error(place, key, "a boolean", value)
    return value


def require_list(raw: dict[str, Any], key: str, place: str) -> list[Any]:
    """Return the value of a key that must hold a list.

    A string is refused, so it is never split into characters.
    """
    value = require_key(raw, key, place)
    if not isinstance(value, list):
        raise wrong_type_error(place, key, "a list", value)
    return value


def require_str_list(
    raw: dict[str, Any], key: str, place: str
) -> tuple[str, ...]:
    """Return the value of a key that must hold a list of strings."""
    items = require_list(raw, key, place)
    for number, item in enumerate(items, start=FIRST_POSITION):
        if not isinstance(item, str):
            message = (
                f"{place}: {key!r} item {number} must be a string, "
                f"not {json_type_name(item)}"
            )
            raise JmdictFormatError(message)
    return tuple(items)


def require_non_empty_str_list(
    raw: dict[str, Any], key: str, place: str
) -> tuple[str, ...]:
    """Return the value of a key that must hold strings, at least one.

    The design says the part-of-speech codes are never empty (design
    doc 4.5), and the suffix fallback depends on them (4.2).
    """
    items = require_str_list(raw, key, place)
    if not items:
        message = f"{place}: {key!r} must not be empty"
        raise JmdictFormatError(message)
    return items
