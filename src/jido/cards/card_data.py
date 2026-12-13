"""The card data of one resolved word (design doc 5.1, 7, 9, 12.3).

build_card_data() runs the card-data steps for a Resolved word in
this order: the entry and the chosen senses, furigana and the
Reading field, pitch, the Notes field and the kanji block. It does
no I/O; the caller loads the data files once and passes them in a
CardSources.

Pitch follows the four-step lookup of design doc 7. When the lookup
finds nothing, the downstep the user entered at the manual prompt
(Resolved.manual_downstep) is used if given; otherwise the pitch is
skipped, which gives Pitch Type 0 and an empty Pitch Accent field.
The manual prompt comes before this point, so a pitch without a
value is one the user skipped, and the log records it with the
skipped mark as "– Pitch accent (no data found, skipped)" (design
doc 12.1). The manual prompt itself is the pitch decision of the
resolver (jido.resolution.resolver), asked when PitchDataCheck
(jido.cards.pitch) finds no row.

The Expression and Meaning fields are Resolved.user_input and
Resolved.meaning HTML-escaped (design doc 5.1): &, < and > are
escaped and quote marks are left as typed, the same rule as the
kanji block. The lookups (furigana, pitch, kanji block) use the raw
typed text, since the data files hold plain text.
"""

import html
from dataclasses import dataclass

from ..kana import reading_to_kana
from ..lookup.index import LookupIndexes
from ..lookup.jmdict import Dictionary, Entry, Sense
from ..resolution.decisions import JsonObject, Resolved
from .furigana import (
    DONE_MARK,
    NOT_APPLICABLE_MARK,
    FuriganaIndex,
    FuriganaStatus,
    StepOutcome,
    lookup_furigana,
    reading_field,
    step_outcome,
)
from .kanji import BLOCK_STYLE, Kanjidic, Overrides, kanji_block
from .notes import labels_for_senses
from .pitch import PitchIndex, PitchMatch, lookup_pitch
from .pitch_diagram import pitch_svg, pitch_type, split_morae

# ---------------------------------------------------------------------
# Data types
# ---------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class CardSources:
    """The loaded data sets the card-data steps read.

    Each is loaded once per run and shared by every card.
    """

    dictionary: Dictionary
    lookup_indexes: LookupIndexes
    furigana: FuriganaIndex
    pitch: PitchIndex
    kanjidic: Kanjidic
    overrides: Overrides


@dataclass(frozen=True, slots=True)
class CardData:
    """The card data of one resolved word.

    The field names follow design doc 5.1 where it has one, and 4.4
    for `pitch_manual`. `reading` is the chosen reading in kana, as
    in Resolved; the Reading field of 5.1 is `reading_field`, which
    holds the bracket format when furigana was found and the plain
    reading otherwise. `reading_kana` is the Reading field turned
    back into plain kana (design doc 6.5).

    `expression` is the Expression field: Resolved.user_input,
    HTML-escaped. `meaning` is the Meaning field: Resolved.meaning,
    HTML-escaped.

    `pitch_accent` is the SVG, or "" when the pitch was skipped, and
    `pitch_type` is 0 to 4 (0 for a skipped pitch). `pitch_source`
    is the written form whose row supplied the downstep, or None
    for a manual or skipped pitch. `furigana_step` and `pitch_step`
    are the marks and wordings of the detailed log (12.3).
    """

    expression: str
    meaning: str
    reading: str
    reading_field: str
    reading_kana: str
    furigana_status: FuriganaStatus
    pitch_accent: str
    pitch_type: int
    pitch_manual: bool
    pitch_source: str | None
    notes: str
    furigana_step: StepOutcome
    pitch_step: StepOutcome

    def to_dict(self) -> JsonObject:
        """Return the card data as a JSON object.

        The furigana status is written as its value ("found", "not
        applicable", and so on), and each log step as an object with
        `mark` and `wording`.
        """
        return {
            "expression": self.expression,
            "meaning": self.meaning,
            "reading": self.reading,
            "reading_field": self.reading_field,
            "reading_kana": self.reading_kana,
            "furigana_status": self.furigana_status.value,
            "pitch_accent": self.pitch_accent,
            "pitch_type": self.pitch_type,
            "pitch_manual": self.pitch_manual,
            "pitch_source": self.pitch_source,
            "notes": self.notes,
            "furigana_step": step_to_dict(self.furigana_step),
            "pitch_step": step_to_dict(self.pitch_step),
        }


def step_to_dict(step: StepOutcome) -> JsonObject:
    """Return a log step as a JSON object."""
    return {"mark": step.mark, "wording": step.wording}


@dataclass(frozen=True, slots=True)
class PitchResult:
    """The pitch fields of a card and their log step."""

    accent: str
    type: int
    manual: bool
    source: str | None
    step: StepOutcome


# ---------------------------------------------------------------------
# Building the card data
# ---------------------------------------------------------------------


def build_card_data(
    resolved: Resolved, sources: CardSources, max_meanings: int
) -> CardData:
    """Return the card data of a resolved word.

    `max_meanings` caps the KANJIDIC2 meanings per kanji; the caller
    passes the `kanji_meanings` setting. Resolved.manual_downstep is
    the downstep the user entered at the manual prompt, used only
    when the pitch lookup finds nothing.

    The reading must be one of the entry's kana texts, spelled
    exactly so; furigana, pitch and the mora count all depend on it.
    A Resolved from the add-on (Resolved.from_dict) has only its
    types checked, so this is where a wrong reading is caught.

    Raises KeyError when the entry id is not in the dictionary, and
    ValueError when the reading is not one of the entry's kana
    texts, when a chosen sense number is not a sense of the entry,
    when a manual downstep is given although the lookup found a row,
    when it does not fit the reading's mora count, or when
    max_meanings is below 1.
    """
    entry = sources.dictionary.entry(str(resolved.entry_id))
    check_reading(entry, resolved.reading)
    senses = chosen_senses(entry.senses, resolved.sense_numbers)
    expression = resolved.user_input
    reading = resolved.reading

    furigana = lookup_furigana(sources.furigana, expression, reading)
    field = reading_field(reading, furigana)

    match = lookup_pitch(
        sources.pitch, entry, expression, reading, sources.lookup_indexes
    )
    pitch = pitch_result(match, reading, resolved.manual_downstep)

    block = kanji_block(
        expression, sources.kanjidic, sources.overrides, max_meanings
    )
    return CardData(
        expression=expression_field(expression),
        meaning=meaning_field(resolved.meaning),
        reading=reading,
        reading_field=field,
        reading_kana=reading_to_kana(field),
        furigana_status=furigana.status,
        pitch_accent=pitch.accent,
        pitch_type=pitch.type,
        pitch_manual=pitch.manual,
        pitch_source=pitch.source,
        notes=notes_field(labels_for_senses(senses), block),
        furigana_step=step_outcome(furigana.status),
        pitch_step=pitch.step,
    )


def check_reading(entry: Entry, reading: str) -> None:
    """Raise ValueError when the reading is not an entry kana text.

    The comparison is exact: a katakana spelling of a hiragana
    reading is another text, and the prompts only offer the entry's
    own kana texts.
    """
    readings = [kana.text for kana in entry.kana]
    if reading not in readings:
        message = (
            f"entry {entry.id} has no reading {reading!r}; "
            f"its readings are {readings}"
        )
        raise ValueError(message)


def chosen_senses(
    senses: tuple[Sense, ...], sense_numbers: tuple[int, ...]
) -> tuple[Sense, ...]:
    """Return the senses whose numbers were chosen, in entry order.

    Raises ValueError when a chosen number is not a sense of the
    entry, since the labels would then silently miss a sense.
    """
    numbers = {sense.number for sense in senses}
    unknown = sorted(set(sense_numbers) - numbers)
    if unknown:
        message = f"the entry has no sense numbered {unknown}"
        raise ValueError(message)
    return tuple(sense for sense in senses if sense.number in sense_numbers)


# ---------------------------------------------------------------------
# Pitch
# ---------------------------------------------------------------------

# The Pitch Type and Pitch Accent of a skipped pitch (design doc 7).
SKIPPED_PITCH_TYPE = 0
SKIPPED_PITCH_ACCENT = ""

# The mark for a step entered by the user (design doc 12.1). The
# other marks are shared with the furigana step.
MANUAL_MARK = "✎"

# Design doc 12.1 gives one mark, –, to a step skipped by the user
# and to a step that does not apply; the furigana step names it for
# the second use.
SKIPPED_MARK = NOT_APPLICABLE_MARK

# Log wordings, the text after the step name (design doc 12.3). A
# row found for the typed form gets a bare "✓ Pitch accent", and a
# pitch with no row and no manual value "– Pitch accent (no data
# found, skipped)": the user saw the manual prompt and skipped it.
FOUND_WORDING = ""
FALLBACK_WORDING = "from {form}"
MANUAL_WORDING = "entered manually"
SKIPPED_WORDING = "no data found, skipped"


def pitch_result(
    match: PitchMatch | None, reading: str, manual_downstep: int | None
) -> PitchResult:
    """Return the pitch fields for a lookup result.

    A row found by the lookup is used; then the manual downstep;
    with neither, the pitch is skipped.
    """
    if match is not None:
        if manual_downstep is not None:
            message = (
                "a manual downstep is only used when the lookup finds "
                f"no row, and a row from {match.source_form} was found"
            )
            raise ValueError(message)
        return PitchResult(
            accent=pitch_svg(reading, match.downstep),
            type=type_of(reading, match.downstep),
            manual=False,
            source=match.source_form,
            step=found_step(match),
        )
    if manual_downstep is not None:
        # type_of validates the downstep before the SVG is drawn.
        return PitchResult(
            type=type_of(reading, manual_downstep),
            accent=pitch_svg(reading, manual_downstep),
            manual=True,
            source=None,
            step=StepOutcome(MANUAL_MARK, MANUAL_WORDING),
        )
    return PitchResult(
        accent=SKIPPED_PITCH_ACCENT,
        type=SKIPPED_PITCH_TYPE,
        manual=False,
        source=None,
        step=StepOutcome(SKIPPED_MARK, SKIPPED_WORDING),
    )


def type_of(reading: str, downstep: int) -> int:
    """Return the Pitch Type of a reading and its downstep.

    Raises ValueError when the downstep does not fit the reading's
    mora count (see pitch_type).
    """
    return pitch_type(downstep, len(split_morae(reading)))


def found_step(match: PitchMatch) -> StepOutcome:
    """Return the log step for a row the lookup found.

    A row from a sibling form names that form, as in
    `✓ Pitch accent (from ごみ箱)`.
    """
    if match.used_fallback:
        return StepOutcome(
            DONE_MARK, FALLBACK_WORDING.format(form=match.source_form)
        )
    return StepOutcome(DONE_MARK, FOUND_WORDING)


# ---------------------------------------------------------------------
# The Expression and Meaning fields
# ---------------------------------------------------------------------


def expression_field(user_input: str) -> str:
    """Return the Expression field for the typed word.

    The typed word comes from outside the program, so it gets the
    same escaping as the Meaning field (design doc 5.1). The field
    shows the characters as typed: an `&amp;` typed by the user is
    escaped once more.
    """
    return html.escape(user_input, quote=False)


def meaning_field(meaning: str) -> str:
    """Return the Meaning field for a resolved meaning.

    The glosses and a meaning the user typed come from outside the
    program, so &, < and > are escaped (design doc 5.1); quote
    marks stay as typed.
    """
    return html.escape(meaning, quote=False)


# ---------------------------------------------------------------------
# The Notes field
# ---------------------------------------------------------------------

# The part-of-speech line sits in its own div, styled like the kanji
# block, so a script can split the two parts of Notes apart.
POS_START = f'<div class="jido-pos" style="{BLOCK_STYLE}">'
POS_END = "</div>"


def notes_field(labels: str, block: str | None) -> str:
    """Return the Notes field: the labels' div, then the kanji block.

    An empty part is left out, so Notes is "" when both are empty.
    The labels are the program's own text and need no escaping; the
    kanji block arrives as finished HTML.
    """
    parts: list[str] = []
    if labels:
        parts.append(POS_START + labels + POS_END)
    if block:
        parts.append(block)
    return "".join(parts)
