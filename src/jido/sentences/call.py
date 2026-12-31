"""The Anthropic call that generates one sentence reply (6.13, 6.14).

One function sends a built system prompt and user message to the
Messages API once and returns the response object, which
`reply.first_text` reads (Sonnet sends a thinking block before the
text block, design doc 6.13). The system prompt goes in as one system
block with `cache_control` (6.8).

The function has no retry loop and catches no exception. The SDK
client already retries a 429 (honoring `retry-after`), 408, 409, 5xx
and connection errors, and the client factory raises its retry count
(6.14). Any error that is left propagates to the caller. A failed
structure check is a separate matter: it uses one of the
`sentence_retries` in the retry loop (6.6 item 5).
"""

import anthropic
from anthropic.types import Message, MessageParam, TextBlockParam

# The SDK retries 429 and honors retry-after (6.14); default is 2.
CLIENT_MAX_RETRIES = 5

# The limit for the read, write and pool phases. The call does not
# stream, so this is the wait for the whole reply (6.14).
REQUEST_TIMEOUT_SECONDS = 30.0

# The SDK's own default. A plain float timeout would raise it to the
# request timeout, so it is passed separately (6.14).
CONNECT_TIMEOUT_SECONDS = 5.0

# The role of the one message the call sends.
USER_ROLE = "user"

# The cache type for the system prompt block (design doc 6.8).
CACHE_TYPE = "ephemeral"


def make_client(api_key: str) -> anthropic.Anthropic:
    """Return an Anthropic client for the given API key.

    The key is passed in by the caller; this function reads no
    environment variable and no file.
    """
    return anthropic.Anthropic(
        api_key=api_key,
        max_retries=CLIENT_MAX_RETRIES,
        timeout=anthropic.Timeout(
            REQUEST_TIMEOUT_SECONDS, connect=CONNECT_TIMEOUT_SECONDS
        ),
    )


def generate_reply(
    client: anthropic.Anthropic,
    system_prompt: str,
    user_message: str,
    model: str,
    max_tokens: int,
) -> Message:
    """Send one generation request and return the response.

    The system prompt is one cached text block, and the messages list
    holds one user message. No temperature or other option is set.
    Errors from the SDK are not caught.
    """
    return client.messages.create(
        model=model,
        max_tokens=max_tokens,
        system=[system_block(system_prompt)],
        messages=[user_turn(user_message)],
    )


def system_block(system_prompt: str) -> TextBlockParam:
    """Return the system prompt as a text block marked for caching."""
    return {
        "type": "text",
        "text": system_prompt,
        "cache_control": {"type": CACHE_TYPE},
    }


def user_turn(user_message: str) -> MessageParam:
    """Return the one user message of the request."""
    return {"role": USER_ROLE, "content": user_message}
