"""Tests for assembling a finished card (design doc 5.1, 14.3)."""

import tempfile
from pathlib import Path

import pytest

from jido.cards.assembly import assemble_card
from jido.cards.card_data import CardData
from jido.cards.furigana import FuriganaStatus, StepOutcome
from jido.export.package import write_package

EXPRESSION_AUDIO = Path("audio") / "jido-1111.mp3"
SENTENCE_AUDIO = Path("audio") / "jido-2222.mp3"

# The model writes its spans in the type-0 color (design doc 6.9).
TYPE_0_SPAN = '<span style="color: rgb(177, 156, 217);">'
TYPE_1_SPAN = '<span style="color: rgb(141, 211, 111);">'
JAPANESE = f"山に{TYPE_0_SPAN}登り</span>ます。"
ENGLISH = f"I {TYPE_0_SPAN}climb</span> the mountain."

# Each field value differs, so a swapped field shows. `reading` and
# `reading_kana` are not fields of the card.
NOBORU = CardData(
    expression="登る",
    meaning="to ascend; to go up; to climb",
    reading="のぼる",
    reading_field="登[のぼ]る",
    reading_kana="のぼる",
    furigana_status=FuriganaStatus.FOUND,
    pitch_accent="<svg></svg>",
    pitch_type=1,
    pitch_manual=False,
    pitch_source="登る",
    notes="<div>五段動詞／自動詞</div>",
    furigana_step=StepOutcome("✓", ""),
    pitch_step=StepOutcome("✓", ""),
)


def test_full_card_has_the_ten_fields_and_both_files() -> None:
    card = assemble_card(
        NOBORU,
        japanese=JAPANESE,
        english=ENGLISH,
        expression_audio=EXPRESSION_AUDIO,
        sentence_audio=SENTENCE_AUDIO,
    )
    assert card.fields == (
        "登る",
        "to ascend; to go up; to climb",
        "登[のぼ]る",
        f"山に{TYPE_1_SPAN}登り</span>ます。",
        f"I {TYPE_1_SPAN}climb</span> the mountain.",
        "<svg></svg>",
        "1",
        "[sound:jido-1111.mp3]",
        "[sound:jido-2222.mp3]",
        "<div>五段動詞／自動詞</div>",
    )
    assert card.audio_paths == (EXPRESSION_AUDIO, SENTENCE_AUDIO)


def test_card_without_a_sentence() -> None:
    card = assemble_card(
        NOBORU,
        japanese="",
        english="",
        expression_audio=EXPRESSION_AUDIO,
        sentence_audio=None,
    )
    assert card.fields == (
        "登る",
        "to ascend; to go up; to climb",
        "登[のぼ]る",
        "",
        "",
        "<svg></svg>",
        "1",
        "[sound:jido-1111.mp3]",
        "",
        "<div>五段動詞／自動詞</div>",
    )
    assert card.audio_paths == (EXPRESSION_AUDIO,)


def test_card_whose_expression_audio_failed() -> None:
    card = assemble_card(
        NOBORU,
        japanese=JAPANESE,
        english=ENGLISH,
        expression_audio=None,
        sentence_audio=SENTENCE_AUDIO,
    )
    assert card.fields[7:9] == ("", "[sound:jido-2222.mp3]")
    assert card.audio_paths == (SENTENCE_AUDIO,)


def test_card_without_a_sentence_and_without_audio() -> None:
    card = assemble_card(
        NOBORU,
        japanese="",
        english="",
        expression_audio=None,
        sentence_audio=None,
    )
    assert card.fields == (
        "登る",
        "to ascend; to go up; to climb",
        "登[のぼ]る",
        "",
        "",
        "<svg></svg>",
        "1",
        "",
        "",
        "<div>五段動詞／自動詞</div>",
    )
    assert card.audio_paths == ()


def test_full_card_passes_write_package(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # genanki leaves its temporary collection file behind, so it is
    # sent into tmp_path, as in tests/unit/export/test_package.py.
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    expression_audio = tmp_path / EXPRESSION_AUDIO.name
    sentence_audio = tmp_path / SENTENCE_AUDIO.name
    expression_audio.write_bytes(b"expression")
    sentence_audio.write_bytes(b"sentence")
    card = assemble_card(
        NOBORU,
        japanese=JAPANESE,
        english=ENGLISH,
        expression_audio=expression_audio,
        sentence_audio=sentence_audio,
    )
    output = tmp_path / "out.apkg"
    write_package([card], "Test Deck", output)
    assert output.is_file()
