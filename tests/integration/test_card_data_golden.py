"""Golden card data on the real data files (design doc 14.1, 14.3).

Each golden resolves the typed word through the resolver with a
scripted front end and an empty deck, then builds its card data
with max_meanings 3. The expected values are the accepted values of
the Task 21 table, written out here, not copied from the code.

The real-data goldens load the full JMdict, JmdictFurigana,
accents.txt and KANJIDIC2 from $JIDO_DATA_DIR/dictionaries/ (the data
folder at the repository root by default), which takes about 10 s
and 1.25 GiB. They are marked `full_dictionary`, so a plain `pytest`
leaves them out; run them by hand:

    pytest -m full_dictionary tests/integration/test_card_data_golden.py

and they are skipped when a file is missing.

The two label-line cases (開く sense 1 and 勉強 sense 4, one sense
whose codes give three labels) resolve on the pinned extract and
run in every pytest run, CI included. Their kanji block needs only
KANJIDIC2, which loads in a fraction of a second, so that part runs
without the marker and is skipped when the file is missing (as in
CI).
"""

import os
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

import pytest
from support.scripted_front_end import ScriptedFrontEnd
from support.stub_deck_mirror import EMPTY_DECK

from jido.cards.card_data import CardData, CardSources, build_card_data
from jido.cards.furigana import (
    FuriganaIndex,
    FuriganaStatus,
    StepOutcome,
    load_furigana,
)
from jido.cards.kanji import Kanjidic, load_kanjidic
from jido.cards.pitch import PitchDataCheck, PitchIndex, load_pitch
from jido.cards.pitch_diagram import pitch_svg
from jido.lookup.index import LookupIndexes, build_indexes
from jido.lookup.jmdict import Dictionary, load_jmdict
from jido.resolution.decisions import (
    DecisionKind,
    PitchOption,
    Resolved,
    Status,
)
from jido.resolution.driver import Answer, resolve_word

DATA_DIR_VARIABLE = "JIDO_DATA_DIR"
# This file is tests/integration/, two folders below the root.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
DICTIONARIES_FOLDER_NAME = "dictionaries"
JMDICT_FILE_NAME = "jmdict.json"
FURIGANA_FILE_NAME = "furigana.json"
ACCENTS_FILE_NAME = "accents.txt"
KANJIDIC_FILE_NAME = "kanjidic2.json"

# Design doc 9: at most 3 meanings per kanji (kanji_meanings).
MAX_MEANINGS = 3

# The opening tags of the two Notes parts, written out here so a
# change in the code fails these tests.
POS_OPEN = '<div class="jido-pos" style="margin-bottom:0.6em">'
KANJI_OPEN = '<div class="jido-kanji" style="margin-bottom:0.6em">'
DIV_END = "</div>"

# The log steps (design doc 12.1 and 12.3).
DONE = StepOutcome("✓", "")
NOT_APPLICABLE = StepOutcome("–", "not applicable")
NO_DATA = StepOutcome("✗", "no data found")
PITCH_SKIPPED = StepOutcome("–", "no data found, skipped")

ENTRY = DecisionKind.ENTRY
READING = DecisionKind.READING
SENSE = DecisionKind.SENSE

# The Pitch Accent fields of ゴミ箱 and 青春, checked in Anki.
GOMIBAKO_SVG = (
    '<svg class="pitch" width="172px" height="75px" '
    'viewBox="0 0 172 75">'
    '<text x="5" y="67.5" style="font-size:20px;font-family:sans-serif;'
    'fill:#000;">ご</text>'
    '<text x="40" y="67.5" style="font-size:20px;font-family:sans-serif;'
    'fill:#000;">み</text>'
    '<text x="75" y="67.5" style="font-size:20px;font-family:sans-serif;'
    'fill:#000;">ば</text>'
    '<text x="110" y="67.5" style="font-size:20px;font-family:sans-serif;'
    'fill:#000;">こ</text>'
    '<path d="m 16,30 35,-25" style="fill:none;stroke:#000;'
    'stroke-width:1.5;"></path>'
    '<path d="m 51,5 35,0" style="fill:none;stroke:#000;'
    'stroke-width:1.5;"></path>'
    '<path d="m 86,5 35,0" style="fill:none;stroke:#000;'
    'stroke-width:1.5;"></path>'
    '<path d="m 121,5 35,0" style="fill:none;stroke:#000;'
    'stroke-width:1.5;"></path>'
    '<circle r="5" cx="16" cy="30" style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="51" cy="5" style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="86" cy="5" style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="121" cy="5" style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="156" cy="5" style="opacity:1;fill:#000;"></circle>'
    '<circle r="3.25" cx="156" cy="5" style="opacity:1;fill:#fff;">'
    "</circle></svg>"
)
SEISHUN_SVG = (
    '<svg class="pitch" width="172px" height="75px" '
    'viewBox="0 0 172 75">'
    '<text x="5" y="67.5" style="font-size:20px;font-family:sans-serif;'
    'fill:#000;">せ</text>'
    '<text x="40" y="67.5" style="font-size:20px;font-family:sans-serif;'
    'fill:#000;">い</text>'
    '<text x="70" y="67.5" style="font-size:20px;font-family:sans-serif;'
    'fill:#000;">し</text>'
    '<text x="87" y="67.5" style="font-size:14px;font-family:sans-serif;'
    'fill:#000;">ゅ</text>'
    '<text x="110" y="67.5" style="font-size:20px;font-family:sans-serif;'
    'fill:#000;">ん</text>'
    '<path d="m 16,30 35,-25" style="fill:none;stroke:#000;'
    'stroke-width:1.5;"></path>'
    '<path d="m 51,5 35,0" style="fill:none;stroke:#000;'
    'stroke-width:1.5;"></path>'
    '<path d="m 86,5 35,0" style="fill:none;stroke:#000;'
    'stroke-width:1.5;"></path>'
    '<path d="m 121,5 35,0" style="fill:none;stroke:#000;'
    'stroke-width:1.5;"></path>'
    '<circle r="5" cx="16" cy="30" style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="51" cy="5" style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="86" cy="5" style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="121" cy="5" style="opacity:1;fill:#000;"></circle>'
    '<circle r="5" cx="156" cy="5" style="opacity:1;fill:#000;"></circle>'
    '<circle r="3.25" cx="156" cy="5" style="opacity:1;fill:#fff;">'
    "</circle></svg>"
)


# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------


def data_file(name: str) -> Path:
    """Return the path of a data file, or skip when it is missing."""
    data_dir = Path(os.environ.get(DATA_DIR_VARIABLE, DEFAULT_DATA_DIR))
    path = data_dir / DICTIONARIES_FOLDER_NAME / name
    if not path.is_file():
        pytest.skip(
            f"{name} is not at {path} "
            f"(set {DATA_DIR_VARIABLE} to the folder that holds dictionaries/)"
        )
    return path


def resolve_scripted(
    word: str, indexes: LookupIndexes, answers: Sequence[Answer]
) -> Resolved:
    """Resolve a word with the scripted answers, all of them used."""
    front_end = ScriptedFrontEnd(list(answers))
    result = resolve_word(word, indexes, front_end, EMPTY_DECK)
    assert result.status is Status.RESOLVED
    assert result.resolved is not None
    assert front_end.unused == []
    return result.resolved


def notes(labels: str, kanji_lines: Sequence[str]) -> str:
    """Return the expected Notes field from its parts.

    `kanji_lines` are the plain lines `漢: meaning, meaning`; the
    kanji is bolded here as the block writes it.
    """
    field = ""
    if labels:
        field += POS_OPEN + labels + DIV_END
    if kanji_lines:
        bold = []
        for line in kanji_lines:
            kanji, meanings = line.split(": ", 1)
            bold.append(f"<b>{kanji}</b>: {meanings}")
        field += KANJI_OPEN + "<br>".join(bold) + DIV_END
    return field


def empty_sources(
    dictionary: Dictionary, indexes: LookupIndexes
) -> CardSources:
    """Return sources with no furigana, pitch or kanji data."""
    return CardSources(
        dictionary=dictionary,
        lookup_indexes=indexes,
        furigana=FuriganaIndex(MappingProxyType({}), 0, ()),
        pitch=PitchIndex(MappingProxyType({}), 0),
        kanjidic=Kanjidic(MappingProxyType({}), "0", None, 0),
        overrides=MappingProxyType({}),
    )


# ---------------------------------------------------------------------
# The golden table
# ---------------------------------------------------------------------


@dataclass(frozen=True)
class Golden:
    """One accepted row of the Task 21 table.

    `downstep` is None for a pitch with no row. `pitch_step` is the
    expected log step of the pitch.
    """

    word: str
    answers: tuple[Answer, ...]
    reading: str
    reading_field: str
    reading_kana: str
    furigana: FuriganaStatus
    furigana_step: StepOutcome
    downstep: int | None
    pitch_source: str | None
    pitch_step: StepOutcome
    pitch_type: int
    labels: str
    kanji_lines: tuple[str, ...]
    meaning: str


def from_form(form: str) -> StepOutcome:
    """Return the pitch step of a row taken from a sibling form."""
    return StepOutcome("✓", f"from {form}")


GOLDENS = [
    Golden(
        word="ゴミ箱",
        answers=(),
        reading="ごみばこ",
        reading_field="ゴミ 箱[ばこ]",
        # The plain kana keeps the script as written in the furigana
        # row (ゴミ), and the known-word sync compares in hiragana
        # (slice 7).
        reading_kana="ゴミばこ",
        furigana=FuriganaStatus.FOUND,
        furigana_step=DONE,
        downstep=0,
        pitch_source="ごみ箱",
        pitch_step=from_form("ごみ箱"),
        pitch_type=1,
        labels="",
        kanji_lines=("箱: box, chest, case",),
        meaning="trash can; garbage can; rubbish bin; dustbin",
    ),
    Golden(
        word="ルート",
        answers=(
            Answer.choose(ENTRY, 1143680),
            Answer.choose(SENSE, 1),
        ),
        reading="ルート",
        reading_field="ルート",
        reading_kana="ルート",
        furigana=FuriganaStatus.NOT_APPLICABLE,
        furigana_step=NOT_APPLICABLE,
        downstep=1,
        pitch_source="ルート",
        pitch_step=DONE,
        pitch_type=2,
        labels="",
        kanji_lines=(),
        meaning="route; path",
    ),
    Golden(
        word="おいしい",
        answers=(Answer.choose(SENSE, 1),),
        reading="おいしい",
        reading_field="おいしい",
        reading_kana="おいしい",
        furigana=FuriganaStatus.NOT_APPLICABLE,
        furigana_step=NOT_APPLICABLE,
        downstep=0,
        pitch_source="美味しい",
        pitch_step=from_form("美味しい"),
        pitch_type=1,
        labels="い形容詞",
        kanji_lines=(),
        meaning="good(-tasting); nice; delicious; tasty",
    ),
    Golden(
        word="青春",
        answers=(),
        reading="せいしゅん",
        reading_field="青[せい]春[しゅん]",
        reading_kana="せいしゅん",
        furigana=FuriganaStatus.FOUND,
        furigana_step=DONE,
        downstep=0,
        pitch_source="青春",
        pitch_step=DONE,
        pitch_type=1,
        labels="",
        kanji_lines=("青: blue, green", "春: springtime, spring (season)"),
        meaning="youth; adolescence; springtime of life",
    ),
    Golden(
        word="食べる",
        answers=(Answer.choose(SENSE, 1),),
        reading="たべる",
        reading_field="食[た]べる",
        reading_kana="たべる",
        furigana=FuriganaStatus.FOUND,
        furigana_step=DONE,
        downstep=2,
        pitch_source="食べる",
        pitch_step=DONE,
        pitch_type=3,
        labels="一段動詞／他動詞",
        kanji_lines=("食: eat, food",),
        meaning="to eat",
    ),
    Golden(
        word="数える",
        answers=(Answer.choose(SENSE, 1),),
        reading="かぞえる",
        reading_field="数[かぞ]える",
        reading_kana="かぞえる",
        furigana=FuriganaStatus.FOUND,
        furigana_step=DONE,
        downstep=3,
        pitch_source="数える",
        pitch_step=DONE,
        pitch_type=3,
        labels="一段動詞／他動詞",
        kanji_lines=("数: number, strength, fate",),
        meaning="to count; to enumerate",
    ),
    Golden(
        word="開く",
        answers=(
            Answer.choose(ENTRY, 1202440),
            Answer.choose(SENSE, 1),
        ),
        reading="ひらく",
        reading_field="開[ひら]く",
        reading_kana="ひらく",
        furigana=FuriganaStatus.FOUND,
        furigana_step=DONE,
        downstep=2,
        pitch_source="開く",
        pitch_step=DONE,
        pitch_type=3,
        labels="五段動詞／他動詞／自動詞",
        kanji_lines=("開: open, unfold, unseal",),
        meaning="to open; to undo; to unseal; to unpack",
    ),
    Golden(
        word="開く",
        answers=(
            Answer.choose(ENTRY, 1586270),
            Answer.choose(SENSE, 1),
        ),
        reading="あく",
        reading_field="開[あ]く",
        reading_kana="あく",
        furigana=FuriganaStatus.FOUND,
        furigana_step=DONE,
        downstep=0,
        pitch_source="開く",
        pitch_step=DONE,
        pitch_type=1,
        labels="五段動詞／自動詞",
        kanji_lines=("開: open, unfold, unseal",),
        meaning="to open (e.g. doors)",
    ),
    Golden(
        word="これ",
        answers=(
            Answer.choose(ENTRY, 1628530),
            Answer.choose(SENSE, 1),
        ),
        reading="これ",
        reading_field="これ",
        reading_kana="これ",
        furigana=FuriganaStatus.NOT_APPLICABLE,
        furigana_step=NOT_APPLICABLE,
        downstep=0,
        pitch_source="此れ",
        pitch_step=from_form("此れ"),
        pitch_type=1,
        labels="",
        kanji_lines=(),
        meaning="this; this one",
    ),
    Golden(
        word="これ",
        answers=(Answer.choose(ENTRY, 2216120),),
        reading="これ",
        reading_field="これ",
        reading_kana="これ",
        furigana=FuriganaStatus.NOT_APPLICABLE,
        furigana_step=NOT_APPLICABLE,
        downstep=1,
        pitch_source="これ",
        pitch_step=DONE,
        pitch_type=2,
        labels="",
        kanji_lines=(),
        meaning="hey; oi; come on; look; listen",
    ),
    Golden(
        word="遇う",
        # The あしらう entry; the あう entry (1198180) is listed first.
        answers=(
            Answer.choose(ENTRY, 1000300),
            Answer.choose(SENSE, 1),
        ),
        reading="あしらう",
        reading_field="遇[あしら]う",
        reading_kana="あしらう",
        furigana=FuriganaStatus.FOUND,
        furigana_step=DONE,
        downstep=3,
        pitch_source="あしらう",
        pitch_step=from_form("あしらう"),
        pitch_type=3,
        labels="五段動詞／他動詞",
        kanji_lines=("遇: meet, encounter, interview",),
        meaning="to treat; to handle; to deal with",
    ),
    Golden(
        word="麦酒",
        answers=(Answer.choose(READING, "ビール"),),
        reading="ビール",
        reading_field="麦酒[ビール]",
        reading_kana="ビール",
        furigana=FuriganaStatus.FOUND,
        furigana_step=DONE,
        downstep=None,
        pitch_source=None,
        pitch_step=PITCH_SKIPPED,
        pitch_type=0,
        labels="",
        kanji_lines=("麦: barley, wheat", "酒: sake, alcohol"),
        meaning="beer",
    ),
    Golden(
        word="可愛がる",
        answers=(Answer.choose(SENSE, 1),),
        reading="かわいがる",
        reading_field="かわいがる",
        reading_kana="かわいがる",
        furigana=FuriganaStatus.NO_DATA,
        furigana_step=NO_DATA,
        downstep=4,
        pitch_source="可愛がる",
        pitch_step=DONE,
        pitch_type=3,
        labels="五段動詞／他動詞",
        kanji_lines=(
            "可: can, passable, approval",
            "愛: love, affection, favourite",
        ),
        meaning=(
            "to be affectionate to; to treat tenderly; to dote on; "
            "to show one's love (for); to cherish"
        ),
    ),
]

GOLDEN_IDS = [
    "gomibako",
    "ruuto",
    "oishii",
    "seishun",
    "taberu",
    "kazoeru",
    "hiraku",
    "aku",
    "kore-pronoun",
    "kore-interjection",
    "ashirau",
    "biiru",
    "kawaigaru",
]


# ---------------------------------------------------------------------
# Real-data fixtures (full_dictionary)
# ---------------------------------------------------------------------


@pytest.fixture(scope="module")
def real_sources() -> CardSources:
    dictionary = load_jmdict(data_file(JMDICT_FILE_NAME))
    return CardSources(
        dictionary=dictionary,
        lookup_indexes=build_indexes(dictionary),
        furigana=load_furigana(data_file(FURIGANA_FILE_NAME)),
        pitch=load_pitch(data_file(ACCENTS_FILE_NAME)),
        kanjidic=load_kanjidic(data_file(KANJIDIC_FILE_NAME)),
        overrides=MappingProxyType({}),
    )


@pytest.fixture(scope="module")
def real_cards(real_sources: CardSources) -> dict[str, CardData]:
    # Built once, so each pinned value is its own test.
    cards = {}
    for golden_id, golden in zip(GOLDEN_IDS, GOLDENS, strict=True):
        resolved = resolve_scripted(
            golden.word, real_sources.lookup_indexes, golden.answers
        )
        cards[golden_id] = build_card_data(
            resolved, real_sources, MAX_MEANINGS
        )
    return cards


def golden_cases() -> list[object]:
    return [
        pytest.param(golden_id, golden, id=golden_id)
        for golden_id, golden in zip(GOLDEN_IDS, GOLDENS, strict=True)
    ]


# ---------------------------------------------------------------------
# Real-data goldens
# ---------------------------------------------------------------------


@pytest.mark.full_dictionary
@pytest.mark.parametrize(("golden_id", "golden"), golden_cases())
def test_expression_is_the_typed_word(
    real_cards: dict[str, CardData], golden_id: str, golden: Golden
) -> None:
    assert real_cards[golden_id].expression == golden.word


@pytest.mark.full_dictionary
@pytest.mark.parametrize(("golden_id", "golden"), golden_cases())
def test_reading(
    real_cards: dict[str, CardData], golden_id: str, golden: Golden
) -> None:
    assert real_cards[golden_id].reading == golden.reading


@pytest.mark.full_dictionary
@pytest.mark.parametrize(("golden_id", "golden"), golden_cases())
def test_reading_field(
    real_cards: dict[str, CardData], golden_id: str, golden: Golden
) -> None:
    assert real_cards[golden_id].reading_field == golden.reading_field


@pytest.mark.full_dictionary
@pytest.mark.parametrize(("golden_id", "golden"), golden_cases())
def test_reading_kana(
    real_cards: dict[str, CardData], golden_id: str, golden: Golden
) -> None:
    assert real_cards[golden_id].reading_kana == golden.reading_kana


@pytest.mark.full_dictionary
@pytest.mark.parametrize(("golden_id", "golden"), golden_cases())
def test_furigana_status_and_step(
    real_cards: dict[str, CardData], golden_id: str, golden: Golden
) -> None:
    card = real_cards[golden_id]
    assert card.furigana_status is golden.furigana
    assert card.furigana_step == golden.furigana_step


@pytest.mark.full_dictionary
@pytest.mark.parametrize(("golden_id", "golden"), golden_cases())
def test_pitch_source_and_step(
    real_cards: dict[str, CardData], golden_id: str, golden: Golden
) -> None:
    card = real_cards[golden_id]
    assert card.pitch_source == golden.pitch_source
    assert card.pitch_step == golden.pitch_step
    assert card.pitch_manual is False


@pytest.mark.full_dictionary
@pytest.mark.parametrize(("golden_id", "golden"), golden_cases())
def test_pitch_type(
    real_cards: dict[str, CardData], golden_id: str, golden: Golden
) -> None:
    assert real_cards[golden_id].pitch_type == golden.pitch_type


@pytest.mark.full_dictionary
@pytest.mark.parametrize(("golden_id", "golden"), golden_cases())
def test_pitch_accent_matches_the_downstep(
    real_cards: dict[str, CardData], golden_id: str, golden: Golden
) -> None:
    card = real_cards[golden_id]
    if golden.downstep is None:
        assert card.pitch_accent == ""
    else:
        assert card.pitch_accent == pitch_svg(golden.reading, golden.downstep)


@pytest.mark.full_dictionary
@pytest.mark.parametrize(("golden_id", "golden"), golden_cases())
def test_notes(
    real_cards: dict[str, CardData], golden_id: str, golden: Golden
) -> None:
    expected = notes(golden.labels, golden.kanji_lines)
    assert real_cards[golden_id].notes == expected


@pytest.mark.full_dictionary
@pytest.mark.parametrize(("golden_id", "golden"), golden_cases())
def test_meaning(
    real_cards: dict[str, CardData], golden_id: str, golden: Golden
) -> None:
    assert real_cards[golden_id].meaning == golden.meaning


@pytest.mark.full_dictionary
def test_gomibako_pitch_accent_text(real_cards: dict[str, CardData]) -> None:
    assert real_cards["gomibako"].pitch_accent == GOMIBAKO_SVG


@pytest.mark.full_dictionary
def test_seishun_pitch_accent_text(real_cards: dict[str, CardData]) -> None:
    assert real_cards["seishun"].pitch_accent == SEISHUN_SVG


@pytest.mark.full_dictionary
def test_route_notes_are_empty(real_cards: dict[str, CardData]) -> None:
    assert real_cards["ruuto"].notes == ""


@pytest.mark.full_dictionary
def test_seishun_notes_hold_the_block_only(
    real_cards: dict[str, CardData],
) -> None:
    card = real_cards["seishun"]
    assert POS_OPEN not in card.notes
    assert card.notes.startswith(KANJI_OPEN)


@pytest.mark.full_dictionary
def test_biiru_pitch_is_empty_with_type_zero(
    real_cards: dict[str, CardData],
) -> None:
    card = real_cards["biiru"]
    assert card.pitch_accent == ""
    assert card.pitch_type == 0
    assert card.pitch_step == StepOutcome("–", "no data found, skipped")


# ---------------------------------------------------------------------
# The pitch decision on the real data (full_dictionary)
# ---------------------------------------------------------------------

# 麦酒 read ビール finds no row after all four steps (design doc 7),
# and ビール has three morae.
BEER_PITCH_OPTION = PitchOption("麦酒", "ビール", 3)


def real_pitch_check(sources: CardSources) -> PitchDataCheck:
    return PitchDataCheck(
        sources.pitch, sources.dictionary, sources.lookup_indexes
    )


def resolve_beer_with_pitch(
    sources: CardSources, pitch_answer: Answer
) -> tuple[Resolved, ScriptedFrontEnd]:
    front_end = ScriptedFrontEnd(
        [Answer.choose(READING, "ビール"), pitch_answer]
    )
    result = resolve_word(
        "麦酒",
        sources.lookup_indexes,
        front_end,
        EMPTY_DECK,
        pitch_check=real_pitch_check(sources),
    )
    assert front_end.unused == []
    assert result.status is Status.RESOLVED
    assert result.resolved is not None
    return result.resolved, front_end


@pytest.mark.full_dictionary
def test_biiru_raises_the_pitch_decision(real_sources: CardSources) -> None:
    _, front_end = resolve_beer_with_pitch(
        real_sources, Answer.choose(DecisionKind.PITCH, 0)
    )
    assert [decision.kind for decision in front_end.asked] == [
        READING,
        DecisionKind.PITCH,
    ]
    decision = front_end.asked[-1]
    assert decision.options == (BEER_PITCH_OPTION,)
    assert decision.to_dict()["options"] == [
        {"typed_form": "麦酒", "reading": "ビール", "max_downstep": 3}
    ]


@pytest.mark.full_dictionary
def test_biiru_answer_zero_is_heiban_entered_manually(
    real_sources: CardSources,
) -> None:
    resolved, _ = resolve_beer_with_pitch(
        real_sources, Answer.choose(DecisionKind.PITCH, 0)
    )
    assert resolved.manual_downstep == 0
    card = build_card_data(resolved, real_sources, MAX_MEANINGS)
    assert card.pitch_type == 1
    assert card.pitch_accent == pitch_svg("ビール", 0)
    assert card.pitch_step == StepOutcome("✎", "entered manually")
    assert card.pitch_manual is True
    assert card.pitch_source is None


@pytest.mark.full_dictionary
def test_biiru_skip_gives_type_zero_and_an_empty_accent(
    real_sources: CardSources,
) -> None:
    resolved, _ = resolve_beer_with_pitch(real_sources, Answer.skip())
    assert resolved.manual_downstep is None
    card = build_card_data(resolved, real_sources, MAX_MEANINGS)
    assert card.pitch_type == 0
    assert card.pitch_accent == ""
    assert card.pitch_step == StepOutcome("–", "no data found, skipped")
    assert card.pitch_manual is False


@pytest.mark.full_dictionary
def test_found_rows_raise_no_pitch_decision(
    real_sources: CardSources,
) -> None:
    # Every golden whose pitch came from a row resolves with the
    # same answers when the pitch check is given: no extra prompt.
    check = real_pitch_check(real_sources)
    for golden in GOLDENS:
        if golden.downstep is None:
            continue
        front_end = ScriptedFrontEnd(list(golden.answers))
        result = resolve_word(
            golden.word,
            real_sources.lookup_indexes,
            front_end,
            EMPTY_DECK,
            pitch_check=check,
        )
        assert result.status is Status.RESOLVED, golden.word
        assert DecisionKind.PITCH not in [
            decision.kind for decision in front_end.asked
        ], golden.word


def test_golden_ids_match_the_table() -> None:
    assert len(GOLDEN_IDS) == len(GOLDENS)
    assert len(set(GOLDEN_IDS)) == len(GOLDEN_IDS)


# ---------------------------------------------------------------------
# One sense with several labels, on the pinned extract (run in CI)
# ---------------------------------------------------------------------

# 開く sense 1 is v5k, vi and vt; 勉強 sense 4 is n, vs, vt and vi.
HIRAKU_SENSE = 1
BENKYOU_SENSE = 4
HIRAKU_ANSWERS = (
    Answer.choose(ENTRY, 1202440),
    Answer.choose(SENSE, HIRAKU_SENSE),
)
BENKYOU_ANSWERS = (Answer.choose(SENSE, BENKYOU_SENSE),)

HIRAKU_LABELS = "五段動詞／他動詞／自動詞"
BENKYOU_LABELS = "する動詞／他動詞／自動詞"
HIRAKU_KANJI_LINES = ("開: open, unfold, unseal",)
BENKYOU_KANJI_LINES = ("勉: exertion, endeavour, encourage", "強: strong")


@pytest.fixture(scope="module")
def real_kanjidic() -> Kanjidic:
    return load_kanjidic(data_file(KANJIDIC_FILE_NAME))


def extract_card(
    word: str,
    answers: Sequence[Answer],
    dictionary: Dictionary,
    indexes: LookupIndexes,
    kanjidic: Kanjidic | None = None,
) -> CardData:
    resolved = resolve_scripted(word, indexes, answers)
    sources = empty_sources(dictionary, indexes)
    if kanjidic is not None:
        sources = CardSources(
            dictionary=dictionary,
            lookup_indexes=indexes,
            furigana=sources.furigana,
            pitch=sources.pitch,
            kanjidic=kanjidic,
            overrides=sources.overrides,
        )
    return build_card_data(resolved, sources, MAX_MEANINGS)


def test_hiraku_sense_one_resolve(
    jmdict_extract_indexes: LookupIndexes,
) -> None:
    resolved = resolve_scripted("開く", jmdict_extract_indexes, HIRAKU_ANSWERS)
    assert resolved.sense_number == HIRAKU_SENSE


def test_hiraku_sense_one_label_line(
    jmdict_extract: Dictionary, jmdict_extract_indexes: LookupIndexes
) -> None:
    # No kanji data, so Notes holds the label line alone.
    card = extract_card(
        "開く", HIRAKU_ANSWERS, jmdict_extract, jmdict_extract_indexes
    )
    assert card.notes == POS_OPEN + HIRAKU_LABELS + DIV_END


def test_benkyou_sense_four_resolve(
    jmdict_extract_indexes: LookupIndexes,
) -> None:
    resolved = resolve_scripted(
        "勉強", jmdict_extract_indexes, BENKYOU_ANSWERS
    )
    assert resolved.entry_id == 1512670
    assert resolved.sense_number == BENKYOU_SENSE


def test_benkyou_sense_four_label_line(
    jmdict_extract: Dictionary, jmdict_extract_indexes: LookupIndexes
) -> None:
    # The one sense is vs, vt and vi: one label for each code, n has
    # none.
    card = extract_card(
        "勉強", BENKYOU_ANSWERS, jmdict_extract, jmdict_extract_indexes
    )
    assert card.notes == POS_OPEN + BENKYOU_LABELS + DIV_END


def test_hiraku_sense_one_notes_with_real_block(
    jmdict_extract: Dictionary,
    jmdict_extract_indexes: LookupIndexes,
    real_kanjidic: Kanjidic,
) -> None:
    card = extract_card(
        "開く",
        HIRAKU_ANSWERS,
        jmdict_extract,
        jmdict_extract_indexes,
        real_kanjidic,
    )
    assert card.notes == notes(HIRAKU_LABELS, HIRAKU_KANJI_LINES)


def test_benkyou_sense_four_notes_with_real_block(
    jmdict_extract: Dictionary,
    jmdict_extract_indexes: LookupIndexes,
    real_kanjidic: Kanjidic,
) -> None:
    card = extract_card(
        "勉強",
        BENKYOU_ANSWERS,
        jmdict_extract,
        jmdict_extract_indexes,
        real_kanjidic,
    )
    assert card.notes == notes(BENKYOU_LABELS, BENKYOU_KANJI_LINES)
