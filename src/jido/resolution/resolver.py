"""The resolver: a typed word plus the choices so far (design 4.4).

resolve() runs the lookup chain and walks the decisions in their
fixed order: entry, reading, sense, sentence sense. At each one:

- with several options, the user's stored choice is used, or the
  decision is returned when there is none yet;
- with one option, the resolver takes it without asking and stores
  nothing, so the choice is worked out again on the next call.

A word with no decision left is resolved. The resolver does no I/O
and keeps no state between calls: the caller sends the choices with
every call, as the stateless server route does.

Choices that do not fit the word raise InvalidChoicesError: a choice
that is not among the options, a choice for a decision the resolver
makes itself, a choice for a later decision while an earlier one is
still open, or a skip marker for a decision that is not the next one.
"""

from dataclasses import replace

from ..lookup.chain import find_word_matches
from ..lookup.index import LookupIndexes
from ..lookup.matching import Match, senses_for
from ..lookup.ordering import is_common_entry
from .decisions import (
    DECISION_ORDER,
    MEANING_SEPARATOR,
    Choices,
    Decision,
    DecisionKind,
    EntryOption,
    Extra,
    Option,
    ReadingOption,
    Resolved,
    ResolveResult,
    SenseNumbers,
    SenseOption,
)
from .readings import offered_readings

# The first gloss shown at the entry prompt, when a sense has none.
NO_GLOSS = ""


class InvalidChoicesError(ValueError):
    """The stored choices do not fit the word's decisions."""


def resolve(
    word: str, choices: Choices, indexes: LookupIndexes
) -> ResolveResult:
    """Return the next decision for the word, or its final result.

    `word` is the typed word (already stripped of whitespace). See
    the module docstring for how `choices` are used.
    """
    check_choice_shapes(choices)
    matches = find_word_matches(word, indexes)
    if not matches:
        if choices.has_user_choice():
            message = f"{word!r} matched nothing, so it takes no choices"
            raise InvalidChoicesError(message)
        return ResolveResult.no_match(word)

    # Entry.
    if len(matches) > 1:
        if choices.entry_id is None:
            options = tuple(entry_option(match) for match in matches)
            return ask(DecisionKind.ENTRY, options, choices)
        match = chosen_match(matches, choices.entry_id)
    else:
        reject_automatic_choice(choices, DecisionKind.ENTRY)
        match = matches[0]

    # Reading.
    readings = [reading.text for reading in offered_readings(match)]
    if len(readings) > 1:
        if choices.reading is None:
            options = tuple(ReadingOption(text) for text in readings)
            return ask(DecisionKind.READING, options, choices)
        reading = chosen_reading(readings, choices.reading)
    else:
        reject_automatic_choice(choices, DecisionKind.READING)
        reading = readings[0]

    # Sense.
    sense_options = tuple(
        SenseOption(sense.number, sense.glosses)
        for sense in senses_for(match, reading)
    )
    if len(sense_options) > 1:
        if choices.choice_for(DecisionKind.SENSE) is None:
            return ask(DecisionKind.SENSE, sense_options, choices)
        if choices.own_meaning is not None:
            reject_unused_skip(choices)
            return ResolveResult.resolved_as(
                resolved_with_own_meaning(match, reading, choices.own_meaning)
            )
        selected = chosen_senses(sense_options, choices.senses)
    else:
        reject_automatic_choice(choices, DecisionKind.SENSE)
        selected = sense_options

    # Sentence sense.
    if len(selected) > 1:
        if choices.sentence_sense is None:
            return ask(DecisionKind.SENSE_FOR_SENTENCE, selected, choices)
        sentence_sense = chosen_sentence_sense(
            selected, choices.sentence_sense
        )
    else:
        reject_automatic_choice(choices, DecisionKind.SENSE_FOR_SENTENCE)
        sentence_sense = selected[0]

    reject_unused_skip(choices)
    return ResolveResult.resolved_as(
        resolved_with_senses(match, reading, selected, sentence_sense)
    )


def go_back(choices: Choices) -> Choices:
    """Return the choices without the user's latest choice.

    A skip marker is the latest choice when it is set. Otherwise the
    latest choice is the last one set in the fixed order (entry,
    reading, sense, sentence sense). Automatic choices are never
    stored, so they are never removed. Empty choices come back
    unchanged. The choices belong to one word, so going back never
    reaches the previous word.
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

    Skip is always offered, own meaning only at the sense decision,
    and back once the user has made a choice for this word.
    """
    extras = [Extra.SKIP]
    if kind is DecisionKind.SENSE:
        extras.append(Extra.OWN_MEANING)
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

    The sense choice is sense numbers or an own meaning, not both.
    The sense numbers are not empty and do not repeat. An own meaning
    is not blank, and it has no sentence sense, because its text is
    the sentence meaning.
    """
    if choices.senses is not None and choices.own_meaning is not None:
        message = "the sense choice holds both senses and an own meaning"
        raise InvalidChoicesError(message)
    if choices.senses is not None:
        if not choices.senses:
            message = "the sense choice holds no sense number"
            raise InvalidChoicesError(message)
        if len(set(choices.senses)) != len(choices.senses):
            message = f"the sense numbers repeat: {list(choices.senses)}"
            raise InvalidChoicesError(message)
    if choices.own_meaning is not None:
        if not choices.own_meaning.strip():
            message = "the own meaning is blank"
            raise InvalidChoicesError(message)
        if choices.sentence_sense is not None:
            message = "an own meaning takes no sentence sense"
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
    selected: tuple[SenseOption, ...],
    sentence_sense: SenseOption,
) -> Resolved:
    """Return the resolution for dictionary senses (design doc 5.1)."""
    return Resolved(
        user_input=match.typed_form,
        entry_id=int(match.entry.id),
        reading=reading,
        meaning=MEANING_SEPARATOR.join(option.meaning for option in selected),
        sentence_meaning=sentence_sense.meaning,
        sense_numbers=tuple(option.number for option in selected),
        own_meaning=False,
    )


def resolved_with_own_meaning(
    match: Match, reading: str, own_meaning: str
) -> Resolved:
    """Return the resolution for a meaning the user typed."""
    return Resolved(
        user_input=match.typed_form,
        entry_id=int(match.entry.id),
        reading=reading,
        meaning=own_meaning,
        sentence_meaning=own_meaning,
        sense_numbers=(),
        own_meaning=True,
    )
