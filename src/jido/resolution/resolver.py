"""The resolver: a typed word plus the choices so far (design 4.4).

resolve() runs the lookup chain and walks the decisions in their
fixed order: entry, reading, sense, duplicate, sentence sense,
pitch. At each one:

- with several options, the user's stored choice is used, or the
  decision is returned when there is none yet;
- with one option, the resolver takes it without asking and stores
  nothing, so the choice is worked out again on the next call.

The duplicate decision (design doc 4.6) appears only when an existing
note matches the card; its answer is skip or continue.

The pitch decision (design doc 4.3, item 4) appears only when the
caller passes a PitchCheck and it finds no pitch row for the chosen
reading; its answer is a downstep from 0 to the mora count, or skip.
A pitch skip does not end the word: the card is made with a skipped
pitch. The check is passed in, so this shared module does not import
the Japanese pitch code; jido.cards.pitch provides it.

A word with no decision left is resolved. The resolver does no I/O
and keeps no state between calls: the caller sends the choices with
every call, as the stateless server route does.

Choices that do not fit the word raise InvalidChoicesError: a choice
that is not among the options, a choice for a decision the resolver
makes itself or does not ask, a choice for a later decision while an
earlier one is still open, or a skip marker for a decision that is
not the next one.
"""

from dataclasses import dataclass, replace
from typing import Protocol

from ..lookup.chain import find_word_matches
from ..lookup.index import LookupIndexes
from ..lookup.matching import Match, senses_for
from ..lookup.ordering import is_common_entry
from ..lookup.readings import offered_readings
from .decisions import (
    DECISION_ORDER,
    LOWEST_DOWNSTEP,
    SENSE_SEPARATOR,
    Choices,
    Decision,
    DecisionKind,
    DuplicateOption,
    EntryOption,
    Extra,
    InvalidChoicesError,
    Option,
    PitchChoice,
    PitchOption,
    ReadingOption,
    Resolved,
    ResolveResult,
    SenseNumbers,
    SenseOption,
)
from .duplicates import (
    DeckLookup,
    ExistingNote,
    find_duplicates,
    plain_meaning,
)

# The first gloss shown at the entry prompt, when a sense has none.
NO_GLOSS = ""


class PitchCheck(Protocol):
    """Anything that tells whether a word needs the pitch prompt."""

    def max_manual_downstep(
        self, entry_id: int, typed_form: str, reading: str
    ) -> int | None:
        """Return the highest downstep the user may enter, or None.

        None means the pitch data has a row for the word, so no
        prompt is needed. Otherwise the result is the reading's mora
        count, the highest downstep (odaka).
        """
        ...


@dataclass(frozen=True, slots=True)
class SenseSelection:
    """The outcome of the sense stage.

    `selected` holds the chosen senses in dictionary order, at least
    one.
    """

    selected: tuple[SenseOption, ...]

    @property
    def sense_numbers(self) -> SenseNumbers:
        """Return the numbers of the selected senses, in order."""
        return tuple(option.number for option in self.selected)

    @property
    def card_meaning(self) -> str:
        """Return the Meaning field the card gets (design doc 5.1)."""
        return SENSE_SEPARATOR.join(option.meaning for option in self.selected)


def resolve(
    word: str,
    choices: Choices,
    indexes: LookupIndexes,
    lookup: DeckLookup,
    regenerating_note_id: int | None = None,
    pitch_check: PitchCheck | None = None,
) -> ResolveResult:
    """Return the next decision for the word, or its final result.

    `word` is the typed word (already stripped of whitespace). See
    the module docstring for how `choices` are used. `lookup` finds
    the existing notes for the duplicate check, and the note with id
    `regenerating_note_id` is left out of it (design doc 4.6).
    `pitch_check` decides whether the pitch prompt is asked; without
    one, it never is.
    """
    check_choice_shapes(choices)
    matches = matches_with_readings(find_word_matches(word, indexes))
    if not matches:
        if choices.has_user_choice():
            message = f"{word!r} matched nothing, so it takes no choices"
            raise InvalidChoicesError(message)
        return ResolveResult.no_match(word)

    match = choose_entry(matches, choices)
    if isinstance(match, ResolveResult):
        return match
    reading = choose_reading(match, choices)
    if isinstance(reading, ResolveResult):
        return reading
    selection = choose_senses(match, reading, choices)
    if isinstance(selection, ResolveResult):
        return selection
    duplicate_result = check_duplicates(
        match, reading, selection, choices, lookup, regenerating_note_id
    )
    if duplicate_result is not None:
        return duplicate_result

    sentence_sense = choose_sentence_sense(selection.selected, choices)
    if isinstance(sentence_sense, ResolveResult):
        return sentence_sense
    downstep = choose_downstep(match, reading, choices, pitch_check)
    if isinstance(downstep, ResolveResult):
        return downstep
    reject_unused_skip(choices)
    return ResolveResult.resolved_as(
        resolved_with_senses(
            match, reading, selection, sentence_sense, downstep
        )
    )


def matches_with_readings(matches: tuple[Match, ...]) -> tuple[Match, ...]:
    """Return the matches that offer at least one reading, in order.

    A safeguard: the lookup chain already drops a match that offers
    no reading, with the same offered_readings(). Without a reading,
    the reading stage would have nothing to take and the entry prompt
    no first gloss to show, so such a match is never offered, and a
    word left with none gives no_match.
    """
    return tuple(match for match in matches if offered_readings(match))


# ---------------------------------------------------------------------
# The stages. Each returns its outcome, or the ResolveResult to return
# at once (a decision to ask, or skipped).
# ---------------------------------------------------------------------


def choose_entry(
    matches: tuple[Match, ...], choices: Choices
) -> Match | ResolveResult:
    """Return the chosen match, or the entry decision."""
    if len(matches) > 1:
        if choices.entry_id is None:
            options = tuple(entry_option(match) for match in matches)
            return ask(DecisionKind.ENTRY, options, choices)
        return chosen_match(matches, choices.entry_id)
    reject_automatic_choice(choices, DecisionKind.ENTRY)
    return matches[0]


def choose_reading(match: Match, choices: Choices) -> str | ResolveResult:
    """Return the chosen reading, or the reading decision."""
    readings = [reading.text for reading in offered_readings(match)]
    if len(readings) > 1:
        if choices.reading is None:
            options = tuple(ReadingOption(text) for text in readings)
            return ask(DecisionKind.READING, options, choices)
        return chosen_reading(readings, choices.reading)
    reject_automatic_choice(choices, DecisionKind.READING)
    return readings[0]


def choose_senses(
    match: Match, reading: str, choices: Choices
) -> SenseSelection | ResolveResult:
    """Return the chosen senses, or the sense decision."""
    sense_options = tuple(
        SenseOption(sense.number, sense.glosses)
        for sense in senses_for(match, reading)
    )
    if len(sense_options) > 1:
        if choices.senses is None:
            return ask(DecisionKind.SENSE, sense_options, choices)
        selected = chosen_senses(sense_options, choices.senses)
        return SenseSelection(selected=selected)
    reject_automatic_choice(choices, DecisionKind.SENSE)
    return SenseSelection(selected=sense_options)


def check_duplicates(
    match: Match,
    reading: str,
    selection: SenseSelection,
    choices: Choices,
    lookup: DeckLookup,
    regenerating_note_id: int | None,
) -> ResolveResult | None:
    """Return the duplicate decision, or None to go on.

    With no duplicate, a stored duplicate choice is refused, because
    the decision was never asked.
    """
    duplicates = find_duplicates(
        match.typed_form,
        reading,
        match.entry.senses,
        lookup,
        regenerating_note_id,
        selected_senses=selection.sense_numbers,
    )
    if not duplicates:
        if choices.duplicate is not None:
            message = (
                "a 'duplicate' choice was stored, but no existing note "
                "matches this card"
            )
            raise InvalidChoicesError(message)
        return None
    if choices.duplicate is None:
        options = tuple(duplicate_option(note) for note in duplicates)
        return ask(DecisionKind.DUPLICATE, options, choices)
    return None


def choose_sentence_sense(
    selected: tuple[SenseOption, ...], choices: Choices
) -> SenseOption | ResolveResult:
    """Return the sentence sense, or the sentence-sense decision."""
    if len(selected) > 1:
        if choices.sentence_sense is None:
            return ask(DecisionKind.SENSE_FOR_SENTENCE, selected, choices)
        return chosen_sentence_sense(selected, choices.sentence_sense)
    reject_automatic_choice(choices, DecisionKind.SENSE_FOR_SENTENCE)
    return selected[0]


def choose_downstep(
    match: Match,
    reading: str,
    choices: Choices,
    pitch_check: PitchCheck | None,
) -> int | None | ResolveResult:
    """Return the manual downstep, or the pitch decision.

    The result is None when no prompt is needed (no check given, or
    a pitch row was found) and when the user skipped the pitch. A
    stored pitch choice is refused when the prompt is not asked, and
    a stored downstep outside 0 to the mora count is refused.
    """
    max_downstep = None
    if pitch_check is not None:
        max_downstep = pitch_check.max_manual_downstep(
            int(match.entry.id), match.typed_form, reading
        )
    if max_downstep is None:
        if choices.downstep is not None:
            message = (
                "a 'downstep' choice was stored, but this word needs no "
                "pitch prompt"
            )
            raise InvalidChoicesError(message)
        return None
    if choices.downstep is None:
        option = PitchOption(match.typed_form, reading, max_downstep)
        return ask(DecisionKind.PITCH, (option,), choices)
    if choices.downstep is PitchChoice.SKIP:
        return None
    return chosen_downstep(choices.downstep, max_downstep)


def go_back(choices: Choices) -> Choices:
    """Return the choices without the user's latest choice.

    A skip marker is the latest choice when it is set. Otherwise the
    latest choice is the last one set in the fixed order (entry,
    reading, sense, duplicate, sentence sense, pitch). Automatic
    choices are never stored, so they are never removed. Empty
    choices come back unchanged. The choices belong to one word, so
    going back never reaches the previous word.
    """
    if choices.skipped_at is not None:
        return replace(choices, skipped_at=None)
    for kind in reversed(DECISION_ORDER):
        if choices.choice_for(kind) is not None:
            return choices.without(kind)
    return choices


# ---------------------------------------------------------------------
# Asking
# ---------------------------------------------------------------------


def ask(
    kind: DecisionKind, options: tuple[Option, ...], choices: Choices
) -> ResolveResult:
    """Return the decision of this kind, or skipped when it was skipped.

    Choices for later decisions are refused, because they were made
    without this decision. A skip marker for another kind is refused
    too: the word only reaches this decision when no earlier one was
    skipped.
    """
    reject_later_choices(choices, kind)
    if choices.skipped_at is not None:
        if choices.skipped_at is kind:
            return ResolveResult.skipped(kind)
        message = (
            f"the skip marker names {choices.skipped_at.value!r}, but "
            f"the next decision is {kind.value!r}"
        )
        raise InvalidChoicesError(message)
    decision = Decision(
        kind=kind,
        options=options,
        allow_multiple=kind is DecisionKind.SENSE,
        extras=extras_for(kind, choices),
    )
    return ResolveResult.needs_decision(decision)


def extras_for(kind: DecisionKind, choices: Choices) -> tuple[Extra, ...]:
    """Return the extras a decision offers.

    Skip is always offered, continue only at the duplicate decision,
    and back once the user has made a choice for this word.
    """
    extras = [Extra.SKIP]
    if kind is DecisionKind.DUPLICATE:
        extras.append(Extra.CONTINUE)
    if choices.has_user_choice():
        extras.append(Extra.BACK)
    return tuple(extras)


def entry_option(match: Match) -> EntryOption:
    """Return the entry prompt line for one match (design doc 4.2).

    The readings are those the reading prompt would offer, and the
    first gloss is that of the lowest-numbered sense listed for any
    of them.
    """
    entry = match.entry
    readings = offered_readings(match)
    listed = {
        sense.number: sense
        for reading in readings
        for sense in senses_for(match, reading.text)
    }
    first_sense = listed[min(listed)]
    first_gloss = first_sense.glosses[0] if first_sense.glosses else NO_GLOSS
    return EntryOption(
        entry_id=int(entry.id),
        written_forms=tuple(form.text for form in entry.kanji),
        readings=tuple(reading.text for reading in readings),
        first_gloss=first_gloss,
        common=is_common_entry(entry),
    )


def duplicate_option(note: ExistingNote) -> DuplicateOption:
    """Return the duplicate prompt line for one existing note.

    The meaning is shown as plain text, like the glosses of the other
    decisions: a deck note's Meaning is unescaped (R&amp;D), and a
    card from this run is shown as it is (plain_meaning).
    """
    return DuplicateOption(
        note_id=note.note_id,
        expression=note.expression,
        reading=note.reading,
        meaning=plain_meaning(note),
        this_run=note.this_run,
    )


# ---------------------------------------------------------------------
# Using stored choices
# ---------------------------------------------------------------------


def chosen_match(matches: tuple[Match, ...], entry_id: int) -> Match:
    """Return the match with the chosen entry id."""
    for match in matches:
        if int(match.entry.id) == entry_id:
            return match
    offered = [int(match.entry.id) for match in matches]
    message = f"entry {entry_id} is not among the entries {offered}"
    raise InvalidChoicesError(message)


def chosen_reading(readings: list[str], reading: str) -> str:
    """Return the chosen reading when it is offered."""
    if reading not in readings:
        message = f"reading {reading!r} is not among {readings}"
        raise InvalidChoicesError(message)
    return reading


def chosen_senses(
    options: tuple[SenseOption, ...], numbers: SenseNumbers | None
) -> tuple[SenseOption, ...]:
    """Return the chosen senses, in the order the options list them.

    The numbers must be offered and must not repeat.
    """
    if numbers is None:
        message = "no sense was chosen"
        raise InvalidChoicesError(message)
    offered = [option.number for option in options]
    for number in numbers:
        if number not in offered:
            message = f"sense {number} is not among the senses {offered}"
            raise InvalidChoicesError(message)
    return tuple(option for option in options if option.number in numbers)


def chosen_downstep(downstep: int, max_downstep: int) -> int:
    """Return the stored downstep when it is in the allowed range."""
    if not LOWEST_DOWNSTEP <= downstep <= max_downstep:
        message = (
            f"downstep {downstep} is not from {LOWEST_DOWNSTEP} to "
            f"{max_downstep}"
        )
        raise InvalidChoicesError(message)
    return downstep


def chosen_sentence_sense(
    selected: tuple[SenseOption, ...], number: int
) -> SenseOption:
    """Return the sentence sense if it is among the selected senses."""
    for option in selected:
        if option.number == number:
            return option
    offered = [option.number for option in selected]
    message = (
        f"sentence sense {number} is not among the selected senses {offered}"
    )
    raise InvalidChoicesError(message)


# ---------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------


def check_choice_shapes(choices: Choices) -> None:
    """Refuse choices that cannot be right for any word.

    The sense numbers are not empty and do not repeat, and the skip
    marker never names the pitch decision: a pitch skip is stored as
    the pitch choice, because it does not end the word.
    """
    if choices.skipped_at is DecisionKind.PITCH:
        message = (
            "the skip marker cannot name 'pitch'; a pitch skip is "
            f"stored as 'downstep': {PitchChoice.SKIP.value!r}"
        )
        raise InvalidChoicesError(message)
    if choices.senses is not None:
        if not choices.senses:
            message = "the sense choice holds no sense number"
            raise InvalidChoicesError(message)
        if len(set(choices.senses)) != len(choices.senses):
            message = f"the sense numbers repeat: {list(choices.senses)}"
            raise InvalidChoicesError(message)


def reject_automatic_choice(choices: Choices, kind: DecisionKind) -> None:
    """Refuse a stored choice for a decision the resolver makes itself.

    Automatic choices are never stored (design doc 4.4 payloads), so
    a stored one means the choices belong to another word or to a
    changed dictionary.
    """
    if choices.choice_for(kind) is not None:
        message = (
            f"a {kind.value!r} choice was stored, but this word has one "
            f"option there and it is chosen automatically"
        )
        raise InvalidChoicesError(message)


def reject_later_choices(choices: Choices, kind: DecisionKind) -> None:
    """Refuse choices for decisions after the one being asked."""
    later_kinds = DECISION_ORDER[DECISION_ORDER.index(kind) + 1 :]
    for later_kind in later_kinds:
        if choices.choice_for(later_kind) is not None:
            message = (
                f"a {later_kind.value!r} choice was stored, but the "
                f"{kind.value!r} decision is still open"
            )
            raise InvalidChoicesError(message)


def reject_unused_skip(choices: Choices) -> None:
    """Refuse a skip marker on a word that reached its result."""
    if choices.skipped_at is not None:
        message = (
            f"the skip marker names {choices.skipped_at.value!r}, but "
            f"that decision is not asked for this word"
        )
        raise InvalidChoicesError(message)


# ---------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------


def resolved_with_senses(
    match: Match,
    reading: str,
    selection: SenseSelection,
    sentence_sense: SenseOption,
    manual_downstep: int | None,
) -> Resolved:
    """Return the resolution for dictionary senses (design doc 5.1).

    `manual_downstep` is the downstep entered at the pitch prompt, or
    None when it was not asked or was skipped.
    """
    return Resolved(
        user_input=match.typed_form,
        entry_id=int(match.entry.id),
        reading=reading,
        meaning=selection.card_meaning,
        sentence_meaning=sentence_sense.meaning,
        sense_numbers=selection.sense_numbers,
        manual_downstep=manual_downstep,
    )
