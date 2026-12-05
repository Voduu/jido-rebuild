"""A front end that answers decisions from a fixed list (slice 1).

Each decision takes the next answer from the list. The answer is
checked with the core's check_answer() first, so a script that drifts
from the prompts the word really raises fails with a clear message
instead of being asked again. An invalid scripted answer is a bug in
the test, so rejected() raises too.
"""

from jido.resolution.decisions import Decision
from jido.resolution.driver import Answer, check_answer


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
        reason = check_answer(decision, answer)
        if reason is not None:
            raise ScriptError(reason)
        return answer

    def rejected(self, reason: str) -> None:
        raise ScriptError(reason)

    @property
    def unused(self) -> list[Answer]:
        """Return the answers that were never given."""
        return self.answers[self.position :]
