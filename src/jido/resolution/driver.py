"""The loop that resolves one word by asking a front end.

A front end is anything with answer(decision) and rejected(reason)
methods: the CLI prompt, a test's scripted answers, or (through the
server) the Anki add-on. resolve_word() calls the resolver, hands
each decision to the front end, checks the answer (check_answer),
turns it into the next Choices, and stops at the first result that is
not a decision. An invalid answer is passed back with its reason
through rejected(), and the same decision is asked again. The core
itself never reads input (design doc 4.4).

Each resolved card is added to the run's RunCards, so a word that
comes up again in the same run raises the duplicate prompt.
"""

from dataclasses import dataclass, replace
from enum import Enum
from typing import Protocol

from ..lookup.index import LookupIndexes
from .decisions import (
    LOWEST_DOWNSTEP,
    Choices,
    Decision,
    DecisionKind,
    DuplicateChoice,
    Extra,
    PitchChoice,
    PitchOption,
    ResolveResult,
    SenseNumbers,
    Status,
    is_number,
)
from .duplicates import DeckLookup, RunCards, combine_lookups
from .resolver import PitchCheck, go_back, resolve

# The value of a choice: an entry id or a downstep, a reading, or the
# sense numbers of the sense decision.
AnswerValue = int | str | SenseNumbers


class AnswerAction(Enum):
    """What the user did at a decision."""

    CHOOSE = "choose"
    SKIP = "skip"
    CONTINUE = "continue"
    BACK = "back"


# The extra each action needs on the decision. CHOOSE needs none.
EXTRA_FOR_ACTION: dict[AnswerAction, Extra] = {
    AnswerAction.SKIP: Extra.SKIP,
    AnswerAction.CONTINUE: Extra.CONTINUE,
    AnswerAction.BACK: Extra.BACK,
}


class AnswerError(ValueError):
    """An answer does not fit the decision it answers."""


@dataclass(frozen=True, slots=True)
class Answer:
    """One answer to a decision.

    Build one with the class methods. A choice carries the decision
    kind it answers and the chosen value (for the sense decision, a
    tuple of sense numbers).
    """

    action: AnswerAction
    kind: DecisionKind | None = None
    value: AnswerValue | None = None

    @classmethod
    def choose(cls, kind: DecisionKind, value: AnswerValue) -> "Answer":
        """Return an answer that picks an option."""
        return cls(AnswerAction.CHOOSE, kind=kind, value=value)

    @classmethod
    def skip(cls) -> "Answer":
        """Return an answer that skips the word."""
        return cls(AnswerAction.SKIP)

    @classmethod
    def continue_anyway(cls) -> "Answer":
        """Return an answer that makes the card despite a duplicate."""
        return cls(AnswerAction.CONTINUE)

    @classmethod
    def back(cls) -> "Answer":
        """Return an answer that goes back one choice."""
        return cls(AnswerAction.BACK)


class FrontEnd(Protocol):
    """Anything that answers decisions."""

    def answer(self, decision: Decision) -> Answer:
        """Return the user's answer to one decision."""
        ...

    def rejected(self, reason: str) -> None:
        """Tell the user why the last answer was refused.

        The same decision is asked again right after this call.
        """
        ...


def resolve_word(
    word: str,
    indexes: LookupIndexes,
    front_end: FrontEnd,
    lookup: DeckLookup,
    run_cards: RunCards | None = None,
    regenerating_note_id: int | None = None,
    pitch_check: PitchCheck | None = None,
) -> ResolveResult:
    """Resolve one word, asking the front end at each decision.

    `lookup` finds existing notes (the deck mirror), and `run_cards`
    holds the cards resolved earlier in this run; both feed the
    duplicate check. A resolved card is added to `run_cards`. Pass
    the same RunCards for every word of a run; without one, the word
    is checked against the deck only. The note with id
    `regenerating_note_id` is left out of the check. `pitch_check`
    decides whether the pitch prompt is asked; without one, it never
    is.

    Returns the first result that is not needs_decision: resolved,
    no_match or skipped.
    """
    if run_cards is None:
        run_cards = RunCards()
    all_notes = combine_lookups(lookup, run_cards)
    choices = Choices()
    while True:
        result = resolve(
            word,
            choices,
            indexes,
            all_notes,
            regenerating_note_id,
            pitch_check,
        )
        if result.status is not Status.NEEDS_DECISION:
            if result.resolved is not None:
                run_cards.add(result.resolved)
            return result
        decision = result.decision
        # A needs_decision result always carries its decision.
        assert decision is not None
        answer = ask_until_valid(front_end, decision)
        choices = apply_answer(choices, decision, answer)


def ask_until_valid(front_end: FrontEnd, decision: Decision) -> Answer:
    """Ask the decision until the front end gives a valid answer.

    Each invalid answer is passed back through rejected() with the
    reason check_answer gives, and the same decision is asked again.
    """
    while True:
        answer = front_end.answer(decision)
        reason = check_answer(decision, answer)
        if reason is None:
            return answer
        front_end.rejected(reason)


def apply_answer(
    choices: Choices, decision: Decision, answer: Answer
) -> Choices:
    """Return the choices after one answer to the decision.

    Back removes the latest user choice (go_back), skip sets the skip
    marker to the decision's kind, continue becomes the duplicate
    choice, and a choice is stored under the decision's kind. Skip
    at the pitch decision is the exception: it is stored as the
    pitch choice, because a skipped pitch still makes a card (design
    doc 4.3). An answer check_answer refuses raises AnswerError.
    """
    reason = check_answer(decision, answer)
    if reason is not None:
        raise AnswerError(reason)

    if answer.action is AnswerAction.BACK:
        return go_back(choices)
    if answer.action is AnswerAction.SKIP:
        if decision.kind is DecisionKind.PITCH:
            return replace(choices, downstep=PitchChoice.SKIP)
        return replace(choices, skipped_at=decision.kind)
    if answer.action is AnswerAction.CONTINUE:
        return replace(choices, duplicate=DuplicateChoice.CONTINUE)
    return store_choice(choices, decision, answer.value)


def store_choice(
    choices: Choices, decision: Decision, value: AnswerValue | None
) -> Choices:
    """Return the choices with a checked value stored.

    check_answer has made sure the value has the type the decision's
    kind needs; the isinstance checks only tell the type checker.
    The duplicate decision takes no choice (check_answer refuses
    one), so a kind without a branch here raises ValueError.
    """
    if decision.kind is DecisionKind.READING:
        assert isinstance(value, str)
        return replace(choices, reading=value)
    if decision.kind is DecisionKind.SENSE:
        assert isinstance(value, tuple)
        return replace(choices, senses=value)
    if decision.kind is DecisionKind.ENTRY:
        assert isinstance(value, int)
        return replace(choices, entry_id=value)
    if decision.kind is DecisionKind.PITCH:
        assert isinstance(value, int)
        return replace(choices, downstep=value)
    message = f"the {decision.kind.value!r} decision stores no choice"
    raise ValueError(message)


# ---------------------------------------------------------------------
# Checking an answer
# ---------------------------------------------------------------------


def check_answer(decision: Decision, answer: Answer) -> str | None:
    """Return why the answer does not fit the decision, or None.

    An answer is refused when it uses an extra the decision does not
    offer (so back is refused while the choices hold no user choice:
    the resolver offers back only once they do), when it continues
    at a decision that is not the duplicate decision, or when its
    choice is for another kind, has the wrong type, or names a value
    that was not offered. A pure function: nothing is changed.
    """
    extra = EXTRA_FOR_ACTION.get(answer.action)
    if extra is not None and extra not in decision.extras:
        return (
            f"{extra.value!r} is not offered at the "
            f"{decision.kind.value!r} decision"
        )
    if answer.action is AnswerAction.CONTINUE:
        return continue_problem(decision)
    if answer.action is AnswerAction.CHOOSE:
        return choice_problem(decision, answer)
    return None


def continue_problem(decision: Decision) -> str | None:
    """Return why continue does not fit the decision, or None."""
    if decision.kind is not DecisionKind.DUPLICATE:
        return (
            f"continue is answered only at the 'duplicate' decision, "
            f"not at the {decision.kind.value!r} decision"
        )
    return None


def choice_problem(decision: Decision, answer: Answer) -> str | None:
    """Return why the chosen value does not fit the decision, or None.

    The duplicate decision lists notes to look at, not to pick, so a
    choice there is refused: its answers are skip and continue.
    """
    if decision.kind is DecisionKind.DUPLICATE:
        return "the 'duplicate' decision takes skip or continue"
    if answer.kind is not decision.kind:
        kind_name = None if answer.kind is None else answer.kind.value
        return (
            f"a {kind_name!r} answer was given, but the decision is "
            f"{decision.kind.value!r}"
        )
    if decision.kind is DecisionKind.SENSE:
        return sense_numbers_problem(decision, answer.value)
    if decision.kind is DecisionKind.PITCH:
        return downstep_problem(decision, answer.value)
    type_reason = value_type_problem(decision.kind, answer.value)
    if type_reason is not None:
        return type_reason
    return not_offered_problem(decision, answer.value)


def value_type_problem(
    kind: DecisionKind, value: AnswerValue | None
) -> str | None:
    """Return why a single value has the wrong type, or None.

    The reading decision takes a text; the entry decision takes a
    number, never a boolean (True equals 1).
    """
    if kind is DecisionKind.READING:
        if not isinstance(value, str):
            return f"the answer must be a text, not {value!r}"
        return None
    if not is_number(value):
        return f"the answer must be a number, not {value!r}"
    return None


def sense_numbers_problem(
    decision: Decision, value: AnswerValue | None
) -> str | None:
    """Return why the sense numbers cannot be chosen, or None.

    The value is a tuple of one or more numbers that do not repeat,
    and each is among the offered senses.
    """
    if not isinstance(value, tuple):
        return f"the answer must be a tuple of numbers, not {value!r}"
    if not value:
        return "the sense choice holds no sense number"
    for number in value:
        if not is_number(number):
            return f"each sense must be a number, not {number!r}"
    if len(set(value)) != len(value):
        return f"the sense numbers repeat: {list(value)}"
    for number in value:
        reason = not_offered_problem(decision, number)
        if reason is not None:
            return reason
    return None


def downstep_problem(
    decision: Decision, value: AnswerValue | None
) -> str | None:
    """Return why the downstep cannot be chosen, or None.

    The value is a whole number (not a boolean) from 0 to the
    option's max_downstep, the reading's mora count.
    """
    if not is_number(value):
        return f"the downstep must be a whole number, not {value!r}"
    # is_number has made sure the value is an int.
    assert isinstance(value, int)
    max_downstep = pitch_option(decision).max_downstep
    if not LOWEST_DOWNSTEP <= value <= max_downstep:
        return (
            f"the downstep must be from {LOWEST_DOWNSTEP} to "
            f"{max_downstep}, not {value}"
        )
    return None


def pitch_option(decision: Decision) -> PitchOption:
    """Return the one option of a pitch decision."""
    option = decision.options[0]
    # The resolver builds a pitch decision with one PitchOption.
    assert isinstance(option, PitchOption)
    return option


# The word that names a value in a reason, for each decision kind.
VALUE_NAME_FOR_KIND: dict[DecisionKind, str] = {
    DecisionKind.ENTRY: "entry",
    DecisionKind.READING: "reading",
    DecisionKind.SENSE: "sense",
}


def not_offered_problem(
    decision: Decision, value: AnswerValue | None
) -> str | None:
    """Return a reason when the value is not among the options."""
    offered = decision.option_values()
    if value in offered:
        return None
    value_name = VALUE_NAME_FOR_KIND[decision.kind]
    return (
        f"{value_name} {value!r} is not among the options of the "
        f"{decision.kind.value!r} decision: {offered}"
    )
