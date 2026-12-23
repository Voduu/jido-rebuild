"""Build one sample .apkg from a real 登る card (design doc 14.3).

The sample is for the slice 5 import check in Anki. The card is 登る,
entry 1352570, sense 1, read のぼる. Every field except the two
sentences and the two sound tags comes from the slice 2 code: the
word is resolved with fixed answers and an empty deck, and
build_card_data makes the card data, as the card-data goldens do.

The Japanese sentence 毎朝、近くの山に登ります。 and its English
translation are written here, with the target in the span of the
prompt (design doc 6.13) recolored for the card's Pitch Type (6.9).
The two saved clips of tests/fixtures/audio/ were made from 登る and
that sentence. They are copied into a temporary folder under their
jido- names (design doc 8), so the sound tags match the files.

The data files are read from the data folder ($JIDO_DATA_DIR, with
./data as the development default), which takes about 10 s and
1.25 GiB. The script calls no Anthropic or Azure function and reads
no API key.

    python scripts/make_sample_apkg.py
    python scripts/make_sample_apkg.py --output data/exports/x.apkg
"""

import argparse
import shutil
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from types import MappingProxyType

from jido.audio.names import (
    clean_sentence,
    expression_audio_name,
    sentence_audio_name,
)
from jido.cards.card_data import CardData, CardSources, build_card_data
from jido.cards.furigana import load_furigana
from jido.cards.kanji import load_kanjidic
from jido.cards.pitch import load_pitch
from jido.export.model import FIELD_NAMES
from jido.export.package import (
    ExportCard,
    ExportError,
    deck_id_for,
    write_package,
)
from jido.lookup.index import build_indexes
from jido.lookup.jmdict import load_jmdict
from jido.resolution.decisions import Decision, DecisionKind, Status
from jido.resolution.driver import Answer, resolve_word
from jido.resolution.duplicates import ExistingNote
from jido.sentences.color import recolor
from jido.settings import DEFAULT_DECK_NAME, resolve_data_dir

# This file is scripts/make_sample_apkg.py: parents[1] is the root.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
AUDIO_FIXTURE_FOLDER = PROJECT_ROOT / "tests" / "fixtures" / "audio"
EXPRESSION_CLIP = AUDIO_FIXTURE_FOLDER / "expression_clip.mp3"
SENTENCE_CLIP = AUDIO_FIXTURE_FOLDER / "sentence_clip.mp3"

DEFAULT_OUTPUT = Path("data") / "exports" / "jido-sample.apkg"

# The data files in the data folder, under the names the card-data
# goldens and the scripts use.
JMDICT_FILE_NAME = "jmdict-eng-3.6.2.json"
FURIGANA_FILE_NAME = "JmdictFurigana.json"
ACCENTS_FILE_NAME = "accents.txt"
KANJIDIC_FILE_NAME = "kanjidic2-en-3.6.2.json"

# The sample card (design doc 14.3, slice 5).
WORD = "登る"
ENTRY_ID = 1352570
READING = "のぼる"
SENSE_NUMBER = 1

# Design doc 9: at most 3 meanings per kanji (kanji_meanings).
MAX_MEANINGS = 3

# The span the prompt asks for, always in the type-0 color; recolor
# sets the color of the card's Pitch Type (design doc 6.9).
SPAN_OPEN = '<span style="color: rgb(177, 156, 217);"><b>'
SPAN_CLOSE = "</b></span>"
JAPANESE_BEFORE, JAPANESE_TARGET, JAPANESE_AFTER = (
    "毎朝、近くの山に",
    "登り",
    "ます。",
)
ENGLISH_BEFORE, ENGLISH_TARGET, ENGLISH_AFTER = (
    "Every morning I ",
    "climb",
    " the mountain near my house.",
)

# How much of the Pitch Accent SVG the printout shows.
SVG_PREVIEW_LENGTH = 60

EXIT_OK = 0
EXIT_ERROR = 1


class SampleError(Exception):
    """The sample card cannot be built."""


class FixedAnswers:
    """A front end that answers the decisions of 登る from constants.

    Any other decision, or a rejected answer, is an error: the
    sample must resolve to entry 1352570, sense 1, read のぼる.
    """

    def answer(self, decision: Decision) -> Answer:
        """Return the fixed answer for the decision's kind."""
        answers = {
            DecisionKind.ENTRY: ENTRY_ID,
            DecisionKind.READING: READING,
            DecisionKind.SENSE: SENSE_NUMBER,
        }
        if decision.kind not in answers:
            raise SampleError(f"unexpected decision: {decision.kind.value}")
        return Answer.choose(decision.kind, answers[decision.kind])

    def rejected(self, reason: str) -> None:
        """Stop: a fixed answer was refused."""
        raise SampleError(f"answer refused: {reason}")


class EmptyDeck:
    """A deck with no notes, so no duplicate is found."""

    def matching(
        self, expression: str, reading: str
    ) -> tuple[ExistingNote, ...]:
        """Return no notes."""
        return ()


def load_sources(data_dir: Path) -> CardSources:
    """Load the four data files from the data folder."""
    dictionary = load_jmdict(data_dir / JMDICT_FILE_NAME)
    return CardSources(
        dictionary=dictionary,
        lookup_indexes=build_indexes(dictionary),
        furigana=load_furigana(data_dir / FURIGANA_FILE_NAME),
        pitch=load_pitch(data_dir / ACCENTS_FILE_NAME),
        kanjidic=load_kanjidic(data_dir / KANJIDIC_FILE_NAME),
        overrides=MappingProxyType({}),
    )


def build_noboru_card(sources: CardSources) -> tuple[str, CardData]:
    """Resolve 登る and return its raw Expression and card data."""
    result = resolve_word(
        WORD, sources.lookup_indexes, FixedAnswers(), EmptyDeck()
    )
    resolved = result.resolved
    if result.status is not Status.RESOLVED or resolved is None:
        raise SampleError(f"{WORD} did not resolve: {result.status}")
    chosen = (resolved.entry_id, resolved.reading, resolved.sense_number)
    if chosen != (ENTRY_ID, READING, SENSE_NUMBER):
        raise SampleError(f"{WORD} resolved to {chosen}")
    card = build_card_data(resolved, sources, MAX_MEANINGS)
    return resolved.user_input, card


def highlighted(before: str, target: str, after: str, pitch: int) -> str:
    """Return the sentence with the target in a colored span."""
    text = before + SPAN_OPEN + target + SPAN_CLOSE + after
    return recolor(text, pitch)


def sample_fields(
    card: CardData, japanese: str, english: str, names: tuple[str, str]
) -> tuple[str, ...]:
    """Return the ten field values in the order of FIELD_NAMES."""
    expression_name, sentence_name = names
    return (
        card.expression,
        card.meaning,
        card.reading_field,
        japanese,
        english,
        card.pitch_accent,
        str(card.pitch_type),
        f"[sound:{expression_name}]",
        f"[sound:{sentence_name}]",
        card.notes,
    )


def print_summary(
    output: Path, deck_name: str, fields: tuple[str, ...]
) -> None:
    """Print the output path, the deck and the ten field values."""
    print(f"Output:    {output}")
    print(f"Deck name: {deck_name}")
    print(f"Deck ID:   {deck_id_for(deck_name)}")
    for name, value in zip(FIELD_NAMES, fields, strict=True):
        if name == "Pitch Accent":
            value = value[:SVG_PREVIEW_LENGTH] + "..."
        print(f"{name}: {value}")


def make_sample(output: Path, deck_name: str) -> None:
    """Build the sample card and write the package to output."""
    raw_expression, card = build_noboru_card(load_sources(resolve_data_dir()))
    japanese = highlighted(
        JAPANESE_BEFORE, JAPANESE_TARGET, JAPANESE_AFTER, card.pitch_type
    )
    english = highlighted(
        ENGLISH_BEFORE, ENGLISH_TARGET, ENGLISH_AFTER, card.pitch_type
    )
    # The expression key uses the raw Expression and the chosen
    # reading; the sentence key uses the cleaned sentence (design
    # doc 8).
    names = (
        expression_audio_name(raw_expression, card.reading),
        sentence_audio_name(clean_sentence(japanese)),
    )
    fields = sample_fields(card, japanese, english, names)
    # A script-level choice: write_package itself creates nothing.
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        expression_copy = Path(folder) / names[0]
        sentence_copy = Path(folder) / names[1]
        shutil.copyfile(EXPRESSION_CLIP, expression_copy)
        shutil.copyfile(SENTENCE_CLIP, sentence_copy)
        export_card = ExportCard(fields, (expression_copy, sentence_copy))
        write_package([export_card], deck_name, output)
    print_summary(output, deck_name, fields)


def parse_arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    """Return the command-line arguments."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"the .apkg to write (default {DEFAULT_OUTPUT})",
    )
    parser.add_argument(
        "--deck-name",
        default=DEFAULT_DECK_NAME,
        help=f"the deck name in the package (default {DEFAULT_DECK_NAME})",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Build the sample package and print what it holds."""
    arguments = parse_arguments(argv)
    try:
        make_sample(arguments.output, arguments.deck_name)
    except (SampleError, ExportError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_ERROR
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
