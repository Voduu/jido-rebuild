r"""Seed known_grammar.txt from the textbook files (design doc 6.2).

A one-time script. It copies the grammar points of Genki chapters 1
to 23 and Quartet chapters 1 to 3 into `known_grammar.txt`, one point
per line in the format of the textbook entries (for example
`～てから (after doing)`). After that Devonte edits the file by hand,
so the script refuses to overwrite an existing output file.

Each textbook file is a chapter, such as genki/genki_ch03.txt. It
starts with a "Chapter N" line, then a "Vocabulary:" section, then a
"Grammar:" section. A section header is a line that holds only a
name and a colon. The grammar points are the non-blank lines between
the "Grammar:" header and the next section header (or the end of the
file). A grammar line can hold a colon too ("Particles: を、で"),
but it has text after the colon, so it is never a header.

The textbook files and known_grammar.txt contain textbook text, so
they stay in the data folder, which git does not track.

Usage:
    python scripts/seed_known_grammar.py LEVELS_FOLDER OUTPUT_FILE
    python scripts/seed_known_grammar.py ~/repos/jido/data/levels \
        "${JIDO_DATA_DIR:-./data}/known_grammar.txt"
"""

import argparse
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

# The header that starts a chapter's grammar section.
GRAMMAR_HEADER = "Grammar:"

# A section header: a name of letters and spaces, then a colon, and
# nothing else on the line ("Vocabulary:", "Grammar:").
SECTION_HEADER = re.compile(r"[A-Za-z][A-Za-z ]*:")

# The grammar file loader reads a line that starts with this as a
# comment (src/jido/sentences/grammar.py), so a point that starts
# with it would be lost. The script stops on such a point.
COMMENT_PREFIX = "#"


@dataclass(frozen=True, slots=True)
class Textbook:
    """A textbook and the chapters the seed copies from it.

    The chapter files are `<folder>/<file_prefix><NN>.txt` inside the
    levels folder, with the chapter number written in two digits.
    """

    name: str
    folder: str
    file_prefix: str
    first_chapter: int
    last_chapter: int

    def chapters(self) -> range:
        """Return the chapter numbers, first to last inclusive."""
        return range(self.first_chapter, self.last_chapter + 1)

    def chapter_path(self, levels_dir: Path, chapter: int) -> Path:
        """Return the path of one chapter file."""
        file_name = f"{self.file_prefix}{chapter:02d}.txt"
        return levels_dir / self.folder / file_name


# The chapters Devonte has studied (design doc 6.2).
TEXTBOOKS = (
    Textbook(
        name="Genki",
        folder="genki",
        file_prefix="genki_ch",
        first_chapter=1,
        last_chapter=23,
    ),
    Textbook(
        name="Quartet",
        folder="quartet",
        file_prefix="quartet_ch",
        first_chapter=1,
        last_chapter=3,
    ),
)

# Exit codes. 1 is left out because Python exits with 1 when the
# script crashes on an error it does not catch, and 2 because
# argparse exits with 2 on a usage error.
EXIT_SUCCESS = 0
# The output file exists already; it is never overwritten.
EXIT_OUTPUT_EXISTS = 3
# A chapter file is missing, unreadable or has no grammar points.
EXIT_TEXTBOOK_ERROR = 4
# The output file cannot be written.
EXIT_WRITE_ERROR = 5


class TextbookError(Exception):
    """A chapter file is missing, unreadable or malformed."""


@dataclass(frozen=True, slots=True)
class TextbookPoints:
    """The grammar points copied from one textbook, in file order."""

    name: str
    points: tuple[str, ...]


def grammar_points_in(text: str) -> list[str]:
    """Return the grammar points of one chapter's text.

    Each line is stripped of its outer whitespace, and blank lines are
    skipped. Raise TextbookError when the text has no "Grammar:"
    header, when the section holds no point, or when a point starts
    with the comment prefix.
    """
    lines = [line.strip() for line in text.splitlines()]
    if GRAMMAR_HEADER not in lines:
        raise TextbookError(f'no "{GRAMMAR_HEADER}" line')
    start = lines.index(GRAMMAR_HEADER) + 1
    points = []
    for line in lines[start:]:
        if SECTION_HEADER.fullmatch(line):
            break
        if line:
            points.append(line)
    if not points:
        raise TextbookError(f'the "{GRAMMAR_HEADER}" section is empty')
    for point in points:
        if point.startswith(COMMENT_PREFIX):
            message = (
                f"the point {point!r} starts with {COMMENT_PREFIX!r},"
                " which the grammar file reads as a comment"
            )
            raise TextbookError(message)
    return points


def read_chapter_points(path: Path) -> list[str]:
    """Return the grammar points of one chapter file.

    Raise TextbookError, naming the path, when the file cannot be
    read as UTF-8 or has no grammar points.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        reason = error.strerror or str(error)
        raise TextbookError(f"{path}: {reason}") from error
    except UnicodeDecodeError as error:
        raise TextbookError(f"{path}: not UTF-8 ({error})") from error
    try:
        return grammar_points_in(text)
    except TextbookError as error:
        raise TextbookError(f"{path}: {error}") from error


def collect_points(
    levels_dir: Path, textbooks: Sequence[Textbook] = TEXTBOOKS
) -> list[TextbookPoints]:
    """Return the grammar points of every textbook, in order.

    The textbooks keep the given order, and each one's chapters run
    from first to last. Raise TextbookError on the first chapter
    file that fails.
    """
    collected = []
    for textbook in textbooks:
        points: list[str] = []
        for chapter in textbook.chapters():
            path = textbook.chapter_path(levels_dir, chapter)
            points.extend(read_chapter_points(path))
        collected.append(TextbookPoints(textbook.name, tuple(points)))
    return collected


def all_points(collected: Sequence[TextbookPoints]) -> list[str]:
    """Return the points of every textbook as one list, in order."""
    points = []
    for textbook_points in collected:
        points.extend(textbook_points.points)
    return points


def write_points(points: Sequence[str], output_path: Path) -> None:
    """Write one point per line to a new UTF-8 file.

    The file is opened in exclusive mode, so FileExistsError is raised
    when it exists, even if it appeared after the first check. Other
    write failures raise OSError.
    """
    with output_path.open("x", encoding="utf-8", newline="\n") as output:
        for point in points:
            output.write(f"{point}\n")


def count_lines(collected: Sequence[TextbookPoints]) -> list[str]:
    """Return the count lines: one per textbook, then the total."""
    lines = [
        f"{textbook_points.name}: {len(textbook_points.points)} points"
        for textbook_points in collected
    ]
    total = sum(len(textbook_points.points) for textbook_points in collected)
    lines.append(f"Total: {total} points")
    return lines


def print_output_exists(output_path: Path) -> None:
    """Print to stderr that the output file is kept as it is."""
    print(f"{output_path} exists already; not overwritten", file=sys.stderr)


def parse_arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    """Read the levels folder and the output path.

    With argv None, argparse reads the command line (sys.argv).
    """
    parser = argparse.ArgumentParser(
        description="Seed known_grammar.txt from the textbook files."
    )
    parser.add_argument(
        "levels_dir",
        type=Path,
        help="folder that holds the genki/ and quartet/ chapter files",
    )
    parser.add_argument(
        "output_file",
        type=Path,
        help="path of known_grammar.txt to create (never overwritten)",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Seed the grammar file and return the exit code.

    Every chapter is read before the output file is created, so a
    missing or malformed chapter leaves no output file behind.
    """
    arguments = parse_arguments(argv)
    output_path: Path = arguments.output_file
    # Checked first so a run that would be refused reads nothing.
    if output_path.exists():
        print_output_exists(output_path)
        return EXIT_OUTPUT_EXISTS

    try:
        collected = collect_points(arguments.levels_dir)
    except TextbookError as error:
        print(error, file=sys.stderr)
        return EXIT_TEXTBOOK_ERROR

    try:
        write_points(all_points(collected), output_path)
    except FileExistsError:
        print_output_exists(output_path)
        return EXIT_OUTPUT_EXISTS
    except OSError as error:
        reason = error.strerror or str(error)
        print(f"{output_path}: {reason}", file=sys.stderr)
        return EXIT_WRITE_ERROR

    for line in count_lines(collected):
        print(line)
    print(f"Wrote {output_path}")
    return EXIT_SUCCESS


if __name__ == "__main__":
    sys.exit(main())
