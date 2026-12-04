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

# Top-level keys the loader needs. The file has more (`languages`,
# `commonOnly`, `dictRevisions`), and those are ignored.
REQUIRED_TOP_LEVEL_KEYS = ("words", "version", "dictDate", "tags")

# Keys every entry must have. `kanji` may be an empty list, because
# kana-only words such as ルート have no kanji forms, but the key
# itself is present in every entry of the 2026-11-23 file.
REQUIRED_ENTRY_KEYS = ("id", "kanji", "kana", "sense")

# Sense numbers count from 1, as the dictionary prints them.
FIRST_SENSE_NUMBER = 1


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


def load_jmdict(path: Path) -> Dictionary:
    """Read a JMdict-simplified JSON file and return its contents.

    A missing file raises FileNotFoundError. A file with the wrong
    shape raises JmdictFormatError.
    """
    with path.open(encoding="utf-8") as dictionary_file:
        try:
            data = json.load(dictionary_file)
        except json.JSONDecodeError as error:
            message = f"{path} is not valid JSON: {error}"
            raise JmdictFormatError(message) from error

    if not isinstance(data, dict):
        message = f"{path}: the top level is not a JSON object"
        raise JmdictFormatError(message)

    for key in REQUIRED_TOP_LEVEL_KEYS:
        if key not in data:
            message = f"{path}: the top-level key {key!r} is missing"
            raise JmdictFormatError(message)

    entries = tuple(parse_entry(raw_entry) for raw_entry in data["words"])
    entries_by_id = {entry.id: entry for entry in entries}
    return Dictionary(
        version=data["version"],
        dict_date=data["dictDate"],
        tags=dict(data["tags"]),
        entries=entries,
        entries_by_id=entries_by_id,
    )


def parse_entry(raw_entry: dict[str, Any]) -> Entry:
    """Build an Entry from one item of the file's `words` list."""
    check_entry_keys(raw_entry)
    return Entry(
        id=raw_entry["id"],
        kanji=tuple(
            parse_kanji_form(raw_form) for raw_form in raw_entry["kanji"]
        ),
        kana=tuple(
            parse_kana_form(raw_form) for raw_form in raw_entry["kana"]
        ),
        senses=tuple(
            parse_sense(raw_sense, number)
            for number, raw_sense in enumerate(
                raw_entry["sense"], start=FIRST_SENSE_NUMBER
            )
        ),
    )


def check_entry_keys(raw_entry: dict[str, Any]) -> None:
    """Raise JmdictFormatError when an entry lacks a required key."""
    if "id" not in raw_entry:
        message = "an entry has no 'id'"
        raise JmdictFormatError(message)
    for key in REQUIRED_ENTRY_KEYS:
        if key not in raw_entry:
            entry_id = raw_entry["id"]
            message = f"entry {entry_id} has no {key!r}"
            raise JmdictFormatError(message)


def parse_kanji_form(raw_form: dict[str, Any]) -> KanjiForm:
    """Build a KanjiForm from one item of an entry's `kanji` list."""
    return KanjiForm(
        text=raw_form["text"],
        common=raw_form["common"],
        tags=tuple(raw_form["tags"]),
    )


def parse_kana_form(raw_form: dict[str, Any]) -> KanaForm:
    """Build a KanaForm from one item of an entry's `kana` list."""
    return KanaForm(
        text=raw_form["text"],
        common=raw_form["common"],
        tags=tuple(raw_form["tags"]),
        applies_to_kanji=tuple(raw_form["appliesToKanji"]),
    )


def parse_sense(raw_sense: dict[str, Any], number: int) -> Sense:
    """Build a Sense from one item of an entry's `sense` list."""
    return Sense(
        number=number,
        part_of_speech=tuple(raw_sense["partOfSpeech"]),
        applies_to_kanji=tuple(raw_sense["appliesToKanji"]),
        applies_to_kana=tuple(raw_sense["appliesToKana"]),
        misc=tuple(raw_sense["misc"]),
        glosses=tuple(gloss["text"] for gloss in raw_sense["gloss"]),
    )
