"""Write finished cards to an .apkg file (design doc 14.3, slice 5).

The cards come in finished: the ten field strings in the order of
design doc 5.1 and the audio files the card uses. Assembling a card
from the card data, the sentence reply and the audio names belongs
to slice 6.

Every check runs before anything is written. The function then
writes straight to the output path and does not create its folder.
genanki's errors are not caught: a failure while writing leaves a
partial file at the output path, and genanki leaves its temporary
collection file behind on every export (both known limits, 14.3).
"""

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

import genanki

from .model import FIELD_NAMES, build_model

# Design doc 5.3: the deck ID is the SHA-1 of the deck name, reduced
# below 2**31 as in the reference, so the same name gives the same
# deck.
DECK_ID_MODULUS = 1 << 31

# The fields whose [sound:...] tags must name one of the card's audio
# files (design doc 5.1).
SOUND_FIELD_NAMES = ("Audio", "Sentence Audio")
SOUND_TAG_PATTERN = re.compile(r"\[sound:([^\]]+)\]")

EXPRESSION_FIELD_INDEX = FIELD_NAMES.index("Expression")


class ExportError(Exception):
    """A card cannot be exported; nothing has been written."""


@dataclass(frozen=True, slots=True)
class ExportCard:
    """One finished card for the package.

    `fields` holds the ten field strings in the order of FIELD_NAMES.
    `audio_paths` holds the audio files the card uses; it is empty
    when the card's audio failed (design doc 8), and its sound fields
    are then empty too.
    """

    fields: tuple[str, ...]
    audio_paths: tuple[Path, ...]


def deck_id_for(deck_name: str) -> int:
    """Return the deck ID for a deck name, as the reference does."""
    digest = hashlib.sha1(deck_name.encode()).hexdigest()
    return int(digest, 16) % DECK_ID_MODULUS


def write_package(
    cards: list[ExportCard], deck_name: str, output_path: Path
) -> None:
    """Write the cards as an .apkg file at output_path.

    Raises ExportError, before anything is written, when a card does
    not have ten fields, when an audio path is not an existing file,
    or when a [sound:...] tag in Audio or Sentence Audio names no
    audio path of that card. A missing output folder raises the
    FileNotFoundError of genanki.
    """
    for position, card in enumerate(cards, start=1):
        check_card(position, card)
    deck = genanki.Deck(deck_id_for(deck_name), deck_name)
    model = build_model()
    for card in cards:
        # No guid argument: the note GUID stays at genanki's default
        # (design doc 5.3).
        deck.add_note(genanki.Note(model=model, fields=list(card.fields)))
    package = genanki.Package(deck)
    package.media_files = unique_audio_paths(cards)
    package.write_to_file(output_path)


def check_card(position: int, card: ExportCard) -> None:
    """Raise ExportError if the card cannot be exported.

    position is the card's 1-based place in the list, for the
    message.
    """
    if len(card.fields) != len(FIELD_NAMES):
        raise ExportError(
            f"card {position}: has {len(card.fields)} fields, "
            f"expected {len(FIELD_NAMES)}"
        )
    label = card_label(position, card)
    for path in card.audio_paths:
        if not path.is_file():
            raise ExportError(f"{label}: audio file not found: {path}")
    file_names = {path.name for path in card.audio_paths}
    for field_name in SOUND_FIELD_NAMES:
        field_text = card.fields[FIELD_NAMES.index(field_name)]
        for tag_name in SOUND_TAG_PATTERN.findall(field_text):
            if tag_name not in file_names:
                raise ExportError(
                    f"{label}: [sound:{tag_name}] in {field_name} "
                    "names none of the card's audio files"
                )


def card_label(position: int, card: ExportCard) -> str:
    """Return "card N (Expression)" for an error message."""
    expression = card.fields[EXPRESSION_FIELD_INDEX]
    return f"card {position} ({expression})"


def unique_audio_paths(cards: list[ExportCard]) -> list[str]:
    """Return every card's audio paths once, in first-seen order.

    A path shared by two cards, such as the expression audio of two
    senses of one word, goes into the package once (design doc 14.3).
    """
    unique: dict[Path, None] = {}
    for card in cards:
        for path in card.audio_paths:
            unique.setdefault(path, None)
    return [str(path) for path in unique]
