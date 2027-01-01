r"""Compare the new pitch code with the deck and the reference.

A developer script, not part of pytest. It reads an Anki "Notes in
Plain Text" export of the vocab deck (with HTML, note type and deck
included), and for each vocab note:

1. takes the Expression and the Reading, turned into plain kana by
   jido.kana.reading_to_kana;
2. finds the note's JMdict entry with the lookup chain (the first
   match that offers the reading), and looks up the downstep in
   Kanjium's accents.txt with jido.cards.pitch.lookup_pitch and its
   fallback;
3. computes the Pitch Type and the SVG with jido.cards.pitch_diagram
   and compares them with the note's Pitch Type and Pitch Accent
   fields. The SVG text is compared with HTML comments removed and
   whitespace runs collapsed;
4. when the reference's pitch.py is given, runs its own type and
   drawing code (fetch_pitch_accent with a stub session that holds
   one row) on the same reading and downstep, and compares the new
   SVG and type with it.

The script changes nothing and prints its report. The export is
personal data and stays out of git (data/ is ignored).

Usage:
    python scripts/compare_pitch_with_deck.py EXPORT ACCENTS [OLD_PITCH]
        [--dictionary JMDICT_FILE]

The dictionary defaults to dictionaries/jmdict.json in the data folder
($JIDO_DATA_DIR, with ./data as the development default).
"""

import argparse
import importlib.util
import re
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType

from parity_check import (
    DICTIONARIES_FOLDER_NAME,
    DICTIONARY_FILE_NAME,
    EXPRESSION,
    READING,
    VOCAB_FIELD_COLUMNS,
    ExportFormatError,
    ExportNote,
    SetupError,
    check_layout,
    needs_cleanup,
    parse_export,
    plain_text,
    read_export,
)

from jido.cards.pitch import PitchIndex, PitchMatch, load_pitch, lookup_pitch
from jido.cards.pitch_diagram import pitch_svg, pitch_type, split_morae
from jido.kana import katakana_to_hiragana, reading_to_kana
from jido.lookup.chain import find_word_matches
from jido.lookup.index import LookupIndexes, build_indexes
from jido.lookup.jmdict import Entry, load_jmdict
from jido.lookup.matching import readings_for
from jido.settings import resolve_data_dir

# The two pitch fields, at the same columns in both vocab note types
# (confirmed against the export on 2026-12-12: column 9 holds only
# Pitch Type values and column 8 the SVG).
PITCH_ACCENT_COLUMN = 8
PITCH_TYPE_COLUMN = 9

# The entry used when the lookup chain finds none: no siblings, so
# only the typed form is looked up.
NO_ENTRY = Entry(id="", kanji=(), kana=(), senses=())

EXAMPLE_LIMIT = 20
HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
WHITESPACE_RUN = re.compile(r"\s+")
SVG_TEXT = re.compile(r"<text[^>]*>([^<]*)</text>")
SVG_DOT = re.compile(r'<circle r="5" cx="\d+" cy="(\d+)"')
SVG_WIDTH = re.compile(r'width="([^"]*)"')
HIGH_DOT_Y = "5"
# Characters shown around the first difference of two SVG texts.
CONTEXT_CHARACTERS = 40


# ---------------------------------------------------------------------
# The reference's code
# ---------------------------------------------------------------------


class ReferenceInput(RuntimeError):
    """The reference asked for input, which the stub never gives."""


def load_reference(path: Path) -> ModuleType:
    """Import the reference's pitch.py by file path.

    Its input() is replaced, so a lookup miss raises instead of
    waiting at a prompt.
    """
    spec = importlib.util.spec_from_file_location("reference_pitch", path)
    if spec is None or spec.loader is None:
        message = f"cannot import {path}"
        raise SetupError(message)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.input = refuse_input  # type: ignore[attr-defined]
    return module


def refuse_input(prompt: str = "") -> str:
    """Stand in for input() inside the reference."""
    raise ReferenceInput(prompt)


class Stub:
    """An object that takes any attribute, for the session and card."""


def reference_output(
    module: ModuleType, reading: str, downstep: int
) -> tuple[str, str]:
    """Return the reference's SVG and Pitch Type for one input.

    The session holds one row, for the stub card's expression with
    this reading and downstep, so the reference finds it and goes
    straight to its type and drawing code.
    """
    session = Stub()
    session.accents_by_expression = {"X": [[reading, str(downstep)]]}
    session.cards_partial_failure = []
    card = Stub()
    card.expr = "X"
    card.expr_reading = reading
    card.user_input = "X"
    card.pitch_manual = False
    module.fetch_pitch_accent(session, card)
    return card.pitch_accent, card.pitch_accent_type


# ---------------------------------------------------------------------
# One note
# ---------------------------------------------------------------------


@dataclass
class NoteComparison:
    """What the script found for one vocab note."""

    expression: str
    reading: str
    stored_type: str
    stored_svg: str
    entry_found: bool = False
    result: PitchMatch | None = None
    new_type: str = ""
    new_svg: str = ""
    new_error: str = ""
    old_type: str = ""
    old_svg: str = ""
    old_error: str = ""


def compare_note(
    note: ExportNote,
    indexes: LookupIndexes,
    pitch: PitchIndex,
    reference: ModuleType | None,
) -> NoteComparison:
    """Look up, compute and collect the values of one note."""
    columns = VOCAB_FIELD_COLUMNS[note.note_type]
    comparison = NoteComparison(
        expression=plain_text(note.column(columns[EXPRESSION])),
        reading=reading_to_kana(note.column(columns[READING])),
        stored_type=note.column(PITCH_TYPE_COLUMN).strip(),
        stored_svg=normalized_svg(note.column(PITCH_ACCENT_COLUMN)),
    )
    entry = find_entry(comparison, indexes)
    comparison.result = lookup_pitch(
        pitch, entry, comparison.expression, comparison.reading, indexes
    )
    if comparison.result is None:
        return comparison
    downstep = comparison.result.downstep
    add_new_values(comparison, downstep)
    if reference is not None:
        add_reference_values(comparison, reference, downstep)
    return comparison


def find_entry(comparison: NoteComparison, indexes: LookupIndexes) -> Entry:
    """Return the first matching entry that offers the reading.

    Returns NO_ENTRY when the chain finds no entry with the reading,
    so only the typed form is looked up.
    """
    expression = comparison.expression
    if not expression or needs_cleanup(expression):
        return NO_ENTRY
    wanted = katakana_to_hiragana(comparison.reading)
    for match in find_word_matches(expression, indexes):
        readings = [
            katakana_to_hiragana(form.text) for form in readings_for(match)
        ]
        if wanted in readings:
            comparison.entry_found = True
            return match.entry
    return NO_ENTRY


def add_new_values(comparison: NoteComparison, downstep: int) -> None:
    """Compute the new Pitch Type and SVG, or record the error."""
    mora_count = len(split_morae(comparison.reading))
    try:
        comparison.new_type = str(pitch_type(downstep, mora_count))
        comparison.new_svg = pitch_svg(comparison.reading, downstep)
    except ValueError as error:
        comparison.new_error = str(error)


def add_reference_values(
    comparison: NoteComparison, reference: ModuleType, downstep: int
) -> None:
    """Run the reference on the same input, or record its error."""
    try:
        svg, old_type = reference_output(
            reference, comparison.reading, downstep
        )
    except Exception as error:  # noqa: BLE001 - any failure is reported
        comparison.old_error = f"{type(error).__name__}: {error}"
        return
    comparison.old_svg = normalized_svg(svg)
    comparison.old_type = old_type


def normalized_svg(text: str) -> str:
    """Return SVG text without HTML comments and with spaces collapsed.

    The deck wraps many diagrams in <!-- user_accent_start --> and
    <!-- user_accent_end --> comments, which are not part of the SVG.
    """
    without_comments = HTML_COMMENT.sub("", text)
    return WHITESPACE_RUN.sub(" ", without_comments).strip()


# ---------------------------------------------------------------------
# The report
# ---------------------------------------------------------------------


@dataclass
class Tally:
    """Matches and mismatches of one comparison, with examples."""

    matches: int = 0
    mismatches: int = 0
    examples: list[str] = field(default_factory=list)

    def add(self, same: bool, example: Callable[[], str]) -> None:
        """Count one comparison and keep an example of a mismatch."""
        if same:
            self.matches += 1
            return
        self.mismatches += 1
        if len(self.examples) < EXAMPLE_LIMIT:
            self.examples.append(example())


def describe_svg(svg: str) -> str:
    """Return the kana, the dot heights and the width of an SVG."""
    if not svg:
        return "(empty)"
    kana = "".join(SVG_TEXT.findall(svg))
    heights = "".join(
        "H" if y == HIGH_DOT_Y else "L" for y in SVG_DOT.findall(svg)
    )
    width = SVG_WIDTH.search(svg)
    width_text = width.group(1) if width else "?"
    return f"{kana} {heights} width {width_text}"


def first_difference(new: str, stored: str) -> str:
    """Return where two texts first differ, with some context."""
    position = next(
        (
            index
            for index, (first, second) in enumerate(
                zip(new, stored, strict=False)
            )
            if first != second
        ),
        min(len(new), len(stored)),
    )
    start = max(0, position - CONTEXT_CHARACTERS // 2)
    end = position + CONTEXT_CHARACTERS
    return (
        f"first difference at character {position}: "
        f"new {new[start:end]!r} / stored {stored[start:end]!r}"
    )


def note_label(comparison: NoteComparison) -> str:
    """Return the Expression and Reading of a note for an example."""
    return f"{comparison.expression} 「{comparison.reading}」"


def svg_example(comparison: NoteComparison, other: str) -> str:
    """Return an SVG mismatch example: new value and the other."""
    return (
        f"{note_label(comparison)}\n"
        f"      new:    {describe_svg(comparison.new_svg)}\n"
        f"      stored: {describe_svg(other)}\n"
        f"      {first_difference(comparison.new_svg, other)}"
    )


def report_lines(
    comparisons: Sequence[NoteComparison],
    skipped: dict[str, int],
    has_reference: bool,
) -> list[str]:
    """Return the report as lines."""
    found = [item for item in comparisons if item.result is not None]
    computed = [item for item in found if not item.new_error]
    type_tally = Tally()
    deck_svg_tally = Tally()
    old_svg_tally = Tally()
    old_type_tally = Tally()
    for item in computed:
        type_tally.add(
            item.new_type == item.stored_type,
            lambda item=item: (
                f"{note_label(item)}: new {item.new_type!r}, "
                f"stored {item.stored_type!r} "
                f"(downstep {item.result.downstep})"
            ),
        )
        deck_svg_tally.add(
            item.new_svg == item.stored_svg,
            lambda item=item: svg_example(item, item.stored_svg),
        )
        if has_reference and not item.old_error:
            old_svg_tally.add(
                item.new_svg == item.old_svg,
                lambda item=item: svg_example(item, item.old_svg),
            )
            old_type_tally.add(
                item.new_type == item.old_type,
                lambda item=item: (
                    f"{note_label(item)}: new {item.new_type!r}, "
                    f"reference {item.old_type!r}"
                ),
            )
    fallback = sum(1 for item in found if item.result.used_fallback)
    lines = [
        f"Notes read: {len(comparisons) + sum(skipped.values())}",
    ]
    lines += [
        f"  skipped, note type {name!r}: {count}"
        for name, count in skipped.items()
    ]
    lines += [
        f"Vocab notes compared: {len(comparisons)}",
        f"  entry found with the card's reading: "
        f"{sum(1 for item in comparisons if item.entry_found)}",
        f"Notes with a lookup result: {len(found)} "
        f"(through the fallback: {fallback})",
        f"Notes with no row: {len(comparisons) - len(found)}",
        f"Lookup results the new code rejects: {len(found) - len(computed)}",
    ]
    lines += [
        f"    {note_label(item)}: {item.new_error}"
        for item in found
        if item.new_error
    ][:EXAMPLE_LIMIT]
    lines += tally_lines("Pitch Type against the deck", type_tally)
    lines += tally_lines("SVG against the deck", deck_svg_tally)
    if has_reference:
        old_errors = [item for item in computed if item.old_error]
        lines += tally_lines("SVG against the reference", old_svg_tally)
        lines += tally_lines(
            "Pitch Type against the reference", old_type_tally
        )
        lines.append(f"Reference failures: {len(old_errors)}")
        lines += [
            f"    {note_label(item)}: {item.old_error}"
            for item in old_errors[:EXAMPLE_LIMIT]
        ]
    return lines


def tally_lines(title: str, tally: Tally) -> list[str]:
    """Return the lines of one comparison."""
    lines = [f"{title}: {tally.matches} match, {tally.mismatches} differ"]
    if tally.examples:
        lines.append(f"  first {len(tally.examples)} differences:")
        lines += [f"    {example}" for example in tally.examples]
    return lines


# ---------------------------------------------------------------------
# Running
# ---------------------------------------------------------------------


def parse_arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    """Read the paths of the export, accents.txt and the reference."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("export", type=Path)
    parser.add_argument("accents", type=Path)
    parser.add_argument("old_pitch", nargs="?", type=Path)
    parser.add_argument("--dictionary", type=Path)
    return parser.parse_args(argv)


def vocab_notes(
    notes: Sequence[ExportNote],
) -> tuple[list[ExportNote], dict[str, int]]:
    """Split the notes into vocab notes and counts of the others."""
    vocab = []
    skipped: dict[str, int] = {}
    for note in notes:
        if note.note_type in VOCAB_FIELD_COLUMNS:
            vocab.append(note)
        else:
            skipped[note.note_type] = skipped.get(note.note_type, 0) + 1
    return vocab, skipped


def header_lines(notes: Sequence[ExportNote]) -> list[str]:
    """Return what the export's header says about its columns."""
    if not notes:
        return ["The export has no notes."]
    header = notes[0].header
    return [
        f"Header: notetype column {header.notetype_column}, "
        f"deck column {header.deck_column}, "
        f"tags column {header.tags_column}, "
        f"guid column {header.guid_column}, html {header.html}",
        f"Columns per row: {len(notes[0].columns)}",
    ]


def main(argv: Sequence[str] | None = None) -> int:
    """Run the comparison and print the report."""
    arguments = parse_arguments(argv)
    dictionary_path = (
        arguments.dictionary
        or resolve_data_dir() / DICTIONARIES_FOLDER_NAME / DICTIONARY_FILE_NAME
    )
    try:
        notes = parse_export(read_export(arguments.export))
        check_layout(notes)
        reference = None
        if arguments.old_pitch is not None:
            reference = load_reference(arguments.old_pitch)
        pitch = load_pitch(arguments.accents)
        indexes = build_indexes(load_jmdict(dictionary_path))
    except (SetupError, ExportFormatError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    vocab, skipped = vocab_notes(notes)
    comparisons = [
        compare_note(note, indexes, pitch, reference) for note in vocab
    ]
    lines = header_lines(notes) + report_lines(
        comparisons, skipped, reference is not None
    )
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
