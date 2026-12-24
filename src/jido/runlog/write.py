"""Write a finished log text to a file (design doc 14.3)."""

from pathlib import Path


def write_log(path: Path, text: str) -> None:
    r"""Write the text to path as UTF-8, with nothing added.

    The file has no byte-order mark, and a line break is "\n" on
    every system. An existing file is replaced. The folder is not
    created: a missing one raises FileNotFoundError, as in
    write_audio and write_package.
    """
    path.write_text(text, encoding="utf-8", newline="\n")
