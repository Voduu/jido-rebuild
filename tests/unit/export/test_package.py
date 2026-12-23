"""Tests for the .apkg export function."""

import json
import sqlite3
import tempfile
import zipfile
from contextlib import closing
from pathlib import Path

import pytest

from jido.export.package import (
    ExportCard,
    ExportError,
    deck_id_for,
    write_package,
)

# This file is tests/unit/export/test_package.py: parents[2] is tests.
AUDIO_FOLDER = Path(__file__).resolve().parents[2] / "fixtures" / "audio"
EXPRESSION_CLIP = AUDIO_FOLDER / "expression_clip.mp3"
SENTENCE_CLIP = AUDIO_FOLDER / "sentence_clip.mp3"

DEFAULT_DECK_NAME = "日本語\uff1a単語"
# Worked out by hand outside jido (Task 101, step 2).
DEFAULT_DECK_ID = 432561740

MODEL_ID = 1098463829
FIELD_SEPARATOR = "\x1f"
COLLECTION_FILE = "collection.anki2"
MEDIA_LIST_FILE = "media"


@pytest.fixture(autouse=True)
def genanki_temp_files_in_tmp_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Send genanki's temporary collection file into tmp_path.

    write_to_file makes it with tempfile.mkstemp and never deletes
    it (a known limit, design doc 5.3 and 14.3), so each export
    would leave a file in /tmp. mkstemp reads tempfile.gettempdir(),
    which returns tempfile.tempdir when it is set.
    """
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))


def make_fields(
    expression: str = "登る",
    audio: str = "[sound:expression_clip.mp3]",
    sentence_audio: str = "[sound:sentence_clip.mp3]",
) -> tuple[str, ...]:
    # The ten fields in the order of design doc 5.1.
    return (
        expression,
        "to climb; to go up",
        "登[のぼ]る",
        "毎朝、近くの山に登ります。",
        "I climb the nearby mountain every morning.",
        "<svg></svg>",
        "1",
        audio,
        sentence_audio,
        "五段動詞／自動詞",
    )


def both_clips_card(expression: str = "登る") -> ExportCard:
    return ExportCard(
        make_fields(expression), (EXPRESSION_CLIP, SENTENCE_CLIP)
    )


def read_media_list(apkg: Path) -> dict[str, str]:
    with zipfile.ZipFile(apkg) as package:
        return json.loads(package.read(MEDIA_LIST_FILE))


def open_collection(apkg: Path, folder: Path) -> sqlite3.Connection:
    collection = folder / COLLECTION_FILE
    with zipfile.ZipFile(apkg) as package:
        collection.write_bytes(package.read(COLLECTION_FILE))
    return sqlite3.connect(collection)


# ---------------------------------------------------------------------
# Deck ID
# ---------------------------------------------------------------------


def test_deck_id_of_the_default_deck_name() -> None:
    # The colon is the full-width colon U+FF1A.
    assert deck_id_for(DEFAULT_DECK_NAME) == DEFAULT_DECK_ID


@pytest.mark.parametrize(
    "deck_name", [DEFAULT_DECK_NAME, "Test Deck"], ids=["default", "other"]
)
def test_deck_id_is_below_2_to_the_31(deck_name: str) -> None:
    assert 0 <= deck_id_for(deck_name) < 2**31


# ---------------------------------------------------------------------
# Written packages
# ---------------------------------------------------------------------


def test_one_card_with_both_audio_files(tmp_path: Path) -> None:
    output = tmp_path / "out.apkg"
    card = both_clips_card()
    write_package([card], DEFAULT_DECK_NAME, output)

    with zipfile.ZipFile(output) as package:
        names = package.namelist()
    assert COLLECTION_FILE in names
    assert sorted(read_media_list(output).values()) == [
        "expression_clip.mp3",
        "sentence_clip.mp3",
    ]
    # The media files are stored under their index in the media list.
    assert sorted(names) == sorted(
        [COLLECTION_FILE, MEDIA_LIST_FILE, *read_media_list(output)]
    )

    with closing(open_collection(output, tmp_path)) as collection:
        notes = collection.execute("SELECT mid, flds FROM notes").fetchall()
        models_json, decks_json = collection.execute(
            "SELECT models, decks FROM col"
        ).fetchone()
    assert len(notes) == 1
    model_id, stored_fields = notes[0]
    assert stored_fields.split(FIELD_SEPARATOR) == list(card.fields)
    assert model_id == MODEL_ID
    assert str(MODEL_ID) in json.loads(models_json)
    decks = json.loads(decks_json)
    assert decks[str(DEFAULT_DECK_ID)]["name"] == DEFAULT_DECK_NAME


def test_shared_audio_path_is_listed_once(tmp_path: Path) -> None:
    # Two senses of one word share the expression audio.
    output = tmp_path / "out.apkg"
    first = both_clips_card()
    second = ExportCard(make_fields(sentence_audio=""), (EXPRESSION_CLIP,))
    write_package([first, second], DEFAULT_DECK_NAME, output)
    media_names = list(read_media_list(output).values())
    assert media_names.count("expression_clip.mp3") == 1
    assert sorted(media_names) == [
        "expression_clip.mp3",
        "sentence_clip.mp3",
    ]


def test_card_with_failed_audio_exports(tmp_path: Path) -> None:
    # Design doc 14.3: empty sound fields and no paths, like any card.
    output = tmp_path / "out.apkg"
    card = ExportCard(make_fields(audio="", sentence_audio=""), ())
    write_package([card], DEFAULT_DECK_NAME, output)
    assert output.is_file()
    assert read_media_list(output) == {}


# ---------------------------------------------------------------------
# Checks before writing
# ---------------------------------------------------------------------


def test_missing_audio_path_is_rejected(tmp_path: Path) -> None:
    output = tmp_path / "out.apkg"
    missing = tmp_path / "jido-missing.mp3"
    good = both_clips_card("上る")
    bad = ExportCard(make_fields(), (EXPRESSION_CLIP, missing))
    with pytest.raises(ExportError) as raised:
        write_package([good, bad], DEFAULT_DECK_NAME, output)
    message = str(raised.value)
    assert message.startswith("card 2 (登る): ")
    assert str(missing) in message
    assert not output.exists()


@pytest.mark.parametrize(
    ("audio", "sentence_audio", "field_name"),
    [
        (
            "[sound:jido-other.mp3]",
            "[sound:sentence_clip.mp3]",
            "Audio",
        ),
        (
            "[sound:expression_clip.mp3]",
            "[sound:jido-other.mp3]",
            "Sentence Audio",
        ),
    ],
    ids=["audio", "sentence-audio"],
)
def test_sound_tag_without_a_matching_path_is_rejected(
    tmp_path: Path, audio: str, sentence_audio: str, field_name: str
) -> None:
    output = tmp_path / "out.apkg"
    good = both_clips_card("上る")
    bad = ExportCard(
        make_fields(audio=audio, sentence_audio=sentence_audio),
        (EXPRESSION_CLIP, SENTENCE_CLIP),
    )
    with pytest.raises(ExportError) as raised:
        write_package([good, bad], DEFAULT_DECK_NAME, output)
    message = str(raised.value)
    assert message.startswith("card 2 (登る): ")
    assert f"[sound:jido-other.mp3] in {field_name} " in message
    assert not output.exists()


def test_card_with_nine_fields_is_rejected(tmp_path: Path) -> None:
    output = tmp_path / "out.apkg"
    card = ExportCard(make_fields()[:9], (EXPRESSION_CLIP, SENTENCE_CLIP))
    with pytest.raises(ExportError, match="card 1: has 9 fields"):
        write_package([card], DEFAULT_DECK_NAME, output)
    assert not output.exists()


def test_missing_output_folder_raises_genankis_error(
    tmp_path: Path,
) -> None:
    # The export does not create the output folder (design doc 14.3).
    folder = tmp_path / "exports"
    with pytest.raises(FileNotFoundError):
        write_package(
            [both_clips_card()], DEFAULT_DECK_NAME, folder / "out.apkg"
        )
    assert not folder.exists()
