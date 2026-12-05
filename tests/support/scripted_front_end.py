"""A front end that answers decisions from a fixed list (slice 1).

Each decision takes the next answer from the list. The answer is
checked against the decision first, so a script that drifts from the
prompts the word really raises fails with a clear message instead of
an error deep in the resolver.
"""

from jido.resolution.decisions import Decision, DecisionKind
from jido.resolution.driver import EXTRA_FOR_ACTION, Answer, AnswerAction


class ScriptError(AssertionError):
    """The script ran out, or an answer does not fit its decision."""


class ScriptedFrontEnd:
    """Answers decisions in order from a list of answers.

    `asked` records every decision the front end received, so a test
    can check which prompts a word raised.
    """

    def __init__(self, answers: list[Answer]) -> None:
        self.answers = list(answers)
        self.position = 0
        self.asked: list[Decision] = []

    def answer(self, decision: Decision) -> Answer:
        self.asked.append(decision)
        if self.position >= len(self.answers):
            raise ScriptError(
                f"the script ran out of answers at decision "
                f"{len(self.asked)} ({decision.kind.value!r})"
            )
        answer = self.answers[self.position]
        self.position += 1
        check_answer(decision, answer)
        return answer

    @property
    def unused(self) -> list[Answer]:
        """Return the answers that were never given."""
        return self.answers[self.position :]


def check_answer(decision: Decision, answer: Answer) -> None:
    """Raise ScriptError when the answer does not fit the decision."""
    extra = EXTRA_FOR_ACTION.get(answer.action)
    if extra is not None:
        if extra not in decision.extras:
            raise ScriptError(
                f"{extra.value!r} is not offered at the "
                f"{decision.kind.value!r} decision"
            )
        return
    assert answer.action is AnswerAction.CHOOSE
    if decision.kind is DecisionKind.DUPLICATE:
        raise ScriptError(
            "the 'duplicate' decision takes skip or continue, not a choice"
        )
    if answer.kind is not decision.kind:
        raise ScriptError(
            f"the answer is for {answer.kind!r}, but the decision is "
            f"{decision.kind.value!r}"
        )
    offered = decision.option_values()
    chosen = (
        list(answer.value)
        if decision.kind is DecisionKind.SENSE
        and isinstance(answer.value, tuple)
        else [answer.value]
    )
    for value in chosen:
        if value not in offered:
            raise ScriptError(
                f"{value!r} is not among the options of the "
                f"{decision.kind.value!r} decision: {offered}"
            )
