"""The duplicate check (design doc 4.6).

A duplicate is an existing note with the same expression, the same
reading and the same sense as the card being made. A different
reading or a different sense makes a new card. The expression and the
reading are compared exactly. The sense is compared through the
Meaning field:

- A Meaning made of JMdict senses is split on SENSE_SEPARATOR, and
  each part that equals the full text of a sense of the chosen entry
  (its glosses joined by "; ") is that sense.
- A Meaning with any other part is free text. The check cannot tell
  which sense it holds, so an expression and reading match always
  raises the prompt, and the user decides.

The notes come from a DeckLookup: the deck mirror (slice 6; a stub in
the tests until then) and the cards made earlier in this run.
"""

import html
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Protocol

from ..lookup.jmdict import Sense
from .decisions import (
    GLOSS_SEPARATOR,
    SENSE_SEPARATOR,
    Resolved,
    SenseNumbers,
)

SenseNumberSet = frozenset[int]


@dataclass(frozen=True, slots=True)
class ExistingNote:
    """A note the new card is compared with.

    `note_id` is the Anki note id, or None for a card made earlier in
    this run, which has no note yet; `this_run` is True exactly then.
    `meaning` is the Meaning field as stored, HTML-escaped for a note
    from Anki (R&amp;D).
    """

    note_id: int | None
    expression: str
    reading: str
    meaning: str
    this_run: bool

    def __post_init__(self) -> None:
        """Check that a note has an id exactly when it is not new."""
        if self.this_run != (self.note_id is None):
            message = (
                "a card from this run has no note id, and a note from "
                "the deck has one"
            )
            raise ValueError(message)


class DeckLookup(Protocol):
    """Anything that finds existing notes by expression and reading."""

    def matching(
        self, expression: str, reading: str
    ) -> tuple[ExistingNote, ...]:
        """Return the notes with exactly this expression and reading."""
        ...


class RunCards:
    """The cards resolved earlier in this run, as a DeckLookup.

    add() is called once a word is resolved, so a word that comes up
    again in the same run meets its first card at the duplicate
    prompt (design doc 4.6, Draft 15).
    """

    def __init__(self) -> None:
        """Start with no cards."""
        self.notes: list[ExistingNote] = []

    def add(self, resolved: Resolved) -> None:
        """Remember one resolved card."""
        self.notes.append(
            ExistingNote(
                note_id=None,
                expression=resolved.user_input,
                reading=resolved.reading,
                meaning=resolved.meaning,
                this_run=True,
            )
        )

    def matching(
        self, expression: str, reading: str
    ) -> tuple[ExistingNote, ...]:
        """Return the cards with exactly this expression and reading."""
        return notes_matching(self.notes, expression, reading)


class CombinedLookup:
    """Several DeckLookup objects asked in order, as one."""

    def __init__(self, lookups: Sequence[DeckLookup]) -> None:
        """Keep the lookups; their notes are returned in this order."""
        self.lookups = tuple(lookups)

    def matching(
        self, expression: str, reading: str
    ) -> tuple[ExistingNote, ...]:
        """Return the matching notes of every lookup, in order."""
        return tuple(
            note
            for lookup in self.lookups
            for note in lookup.matching(expression, reading)
        )


def combine_lookups(*lookups: DeckLookup) -> CombinedLookup:
    """Return one lookup that asks each of the given lookups."""
    return CombinedLookup(lookups)


def notes_matching(
    notes: Iterable[ExistingNote], expression: str, reading: str
) -> tuple[ExistingNote, ...]:
    """Return the notes whose expression and reading are equal.

    The comparison is exact, with no normalization.
    """
    return tuple(
        note
        for note in notes
        if note.expression == expression and note.reading == reading
    )


# ---------------------------------------------------------------------
# The check
# ---------------------------------------------------------------------


def find_duplicates(
    expression: str,
    reading: str,
    entry_senses: Sequence[Sense],
    lookup: DeckLookup,
    regenerating_note_id: int | None,
    *,
    selected_senses: SenseNumbers = (),
    own_meaning: str | None = None,
) -> tuple[ExistingNote, ...]:
    """Return the existing notes that should raise the prompt.

    The new card is given by exactly one of `selected_senses` (the
    numbers of its senses) and `own_meaning` (the text the user
    typed); giving both or neither raises ValueError. `entry_senses`
    are all the senses of the chosen entry. The note whose id is
    `regenerating_note_id` is never its own duplicate and is left
    out.

    For a card made from senses, a note is a duplicate when its
    Meaning shares a sense with the new card, or when its Meaning is
    free text. For an own meaning, the typed text is the sense: a
    note is a duplicate when its Meaning equals that text or is free
    text, and not when it is made of senses of the entry.

    The new card's senses come from their numbers, not from its
    joined Meaning, so a gloss that contains SENSE_SEPARATOR does not
    break the check. An existing note keeps only its text, so its
    Meaning is still split on SENSE_SEPARATOR.
    """
    has_senses = bool(selected_senses)
    has_own_meaning = own_meaning is not None
    if has_senses == has_own_meaning:
        message = "give either selected senses or an own meaning"
        raise ValueError(message)
    candidates = [
        note
        for note in lookup.matching(expression, reading)
        if note.note_id is None or note.note_id != regenerating_note_id
    ]
    if own_meaning is not None:
        own_text = own_meaning.strip()
        return tuple(
            note
            for note in candidates
            if is_own_meaning_duplicate(note, own_text, entry_senses)
        )
    selected = senses_sharing_text(selected_senses, entry_senses)
    return tuple(
        note
        for note in candidates
        if is_sense_duplicate(note, selected, entry_senses)
    )


def senses_sharing_text(
    selected_senses: SenseNumbers, entry_senses: Sequence[Sense]
) -> SenseNumberSet:
    """Return the selected senses and the senses with the same text.

    The new card's sense texts are built from the selected numbers.
    A sense whose full text equals one of them counts as selected
    too, as senses_in_meaning counts a stored text as each sense
    that has it. A number that is not a sense of the entry raises
    ValueError.
    """
    text_by_number = {
        sense.number: GLOSS_SEPARATOR.join(sense.glosses)
        for sense in entry_senses
    }
    selected_texts = set()
    for number in selected_senses:
        if number not in text_by_number:
            message = f"sense {number} is not a sense of the entry"
            raise ValueError(message)
        selected_texts.add(text_by_number[number])
    return frozenset(
        number
        for number, text in text_by_number.items()
        if text in selected_texts
    )


def is_sense_duplicate(
    note: ExistingNote,
    selected: SenseNumberSet,
    entry_senses: Sequence[Sense],
) -> bool:
    """Return True when a note duplicates a card made from senses."""
    existing = senses_in_meaning(stored_meaning(note), entry_senses)
    if existing is None:
        # Free text: the check cannot tell, so the user decides.
        return True
    return bool(existing & selected)


def is_own_meaning_duplicate(
    note: ExistingNote, own_text: str, entry_senses: Sequence[Sense]
) -> bool:
    """Return True when a note duplicates a card with an own meaning."""
    existing_text = stored_meaning(note)
    if existing_text == own_text:
        return True
    # A different meaning made of the entry's senses is another sense.
    # Any other text is free text, and the user decides.
    return senses_in_meaning(existing_text, entry_senses) is None


def stored_meaning(note: ExistingNote) -> str:
    """Return the note's Meaning as plain text, without outer spaces.

    Anki stores glosses HTML-escaped (R&amp;D for R&D), so the text
    is unescaped before it is compared with sense texts.
    """
    return html.unescape(note.meaning).strip()


def senses_in_meaning(
    meaning: str, entry_senses: Sequence[Sense]
) -> SenseNumberSet | None:
    """Return the senses a Meaning is made of, or None for free text.

    The Meaning is split on SENSE_SEPARATOR, and each part must equal
    the full text of a sense of the entry. A part equal to the text
    of several senses counts as each of them. One part that is not a
    sense text makes the whole Meaning free text.
    """
    numbers_by_text: dict[str, set[int]] = {}
    for sense in entry_senses:
        text = GLOSS_SEPARATOR.join(sense.glosses)
        numbers_by_text.setdefault(text, set()).add(sense.number)
    found: set[int] = set()
    for part in meaning.split(SENSE_SEPARATOR):
        numbers = numbers_by_text.get(part)
        if numbers is None:
            return None
        found.update(numbers)
    return frozenset(found)
