"""Audio file names and the sentence text sent to speech (design 8).

Every audio file is named `jido-` plus the SHA-1 hex digest of its
key plus `.mp3`. The expression key is the raw Expression, an
underscore and the reading; the sentence key is the cleaned
sentence. Both keys match the reference, so the names of existing
audio files stay valid.
"""

import hashlib
import html
import re

AUDIO_NAME_PREFIX = "jido-"
AUDIO_NAME_SUFFIX = ".mp3"
# The reference hashes str.encode(), whose default is UTF-8.
KEY_ENCODING = "utf-8"
# Joins the Expression and the reading in the expression key.
EXPRESSION_KEY_SEPARATOR = "_"

# The reference's tag pattern, kept as it is so sentence names stay
# equal. Without DOTALL, "." does not match a newline, so a tag that
# spans lines is left in place.
TAG_PATTERN = re.compile(r"<.*?>")


def expression_audio_name(expression: str, reading: str) -> str:
    """Return the file name of the expression audio.

    `expression` is the raw Expression on the card, with no HTML
    escaping and no trimming; `reading` is the plain reading the
    card uses.
    """
    key = f"{expression}{EXPRESSION_KEY_SEPARATOR}{reading}"
    return audio_name(key)


def clean_sentence(japanese: str) -> str:
    """Return the sentence text that is spoken and hashed.

    Tags are removed first and HTML entities are unescaped second.
    In that order an escaped `&lt;b&gt;` becomes the characters
    `<b>` and stays in the text instead of being removed as a tag.
    Surrounding whitespace is kept.
    """
    without_tags = TAG_PATTERN.sub("", japanese)
    return html.unescape(without_tags)


def sentence_audio_name(clean_text: str) -> str:
    """Return the file name of the sentence audio.

    `clean_text` is the output of `clean_sentence`.
    """
    return audio_name(clean_text)


def audio_name(key: str) -> str:
    """Return `jido-`, the SHA-1 hex digest of `key`, and `.mp3`."""
    digest = hashlib.sha1(key.encode(KEY_ENCODING)).hexdigest()
    return f"{AUDIO_NAME_PREFIX}{digest}{AUDIO_NAME_SUFFIX}"
