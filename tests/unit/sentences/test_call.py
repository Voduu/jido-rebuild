"""Tests for the Anthropic call and the client factory.

The call is tested with a fake client: an object with a
`messages.create` method that records its keyword arguments and
returns a canned response or raises a canned error. Nothing here
touches the network or needs an API key. The factory builds a real
SDK client with a made-up key; building one sends no request.
"""

import json
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from jido.sentences.call import (
    CLIENT_MAX_RETRIES,
    generate_reply,
    make_client,
)
from jido.sentences.reply import first_text, parse_reply

SYSTEM_PROMPT = "You write one sentence.\nGrammar list (closed):\n～て"
USER_MESSAGE = "Expression: 目覚まし; Meaning: alarm clock"
MODEL = "claude-sonnet-5-5"
MAX_TOKENS = 4000

SPAN = '<span style="color: rgb(177, 156, 217)">'
REPLY_TEXT = json.dumps(
    {
        "japanese": f"毎朝{SPAN}目覚まし</span>が鳴ります。",
        "english": f"The {SPAN}alarm clock</span> rings every morning.",
    },
    ensure_ascii=False,
)

FAKE_API_KEY = "test-key-not-real"
MESSAGES_URL = "https://api.anthropic.com/v1/messages"


class FakeMessages:
    """Records each create call; returns or raises what it was given."""

    def __init__(
        self, response: object = None, error: Exception | None = None
    ) -> None:
        self.response = response
        self.error = error
        self.calls: list[dict[str, object]] = []

    def create(self, **kwargs: object) -> object:
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.response


class FakeClient:
    """Stands in for anthropic.Anthropic: only `messages` is used."""

    def __init__(self, messages: FakeMessages) -> None:
        self.messages = messages


def fake_response(text: str = REPLY_TEXT) -> SimpleNamespace:
    # Shaped like a Sonnet reply: a thinking block, then the text.
    return SimpleNamespace(
        content=[
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="text", text=text),
        ]
    )


def call_with(messages: FakeMessages) -> object:
    return generate_reply(
        FakeClient(messages),
        SYSTEM_PROMPT,
        USER_MESSAGE,
        MODEL,
        MAX_TOKENS,
    )


def rate_limit_error() -> anthropic.RateLimitError:
    request = httpx2.Request("POST", MESSAGES_URL)
    response = httpx2.Response(429, request=request)
    return anthropic.RateLimitError(
        "rate limited", response=response, body=None
    )


# --- The request ----------------------------------------------------


def test_create_is_called_once() -> None:
    messages = FakeMessages(fake_response())
    call_with(messages)
    assert len(messages.calls) == 1


def test_exact_keyword_arguments() -> None:
    messages = FakeMessages(fake_response())
    call_with(messages)
    assert messages.calls[0] == {
        "model": MODEL,
        "max_tokens": MAX_TOKENS,
        "system": [
            {
                "type": "text",
                "text": SYSTEM_PROMPT,
                "cache_control": {"type": "ephemeral"},
            }
        ],
        "messages": [{"role": "user", "content": USER_MESSAGE}],
    }


def test_no_temperature_or_other_option_is_sent() -> None:
    messages = FakeMessages(fake_response())
    call_with(messages)
    assert set(messages.calls[0]) == {
        "model",
        "max_tokens",
        "system",
        "messages",
    }


def test_system_prompt_is_one_cached_block() -> None:
    messages = FakeMessages(fake_response())
    call_with(messages)
    system = messages.calls[0]["system"]
    assert isinstance(system, list)
    assert len(system) == 1
    assert system[0]["cache_control"] == {"type": "ephemeral"}


def test_messages_hold_one_user_message() -> None:
    messages = FakeMessages(fake_response())
    call_with(messages)
    sent = messages.calls[0]["messages"]
    assert isinstance(sent, list)
    assert len(sent) == 1
    assert sent[0]["role"] == "user"
    assert sent[0]["content"] == USER_MESSAGE


def test_texts_are_sent_unchanged() -> None:
    # Leading and trailing whitespace, newlines and Japanese text are
    # not trimmed or rewritten.
    system_prompt = "\n  前置き\nKnown words:\n目覚まし、毎朝\n"
    user_message = "  Expression: 鳴る; Meaning: to ring  "
    messages = FakeMessages(fake_response())
    generate_reply(
        FakeClient(messages),
        system_prompt,
        user_message,
        MODEL,
        MAX_TOKENS,
    )
    call = messages.calls[0]
    assert call["system"][0]["text"] == system_prompt
    assert call["messages"][0]["content"] == user_message


def test_model_and_max_tokens_come_from_the_arguments() -> None:
    messages = FakeMessages(fake_response())
    generate_reply(
        FakeClient(messages),
        SYSTEM_PROMPT,
        USER_MESSAGE,
        "claude-haiku-5-5",
        1234,
    )
    assert messages.calls[0]["model"] == "claude-haiku-5-5"
    assert messages.calls[0]["max_tokens"] == 1234


def test_each_call_builds_its_own_request_objects() -> None:
    # A caller that changes one request's dicts must not change the
    # next request.
    messages = FakeMessages(fake_response())
    call_with(messages)
    messages.calls[0]["system"][0]["cache_control"]["type"] = "changed"
    call_with(messages)
    assert messages.calls[1]["system"][0]["cache_control"] == {
        "type": "ephemeral"
    }


# --- The return value -----------------------------------------------


def test_returns_the_response_object_itself() -> None:
    response = fake_response()
    messages = FakeMessages(response)
    assert call_with(messages) is response


def test_return_value_feeds_the_reply_reader() -> None:
    result = call_with(FakeMessages(fake_response()))
    parsed = parse_reply(first_text(result))
    assert parsed.problem is None
    assert "目覚まし" in parsed.japanese
    assert "alarm clock" in parsed.english


def test_response_with_bad_text_is_returned_unchecked() -> None:
    # The call does not judge the reply; the structural check is the
    # reply reader's job.
    response = fake_response("not json")
    assert call_with(FakeMessages(response)) is response


# --- Errors ---------------------------------------------------------


def test_rate_limit_error_propagates_unchanged() -> None:
    error = rate_limit_error()
    messages = FakeMessages(error=error)
    with pytest.raises(anthropic.RateLimitError) as caught:
        call_with(messages)
    assert caught.value is error
    assert len(messages.calls) == 1


def test_connection_error_propagates_unchanged() -> None:
    error = anthropic.APIConnectionError(
        request=httpx2.Request("POST", MESSAGES_URL)
    )
    messages = FakeMessages(error=error)
    with pytest.raises(anthropic.APIConnectionError) as caught:
        call_with(messages)
    assert caught.value is error
    assert len(messages.calls) == 1


def test_other_exception_propagates_unchanged() -> None:
    error = RuntimeError("unexpected")
    messages = FakeMessages(error=error)
    with pytest.raises(RuntimeError) as caught:
        call_with(messages)
    assert caught.value is error
    assert len(messages.calls) == 1


# --- The client factory ---------------------------------------------


def test_factory_sets_the_timeout_and_max_retries() -> None:
    client = make_client(FAKE_API_KEY)
    assert client.timeout.connect == 5.0
    assert client.timeout.read == 30.0
    assert client.timeout.write == 30.0
    assert client.timeout.pool == 30.0
    assert client.max_retries == 5
    assert CLIENT_MAX_RETRIES == 5


def test_factory_returns_an_anthropic_client() -> None:
    assert isinstance(make_client(FAKE_API_KEY), anthropic.Anthropic)


def test_factory_uses_the_given_key() -> None:
    assert make_client(FAKE_API_KEY).api_key == FAKE_API_KEY


def test_factory_ignores_the_key_in_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "key-from-environment")
    assert make_client(FAKE_API_KEY).api_key == FAKE_API_KEY
