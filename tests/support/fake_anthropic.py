"""A fake Anthropic client for the pipeline tests (design doc 14.6).

The client answers each messages.create call through a handler: a
function that takes the user message and returns the reply text, or
raises an exception. Choosing the reply from the message keeps it
right when several threads call at once. No fake reaches Anthropic.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from types import SimpleNamespace

from anthropic.types import MessageParam, TextBlockParam

# Takes the user message; returns the reply text or raises.
Handler = Callable[[str], str]


@dataclass(frozen=True, slots=True)
class RecordedCall:
    """The arguments of one messages.create call."""

    system_prompt: str
    user_message: str
    model: str
    max_tokens: int


class FakeMessages:
    """Records each create call and answers it through the handler."""

    def __init__(self, handler: Handler) -> None:
        self.handler = handler
        self.calls: list[RecordedCall] = []

    def create(
        self,
        *,
        model: str,
        max_tokens: int,
        system: Sequence[TextBlockParam],
        messages: Sequence[MessageParam],
    ) -> SimpleNamespace:
        # Exactly one system block and one message, as generate_reply
        # sends them.
        (system_block,) = system
        (message,) = messages
        call = RecordedCall(
            system_prompt=system_block["text"],
            user_message=message["content"],
            model=model,
            max_tokens=max_tokens,
        )
        # Recorded before the handler runs, so a call that raises is
        # recorded too.
        self.calls.append(call)
        return fake_response(self.handler(call.user_message))


class FakeClient:
    """Stands in for anthropic.Anthropic: only `messages` is used."""

    def __init__(self, handler: Handler) -> None:
        self.messages = FakeMessages(handler)

    @property
    def calls(self) -> list[RecordedCall]:
        return self.messages.calls


def fake_response(text: str) -> SimpleNamespace:
    # Shaped like a Sonnet reply: a thinking block, then the text.
    return SimpleNamespace(
        content=[
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="text", text=text),
        ]
    )
