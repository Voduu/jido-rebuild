"""The system prompt and the user message for generation (6.13).

The system prompt is prompt v5, kept as a file in the package
(`jido/prompts/system_prompt.txt`, design doc 11.10). The app appends
the two sections the prompt names: the "Grammar list (closed)" (the
points of known_grammar.txt, one per line) and the "Known words" (the
allowed vocabulary of design doc 6.5, joined by 、). The known words
go in the system prompt so that prompt caching covers a run (6.8).

The assembly follows the v4 test round: the file text, the grammar
section and the known-word section joined by newlines. The file ends
with its own newline, so a blank line comes before the grammar
section, as in the test round.

The user message carries the target and one sense's glosses, with no
pitch number: the model always writes the type-0 color and the code
sets the final color (design doc 6.9).
"""

from collections.abc import Sequence
from importlib.resources import files

# The version stored in every attempt row and printed in the log
# header (design doc 6.13, 11.2). It changes when the system prompt
# or the format of the user message changes.
PROMPT_VERSION = "v5"

# Where the prompt file sits inside the jido package.
PROMPT_FOLDER = "prompts"
PROMPT_FILE_NAME = "system_prompt.txt"

# The section headers the prompt text refers to by name.
GRAMMAR_HEADER = "Grammar list (closed):"
KNOWN_WORDS_HEADER = "Known words:"

# The grammar points go one per line; the known words are joined by
# the ideographic comma, as the prompt tells the model.
GRAMMAR_SEPARATOR = "\n"
KNOWN_WORD_SEPARATOR = "、"

# The parts of the system prompt are joined by one newline.
PART_SEPARATOR = "\n"


def load_system_prompt() -> str:
    """Return the text of the packaged system prompt file.

    The file is read as UTF-8, and its text is returned unchanged,
    trailing newline included.
    """
    prompt_file = files("jido").joinpath(PROMPT_FOLDER, PROMPT_FILE_NAME)
    return prompt_file.read_text(encoding="utf-8")


def build_system_prompt(
    grammar_points: Sequence[str], known_words: Sequence[str]
) -> str:
    """Return the system prompt with the grammar and known-word lists.

    The parts are the packaged prompt text, the grammar section and
    the known-word section, joined by one newline each. Both lists
    keep their order. Nothing else is read; the caller loads the
    grammar file and builds the known set.
    """
    parts = [
        load_system_prompt(),
        grammar_section(grammar_points),
        known_words_section(known_words),
    ]
    return PART_SEPARATOR.join(parts)


def grammar_section(grammar_points: Sequence[str]) -> str:
    """Return the grammar header and the points, one per line."""
    return f"{GRAMMAR_HEADER}\n{GRAMMAR_SEPARATOR.join(grammar_points)}"


def known_words_section(known_words: Sequence[str]) -> str:
    """Return the known-words header and the words joined by 、."""
    words = KNOWN_WORD_SEPARATOR.join(known_words)
    return f"{KNOWN_WORDS_HEADER}\n{words}"


def build_user_message(expression: str, meaning: str) -> str:
    """Return the user message for one target expression.

    The meaning is the chosen sense's glosses as one string (joined
    by "; ", design doc 6.13). No pitch number is sent.
    """
    return f"Expression: {expression}; Meaning: {meaning}"
