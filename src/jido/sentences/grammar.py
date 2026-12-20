"""The known-grammar file loader (design doc 6.2).

`known_grammar.txt` holds one grammar point per line in the format of
the textbook entries, for example `～てから (after doing)`. Devonte
edits it by hand. A line that starts with `#` is a comment and is not
sent to the model, and blank lines are skipped.

The loader takes a path (design doc 11.7), so it needs no settings
code. Finding the file in the data folder is the caller's job.
"""

from pathlib import Path

# A line whose text starts with this, after the outer whitespace is
# removed, is a comment.
COMMENT_PREFIX = "#"


def load_known_grammar(path: Path) -> list[str]:
    """Return the grammar points of the file, in file order.

    The file is read as UTF-8, and a leading byte order mark (which
    some Windows editors write) is ignored. Each line is stripped of
    its outer whitespace; blank lines and comment lines are skipped.
    Duplicates are kept, since the file is copied as Devonte wrote
    it.

    Raise OSError (FileNotFoundError for a missing file) when the
    file cannot be read, and UnicodeDecodeError when it is not UTF-8.
    """
    text = path.read_text(encoding="utf-8-sig")
    points = []
    for line in text.splitlines():
        point = line.strip()
        if is_grammar_point(point):
            points.append(point)
    return points


def is_grammar_point(stripped_line: str) -> bool:
    """Return True when a stripped line is not blank or a comment."""
    if not stripped_line:
        return False
    return not stripped_line.startswith(COMMENT_PREFIX)
