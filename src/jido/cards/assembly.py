"""Assemble a finished card for the package (design doc 5.1, 14.3).

The caller passes the card data, the two sentences as the model
wrote them, and the audio files that were written. An empty sentence
means the word has no sentence, and None in place of an audio path
means that audio was not made. The span colors are set here, for the
card's Pitch Type (design doc 6.9).
"""

from pathlib import Path

from ..export.package import ExportCard
from ..sentences.color import recolor
from .card_data import CardData


def assemble_card(
    card_data: CardData,
    *,
    japanese: str,
    english: str,
    expression_audio: Path | None,
    sentence_audio: Path | None,
) -> ExportCard:
    """Return the card with its ten fields and its audio files.

    The fields are in the order of FIELD_NAMES in jido.export.model,
    and a field with no value is an empty string. Whether a sentence
    and its audio belong together is not checked: the caller passes
    values that agree.
    """
    fields = (
        card_data.expression,
        card_data.meaning,
        card_data.reading_field,
        recolor(japanese, card_data.pitch_type),
        recolor(english, card_data.pitch_type),
        card_data.pitch_accent,
        str(card_data.pitch_type),
        sound_tag(expression_audio),
        sound_tag(sentence_audio),
        card_data.notes,
    )
    audio_paths = tuple(
        path for path in (expression_audio, sentence_audio) if path is not None
    )
    return ExportCard(fields=fields, audio_paths=audio_paths)


def sound_tag(audio_path: Path | None) -> str:
    """Return Anki's sound tag for the file, or "" without a file.

    The tag holds the file name only, because Anki keeps every media
    file in one folder.
    """
    if audio_path is None:
        return ""
    return f"[sound:{audio_path.name}]"
