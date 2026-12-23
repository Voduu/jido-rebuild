"""The field text of a stored Anki field (design doc 5.1).

Anki fields hold HTML. The field text is the plain text of a stored
Expression or Meaning, and every comparison with one works on it.

It has two users: the sync endpoint, which converts the Expression
and the Meaning of each note before they are stored in the deck
mirror, and the duplicate check, whose deck notes hold field text.
The Reading field has its own rule (jido.kana.reading_to_kana).
"""

import html
import re

HTML_TAG = re.compile(r"<[^>]*>")
# Design doc 5.1: a tag becomes a space, so the words on both sides
# of a <br> stay apart.
TAG_REPLACEMENT = " "


def field_text(stored: str) -> str:
    """Return the field text of a stored Anki field.

    Each HTML tag becomes one space, then HTML entities are
    unescaped, then every run of whitespace (non-breaking spaces
    included) becomes one space and the ends are trimmed.

    Call once, on the raw stored field. An escaped tag such as
    &lt;b&gt; becomes the text <b>, and a second call would drop it.
    """
    without_tags = HTML_TAG.sub(TAG_REPLACEMENT, stored)
    # Tags are replaced before entities are unescaped, so an escaped
    # tag stays as text. Whitespace comes last, because &nbsp; is a
    # space only once it is unescaped.
    text = html.unescape(without_tags)
    # split() without an argument splits on every run of whitespace,
    # the non-breaking space included, and drops the ends.
    return " ".join(text.split())
