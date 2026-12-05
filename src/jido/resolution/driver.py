"""The loop that resolves one word by asking a front end.

A front end is anything with an answer(decision) method: the CLI
prompt, a test's scripted answers, or (through the server) the Anki
add-on. resolve_word() calls the resolver, hands each decision to the
front end, turns the answer into the next Choices, and stops at the
first result that is not a decision. The core itself never reads
input (design doc 4.4).

Each resolved card is added to the run's RunCards, so a word that
comes up again in the same run raises the duplicate prompt.
"""

from dataclasses import dataclass, replace
from enum import Enum
from typing import Protocol

from ..lookup.index import LookupIndexes
from .decisions import (
    Choices,
    Decision,
    DecisionKind,
    DuplicateChoice,
    Extra,
    ResolveResult,
    SenseNumbers,
    Status,
)
from .duplicates import DeckLookup, RunCards, combine_lookups
from .resolver import go_back, resolve

# The value of a choice: an entry id or a sentence sense number, a
# reading, or the sense numbers of the sense decision.
AnswerValue = int | str | SenseNumbers


class AnswerAction(Enum):
    """What the user did at a decision."""

    CHOOSE = "choose"
    SKIP = "skip"
    OWN_MEANING = "own_meaning"
    CONTINUE = "continue"
    BACK = "back"


# The extra each action needs on the decision. CHOOSE needs none.
EXTRA_FOR_ACTION: dict[AnswerAction, Extra] = {
    AnswerAction.SKIP: Extra.SKIP,
    AnswerAction.OWN_MEANING: Extra.OWN_MEANING,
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
    tuple of sense numbers). An own meaning carries its text.
    """

    action: AnswerAction
    kind: DecisionKind | None = None
    value: AnswerValue | None = None
    text: str | None = None

    @classmethod
    def choose(cls, kind: DecisionKind, value: AnswerValue) -> "Answer":
        """Return an answer that picks an option."""
        return cls(AnswerAction.CHOOSE, kind=kind, value=value)

    @classmethod
    def skip(cls) -> "Answer":
        """Return an answer that skips the word."""
        return cls(AnswerAction.SKIP)

    @classmethod
    def own_meaning(cls, text: str) -> "Answer":
        """Return an answer that enters the user's own meaning."""
        return cls(AnswerAction.OWN_MEANING, text=text)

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


def resolve_word(
    word: str,
    indexes: LookupIndexes,
    front_end: FrontEnd,
    lookup: DeckLookup,
    run_cards: RunCards | None = None,
    regenerating_note_id: int | None = None,
) -> ResolveResult:
    """Resolve one word, asking the front end at each decision.

    `lookup` finds existing notes (the deck mirror), and `run_cards`
    holds the cards resolved earlier in this run; both feed the
    duplicate check. A resolved card is added to `run_cards`. Pass
    the same RunCards for every word of a run; without one, the word
    is checked against the deck only. The note with id
    `regenerating_note_id` is left out of the check.

    Returns the first result that is not needs_decision: resolved,
    no_match or skipped.
    """
    if run_cards is None:
        run_cards = RunCards()
    all_notes = combine_lookups(lookup, run_cards)
    choices = Choices()
    while True:
        result = resolve(
            word, choices, indexes, all_notes, regenerating_note_id
        )
        if result.status is not Status.NEEDS_DECISION:
            if result.resolved is not None:
                run_cards.add(result.resolved)
            return result
        decision = result.decision
        # A needs_decision result always carries its decision.
        assert decision is not None
        answer = front_end.answer(decision)
        choices = apply_answer(choices, decision, answer)


def apply_answer(
    choices: Choices, decision: Decision, answer: Answer
) -> Choices:
    """Return the choices after one answer to the decision.

    Back removes the latest user choice (go_back), skip sets the skip
    marker to the decision's kind, an own meaning becomes the sense
    choice, continue becomes the duplicate choice, and a choice is
    stored under the decision's kind. An
    extra the decision does not offer, or a choice for another kind,
    raises AnswerError. Whether a chosen value is among the options
    is checked by the resolver on the next call.
    """
    required_extra = EXTRA_FOR_ACTION.get(answer.action)
    if required_extra is not None and required_extra not in decision.extras:
        message = (
            f"the {decision.kind.value!r} decision does not offer "
            f"{required_extra.value!r}"
        )
        raise AnswerError(message)

    if answer.action is AnswerAction.BACK:
        return go_back(choices)
    if answer.action is AnswerAction.SKIP:
        return replace(choices, skipped_at=decision.kind)
    if answer.action is AnswerAction.OWN_MEANING:
        return replace(choices, own_meaning=answer.text)
    if answer.action is AnswerAction.CONTINUE:
        return replace(choices, duplicate=DuplicateChoice.CONTINUE)
    return store_choice(choices, decision, answer)


def store_choice(
    choices: Choices, decision: Decision, answer: Answer
) -> Choices:
    """Return the choices with the answer's value stored.

    The duplicate decision lists notes to look at, not to pick, so a
    choice there is refused: its answers are skip and continue.
    """
    if decision.kind is DecisionKind.DUPLICATE:
        message = "the 'duplicate' decision takes skip or continue"
        raise AnswerError(message)
    if answer.kind is not decision.kind:
        kind_name = None if answer.kind is None else answer.kind.value
        message = (
            f"a {kind_name!r} answer was given to the "
            f"{decision.kind.value!r} decision"
        )
        raise AnswerError(message)
    value = answer.value
    if decision.kind is DecisionKind.ENTRY:
        return replace(choices, entry_id=require_int(value))
    if decision.kind is DecisionKind.READING:
        return replace(choices, reading=require_str(value))
    if decision.kind is DecisionKind.SENSE:
        return replace(choices, senses=require_numbers(value))
    return replace(choices, sentence_sense=require_int(value))


def require_int(value: AnswerValue | None) -> int:
    """Return the value when it is a number (not a boolean)."""
    if isinstance(value, bool) or not isinstance(value, int):
        message = f"the answer must be a number, not {value!r}"
        raise AnswerError(message)
    return value


def require_str(value: AnswerValue | None) -> str:
    """Return the value when it is a text."""
    if not isinstance(value, str):
        message = f"the answer must be a text, not {value!r}"
        raise AnswerError(message)
    return value


def require_numbers(value: AnswerValue | None) -> SenseNumbers:
    """Return the value when it is a tuple of sense numbers."""
    if not isinstance(value, tuple):
        message = f"the answer must be a tuple of numbers, not {value!r}"
        raise AnswerError(message)
    for number in value:
        require_int(number)
    return value
