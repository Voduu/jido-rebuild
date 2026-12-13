"""Tests for jido.cards.card_data: the card data of a resolved word.

The entries come from the pinned JMdict extract. The furigana rows,
pitch rows and kanji meanings are made up, and built directly as
indexes, so each test controls exactly what the lookups find.

Extract entries used:
- 1005010 ゴミ箱 (ごみばこ), one sense, n
- 1104550 麦酒 (ばくしゅ, ビール), one sense, n
- 1143680 ルート, n
- 1202440 開く (ひらく), senses v5k vi vt
- 1486650 おいしい (美味しい), adj-i
"""

import dataclasses
import inspect
import json
import re
from types import MappingProxyType

import pytest
from support.scripted_front_end import ScriptedFrontEnd
from support.stub_deck_mirror import EMPTY_DECK

from jido.cards.card_data import (
    MANUAL_MARK,
    POS_END,
    POS_START,
    SKIPPED_MARK,
    SKIPPED_PITCH_ACCENT,
    SKIPPED_PITCH_TYPE,
    CardData,
    CardSources,
    build_card_data,
    check_reading,
    chosen_senses,
    notes_field,
)
from jido.cards.furigana import (
    DONE_MARK,
    FAILED_MARK,
    NOT_APPLICABLE_MARK,
    FuriganaIndex,
    FuriganaSegment,
    FuriganaStatus,
    StepOutcome,
    step_outcome,
)
from jido.cards.kanji import Kanjidic, kanji_block
from jido.cards.pitch import PitchDataCheck, PitchIndex
from jido.cards.pitch_diagram import pitch_svg, pitch_type
from jido.lookup.index import LookupIndexes
from jido.lookup.jmdict import Dictionary, Sense
from jido.resolution.decisions import (
    Choices,
    DecisionKind,
    PitchOption,
    Resolved,
    Status,
)
from jido.resolution.driver import Answer, resolve_word
from jido.resolution.resolver import resolve

GOMIBAKO_ID = 1005010
BEER_ID = 1104550
ROUTE_ID = 1143680
HIRAKU_ID = 1202440
OISHII_ID = 1486650
NOT_AN_ENTRY_ID = 9999999

# The default cap of design doc 9.
CAP = 3

# The opening tags, written out here so a change in the module fails
# these tests.
POS_OPEN = '<div class="jido-pos" style="margin-bottom:0.6em">'
KANJI_OPEN = '<div class="jido-kanji" style="margin-bottom:0.6em">'


# ---------------------------------------------------------------------
# Made-up data
# ---------------------------------------------------------------------


def segments(*parts: tuple[str, str | None]) -> tuple[FuriganaSegment, ...]:
    return tuple(FuriganaSegment(ruby, rt) for ruby, rt in parts)


# 開く has a row for ひらく only, so あく is a mismatched reading.
# 麦酒 has no row at all. ゴミ箱 writes ゴミ as plain text.
FURIGANA = FuriganaIndex(
    rows_by_text=MappingProxyType(
        {
            "開く": MappingProxyType(
                {"ひらく": segments(("開", "ひら"), ("く", None))}
            ),
            "ゴミ箱": MappingProxyType(
                {"ごみばこ": segments(("ゴミ", None), ("箱", "ばこ"))}
            ),
        }
    ),
    row_count=2,
    duplicate_keys=(),
)

# ゴミ箱 has no row; its sibling ごみ箱 has one (step 2). おいしい
# has no row; 美味しい has one (step 2). ルート has an empty-reading
# row (step 3). 開く has a row for ひらく only, and 麦酒 has none.
PITCH = PitchIndex(
    downsteps=MappingProxyType(
        {
            ("ごみ箱", "ごみばこ"): 0,
            ("美味しい", "おいしい"): 0,
            ("ルート", ""): 1,
            ("開く", "ひらく"): 2,
        }
    ),
    row_count=4,
)

KANJIDIC = Kanjidic(
    meanings_by_character=MappingProxyType(
        {
            "箱": ("box", "chest", "case", "extra"),
            "開": ("open", "unfold", "unseal", "extra"),
            "麦": ("barley", "wheat"),
            "酒": ("sake", "alcohol"),
        }
    ),
    version="9.9.9",
    dict_date=None,
    character_count=4,
)


@pytest.fixture
def sources(
    jmdict_extract: Dictionary, jmdict_extract_indexes: LookupIndexes
) -> CardSources:
    return CardSources(
        dictionary=jmdict_extract,
        lookup_indexes=jmdict_extract_indexes,
        furigana=FURIGANA,
        pitch=PITCH,
        kanjidic=KANJIDIC,
        overrides=MappingProxyType({}),
    )


def resolved(
    user_input: str,
    entry_id: int,
    reading: str,
    sense_numbers: tuple[int, ...] = (1,),
    meaning: str = "a meaning",
    manual_downstep: int | None = None,
) -> Resolved:
    # sentence_meaning is not read by build_card_data.
    return Resolved(
        user_input=user_input,
        entry_id=entry_id,
        reading=reading,
        meaning=meaning,
        sentence_meaning="unused",
        sense_numbers=sense_numbers,
        manual_downstep=manual_downstep,
    )


def build(
    sources: CardSources,
    user_input: str,
    entry_id: int,
    reading: str,
    sense_numbers: tuple[int, ...] = (1,),
    max_meanings: int = CAP,
    manual_downstep: int | None = None,
) -> CardData:
    return build_card_data(
        resolved(
            user_input,
            entry_id,
            reading,
            sense_numbers,
            manual_downstep=manual_downstep,
        ),
        sources,
        max_meanings,
    )


def gomibako(sources: CardSources) -> CardData:
    return build(sources, "ゴミ箱", GOMIBAKO_ID, "ごみばこ")


def hiraku(
    sources: CardSources,
    sense_numbers: tuple[int, ...] = (1,),
    max_meanings: int = CAP,
    manual_downstep: int | None = None,
) -> CardData:
    return build(
        sources,
        "開く",
        HIRAKU_ID,
        "ひらく",
        sense_numbers,
        max_meanings,
        manual_downstep,
    )


def beer(sources: CardSources, manual: int | None = None) -> CardData:
    return build(sources, "麦酒", BEER_ID, "ビール", manual_downstep=manual)


def route(sources: CardSources) -> CardData:
    return build(sources, "ルート", ROUTE_ID, "ルート")


def oishii(sources: CardSources) -> CardData:
    return build(sources, "おいしい", OISHII_ID, "おいしい")


def pitch_type_error(downstep: int, mora_count: int) -> str:
    # The message pitch_type raises, so the tests check the same one.
    with pytest.raises(ValueError) as caught:
        pitch_type(downstep, mora_count)
    return str(caught.value)


# ---------------------------------------------------------------------
# Expression and reading
# ---------------------------------------------------------------------


def test_expression_is_the_resolved_user_input(sources: CardSources) -> None:
    assert gomibako(sources).expression == "ゴミ箱"


def test_expression_is_html_escaped(sources: CardSources) -> None:
    # The typed word comes from outside the program (design doc 5.1).
    card = build(sources, "a<b&c", GOMIBAKO_ID, "ごみばこ")
    assert card.expression == "a&lt;b&amp;c"


def expression_of(sources: CardSources, user_input: str) -> str:
    # Any typed text can go with ゴミ箱's entry and reading; the
    # lookups just find nothing for most of it.
    return build(sources, user_input, GOMIBAKO_ID, "ごみばこ").expression


@pytest.mark.parametrize(
    "typed",
    [
        pytest.param("ゴミ箱", id="kanji-and-katakana"),
        pytest.param("開く", id="kanji-and-hiragana"),
        pytest.param("おいしい", id="hiragana"),
        pytest.param("ルート", id="katakana-with-long-vowel"),
        pytest.param("〜する", id="wave-dash"),
        pytest.param("Ｔシャツ", id="full-width-latin"),
        pytest.param("カントリー＆ウェスタン", id="full-width-ampersand"),
        pytest.param("＜＞", id="full-width-brackets"),
    ],
)
def test_ordinary_expression_is_unchanged(
    sources: CardSources, typed: str
) -> None:
    # Full-width ＆＜＞ are ordinary characters, not HTML syntax.
    assert expression_of(sources, typed) == typed


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        pytest.param("R&D", "R&amp;D", id="ampersand"),
        pytest.param("a <b> tag", "a &lt;b&gt; tag", id="tag"),
        pytest.param("x > y < z", "x &gt; y &lt; z", id="lone-brackets"),
        pytest.param("箱<b>", "箱&lt;b&gt;", id="after-kanji"),
        pytest.param("one's", "one's", id="apostrophe-unchanged"),
        pytest.param('"箱"', '"箱"', id="double-quote-unchanged"),
        pytest.param(
            'Tom & Jerry\'s "<箱>"',
            'Tom &amp; Jerry\'s "&lt;箱&gt;"',
            id="all-together",
        ),
    ],
)
def test_expression_escaping(
    sources: CardSources, typed: str, expected: str
) -> None:
    assert expression_of(sources, typed) == expected


def test_already_escaped_expression_is_escaped_again(
    sources: CardSources,
) -> None:
    # The field shows the characters typed, so a typed entity is
    # literal text and Anki displays "R&amp;D".
    assert expression_of(sources, "R&amp;D") == "R&amp;amp;D"


def test_expression_and_meaning_get_the_same_escaping(
    sources: CardSources,
) -> None:
    text = 'a<b&c "d" e\'s'
    card = build_card_data(
        resolved(text, GOMIBAKO_ID, "ごみばこ", meaning=text), sources, CAP
    )
    assert card.expression == card.meaning


# A typed form with HTML characters and a kanji, with its own
# furigana and pitch rows, keyed by the raw text as in the data files.
RAW_FORM = "R&D<箱>"

RAW_FURIGANA = FuriganaIndex(
    rows_by_text=MappingProxyType(
        {
            RAW_FORM: MappingProxyType(
                {
                    "ごみばこ": segments(
                        ("R&D<", None), ("箱", "ばこ"), (">", None)
                    )
                }
            ),
        }
    ),
    row_count=1,
    duplicate_keys=(),
)

RAW_PITCH = PitchIndex(
    downsteps=MappingProxyType({(RAW_FORM, "ごみばこ"): 2}),
    row_count=1,
)


def raw_form_card(sources: CardSources) -> CardData:
    with_rows = dataclasses.replace(
        sources, furigana=RAW_FURIGANA, pitch=RAW_PITCH
    )
    return build(with_rows, RAW_FORM, GOMIBAKO_ID, "ごみばこ")


def test_raw_form_expression_is_escaped(sources: CardSources) -> None:
    assert raw_form_card(sources).expression == "R&amp;D&lt;箱&gt;"


def test_furigana_lookup_uses_the_raw_typed_text(
    sources: CardSources,
) -> None:
    # Looking up the escaped text would find no row (NO_DATA).
    card = raw_form_card(sources)
    assert card.furigana_status is FuriganaStatus.FOUND


def test_pitch_lookup_uses_the_raw_typed_text(sources: CardSources) -> None:
    # The escaped text has no row, and the sibling ごみ箱 row in the
    # default index is not in RAW_PITCH, so only the raw key matches.
    card = raw_form_card(sources)
    assert card.pitch_source == RAW_FORM
    assert card.pitch_type == pitch_type(2, 4)
    assert card.pitch_step == StepOutcome(DONE_MARK, "")


def test_kanji_block_uses_the_raw_typed_text(sources: CardSources) -> None:
    card = raw_form_card(sources)
    block = kanji_block(RAW_FORM, KANJIDIC, MappingProxyType({}), CAP)
    assert block is not None
    assert card.notes.endswith(block)
    assert "&lt;" not in card.notes


def test_reading_is_the_resolved_reading(sources: CardSources) -> None:
    assert gomibako(sources).reading == "ごみばこ"


def test_katakana_reading_stays_katakana(sources: CardSources) -> None:
    card = beer(sources)
    assert card.reading == "ビール"
    assert card.reading_kana == "ビール"


def test_unknown_entry_id_raises_key_error(sources: CardSources) -> None:
    with pytest.raises(KeyError, match="9999999"):
        build(sources, "麦酒", NOT_AN_ENTRY_ID, "ビール")


# ---------------------------------------------------------------------
# Pitch: found directly
# ---------------------------------------------------------------------


def test_direct_row_gives_type_and_svg(sources: CardSources) -> None:
    card = hiraku(sources)
    # ひらく has three morae; downstep 2 is nakadaka.
    assert card.pitch_type == 3
    assert card.pitch_accent == pitch_svg("ひらく", 2)


def test_direct_row_names_the_typed_form(sources: CardSources) -> None:
    card = hiraku(sources)
    assert card.pitch_source == "開く"
    assert card.pitch_manual is False


def test_direct_row_log_step_is_a_bare_check(sources: CardSources) -> None:
    assert hiraku(sources).pitch_step == StepOutcome(DONE_MARK, "")


def test_kana_empty_reading_row_is_direct(sources: CardSources) -> None:
    # Step 3: the typed kana form's own empty-reading row.
    card = route(sources)
    assert card.pitch_type == 2
    assert card.pitch_accent == pitch_svg("ルート", 1)
    assert card.pitch_source == "ルート"
    assert card.pitch_step == StepOutcome(DONE_MARK, "")


# ---------------------------------------------------------------------
# Pitch: found through the fallback
# ---------------------------------------------------------------------


def test_fallback_gives_the_siblings_downstep(sources: CardSources) -> None:
    card = gomibako(sources)
    assert card.pitch_type == 1
    assert card.pitch_accent == pitch_svg("ごみばこ", 0)


def test_fallback_names_the_source_form(sources: CardSources) -> None:
    card = gomibako(sources)
    assert card.pitch_source == "ごみ箱"
    assert card.pitch_manual is False


def test_fallback_log_wording_names_the_source_form(
    sources: CardSources,
) -> None:
    # Design doc 12.3: "✓ Pitch accent (from ごみ箱)".
    assert gomibako(sources).pitch_step == StepOutcome(
        DONE_MARK, "from ごみ箱"
    )


def test_fallback_keeps_the_typed_expression(sources: CardSources) -> None:
    card = gomibako(sources)
    assert card.expression == "ゴミ箱"


def test_kana_word_takes_pitch_from_its_kanji_form(
    sources: CardSources,
) -> None:
    card = oishii(sources)
    assert card.pitch_source == "美味しい"
    assert card.pitch_step == StepOutcome(DONE_MARK, "from 美味しい")
    assert card.pitch_type == 1


# ---------------------------------------------------------------------
# Pitch: skipped
# ---------------------------------------------------------------------


def test_skipped_pitch_has_type_zero(sources: CardSources) -> None:
    assert beer(sources).pitch_type == SKIPPED_PITCH_TYPE == 0


def test_skipped_pitch_has_an_empty_diagram(sources: CardSources) -> None:
    assert beer(sources).pitch_accent == SKIPPED_PITCH_ACCENT == ""


def test_skipped_pitch_is_not_manual_and_has_no_source(
    sources: CardSources,
) -> None:
    card = beer(sources)
    assert card.pitch_manual is False
    assert card.pitch_source is None


def test_skipped_pitch_log_step_has_the_skipped_mark(
    sources: CardSources,
) -> None:
    # Logged as "– Pitch accent (no data found, skipped)": the user
    # skipped the manual prompt, so it is not a failure (12.1).
    assert beer(sources).pitch_step == StepOutcome(
        "–", "no data found, skipped"
    )


def test_skipped_pitch_mark_is_not_the_failed_mark(
    sources: CardSources,
) -> None:
    assert beer(sources).pitch_step.mark != FAILED_MARK


def test_skipped_mark_is_the_dash() -> None:
    assert SKIPPED_MARK == "–"


def test_skipped_pitch_keeps_the_furigana_step(sources: CardSources) -> None:
    # Only the pitch step changes; 麦酒 has no furigana row here and
    # stays a furigana data gap.
    assert beer(sources).furigana_step == StepOutcome(
        FAILED_MARK, "no data found"
    )


# A row whose downstep is larger than the reading's mora count is
# skipped by the lookup (design doc 7), so the card goes the way of
# a word without a row: the manual downstep, or a skipped pitch.
def with_route_row(sources: CardSources, downstep: int) -> CardSources:
    pitch = PitchIndex(
        downsteps=MappingProxyType({("ルート", ""): downstep}),
        row_count=1,
    )
    return dataclasses.replace(sources, pitch=pitch)


def test_out_of_range_row_gives_a_skipped_pitch(sources: CardSources) -> None:
    # ルート has three morae, so a downstep of 4 does not fit.
    card = route(with_route_row(sources, 4))
    assert card.pitch_type == SKIPPED_PITCH_TYPE
    assert card.pitch_accent == SKIPPED_PITCH_ACCENT
    assert card.pitch_source is None
    assert card.pitch_step == StepOutcome("–", "no data found, skipped")


def test_out_of_range_row_takes_a_manual_downstep(
    sources: CardSources,
) -> None:
    # The skipped row counts as missing, so a manual value is allowed.
    card = build(
        with_route_row(sources, 4),
        "ルート",
        ROUTE_ID,
        "ルート",
        manual_downstep=1,
    )
    assert card.pitch_manual is True
    assert card.pitch_type == 2


def test_row_equal_to_the_mora_count_is_used(sources: CardSources) -> None:
    # Odaka: the downstep is on the last mora, which still fits.
    card = route(with_route_row(sources, 3))
    assert card.pitch_type == 4
    assert card.pitch_source == "ルート"


# ---------------------------------------------------------------------
# Pitch: a manual downstep
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("downstep", "expected_type"),
    [
        # ビール has three morae: ビ, ー, ル.
        pytest.param(0, 1, id="heiban"),
        pytest.param(1, 2, id="atamadaka"),
        pytest.param(2, 3, id="nakadaka"),
        pytest.param(3, 4, id="odaka"),
    ],
)
def test_manual_downstep_gives_type_and_svg(
    sources: CardSources, downstep: int, expected_type: int
) -> None:
    card = beer(sources, manual=downstep)
    assert card.pitch_type == expected_type
    assert card.pitch_accent == pitch_svg("ビール", downstep)


def test_manual_downstep_is_marked_manual(sources: CardSources) -> None:
    card = beer(sources, manual=1)
    assert card.pitch_manual is True
    assert card.pitch_source is None


def test_manual_downstep_log_step(sources: CardSources) -> None:
    assert beer(sources, manual=1).pitch_step == StepOutcome(
        MANUAL_MARK, "entered manually"
    )


def test_manual_mark_is_the_pencil() -> None:
    # Design doc 12.1: ✎ means entered by the user.
    assert MANUAL_MARK == "✎"


def test_manual_downstep_zero_is_used_and_not_taken_as_none(
    sources: CardSources,
) -> None:
    # 0 is a valid downstep (heiban) and must not count as "no value".
    card = beer(sources, manual=0)
    assert card.pitch_manual is True
    assert card.pitch_type == 1


@pytest.mark.parametrize(
    "downstep",
    [pytest.param(4, id="above-mora-count"), pytest.param(-1, id="negative")],
)
def test_out_of_range_manual_downstep_raises_pitch_type_error(
    sources: CardSources, downstep: int
) -> None:
    expected = pitch_type_error(downstep, 3)
    with pytest.raises(ValueError, match=re.escape(expected)):
        beer(sources, manual=downstep)


def test_far_out_of_range_manual_downstep_raises(
    sources: CardSources,
) -> None:
    with pytest.raises(ValueError, match="mora count 3"):
        beer(sources, manual=100)


def test_manual_downstep_with_a_found_row_raises(
    sources: CardSources,
) -> None:
    # The manual prompt only appears when the lookup finds nothing
    # (design doc 7), so a value here means the caller went wrong.
    with pytest.raises(ValueError, match="ごみ箱"):
        build(sources, "ゴミ箱", GOMIBAKO_ID, "ごみばこ", manual_downstep=1)


def test_manual_downstep_with_a_direct_row_raises(
    sources: CardSources,
) -> None:
    with pytest.raises(ValueError, match="manual downstep"):
        hiraku(sources, manual_downstep=0)


# ---------------------------------------------------------------------
# Pitch: the manual downstep comes from Resolved
# ---------------------------------------------------------------------


def test_build_card_data_takes_no_manual_downstep_argument() -> None:
    # The value travels on Resolved (Task 26), so a stale caller that
    # still passes it fails loudly instead of being ignored.
    parameters = inspect.signature(build_card_data).parameters
    assert list(parameters) == ["resolved", "sources", "max_meanings"]


def test_resolved_manual_downstep_gives_the_manual_card(
    sources: CardSources,
) -> None:
    beer_resolved = resolved("麦酒", BEER_ID, "ビール", manual_downstep=2)
    card = build_card_data(beer_resolved, sources, CAP)
    assert card.pitch_type == 3
    assert card.pitch_accent == pitch_svg("ビール", 2)
    assert card.pitch_step == StepOutcome("✎", "entered manually")
    assert card.pitch_manual is True
    assert card.pitch_source is None


def test_resolved_without_manual_downstep_gives_a_skipped_pitch(
    sources: CardSources,
) -> None:
    card = build_card_data(resolved("麦酒", BEER_ID, "ビール"), sources, CAP)
    assert card.pitch_type == SKIPPED_PITCH_TYPE
    assert card.pitch_accent == SKIPPED_PITCH_ACCENT
    assert card.pitch_step == StepOutcome("–", "no data found, skipped")
    assert card.pitch_manual is False


def test_resolved_manual_downstep_with_a_row_raises(
    sources: CardSources,
) -> None:
    with_value = resolved("ゴミ箱", GOMIBAKO_ID, "ごみばこ", manual_downstep=0)
    with pytest.raises(ValueError, match="manual downstep"):
        build_card_data(with_value, sources, CAP)


def test_resolved_manual_downstep_out_of_range_raises(
    sources: CardSources,
) -> None:
    # A Resolved from the add-on is only type-checked, so the mora
    # count is checked here.
    too_high = resolved("麦酒", BEER_ID, "ビール", manual_downstep=4)
    with pytest.raises(ValueError, match=re.escape(pitch_type_error(4, 3))):
        build_card_data(too_high, sources, CAP)


def test_resolved_from_json_with_manual_downstep_builds(
    sources: CardSources,
) -> None:
    data = resolved("麦酒", BEER_ID, "ビール", manual_downstep=1).to_dict()
    from_json = Resolved.from_dict(json.loads(json.dumps(data)))
    card = build_card_data(from_json, sources, CAP)
    assert card.pitch_type == 2
    assert card.pitch_manual is True


# ---------------------------------------------------------------------
# Pitch: PitchDataCheck and the pitch decision
# ---------------------------------------------------------------------


def pitch_check(sources: CardSources) -> PitchDataCheck:
    return PitchDataCheck(
        sources.pitch, sources.dictionary, sources.lookup_indexes
    )


@pytest.mark.parametrize(
    ("typed_form", "entry_id", "reading", "expected"),
    [
        # No row anywhere: the mora count (ビ, ー, ル).
        pytest.param("麦酒", BEER_ID, "ビール", 3, id="beer-no-row"),
        # ば, く, しゅ: three morae, small ゅ joins.
        pytest.param("麦酒", BEER_ID, "ばくしゅ", 3, id="bakushu-no-row"),
        # A row for the typed form (step 1).
        pytest.param("開く", HIRAKU_ID, "ひらく", None, id="direct-row"),
        # A row from the sibling ごみ箱 (step 2).
        pytest.param("ゴミ箱", GOMIBAKO_ID, "ごみばこ", None, id="sibling"),
        # A row from 美味しい for the typed kana form (step 2).
        pytest.param("おいしい", OISHII_ID, "おいしい", None, id="kana"),
        # An empty-reading row (step 3).
        pytest.param("ルート", ROUTE_ID, "ルート", None, id="empty-reading"),
    ],
)
def test_pitch_data_check(
    sources: CardSources,
    typed_form: str,
    entry_id: int,
    reading: str,
    expected: int | None,
) -> None:
    check = pitch_check(sources)
    assert check.max_manual_downstep(entry_id, typed_form, reading) == expected


def test_pitch_data_check_counts_an_out_of_range_row_as_missing(
    sources: CardSources,
) -> None:
    # ルート has three morae, so the row's 4 is skipped.
    check = pitch_check(with_route_row(sources, 4))
    assert check.max_manual_downstep(ROUTE_ID, "ルート", "ルート") == 3


def test_pitch_data_check_unknown_entry_raises(sources: CardSources) -> None:
    with pytest.raises(KeyError, match=str(NOT_AN_ENTRY_ID)):
        pitch_check(sources).max_manual_downstep(
            NOT_AN_ENTRY_ID, "麦酒", "ビール"
        )


def test_pitch_data_check_agrees_with_build_card_data(
    sources: CardSources,
) -> None:
    # The prompt appears exactly when the card would skip its pitch.
    check = pitch_check(sources)
    for card_word, entry_id, reading in [
        ("麦酒", BEER_ID, "ビール"),
        ("開く", HIRAKU_ID, "ひらく"),
        ("ゴミ箱", GOMIBAKO_ID, "ごみばこ"),
        ("ルート", ROUTE_ID, "ルート"),
    ]:
        card = build(sources, card_word, entry_id, reading)
        asks = check.max_manual_downstep(entry_id, card_word, reading)
        assert (asks is not None) == (card.pitch_type == SKIPPED_PITCH_TYPE)


def resolve_beer(
    sources: CardSources, pitch_answer: Answer
) -> tuple[Resolved, ScriptedFrontEnd]:
    front_end = ScriptedFrontEnd(
        [Answer.choose(DecisionKind.READING, "ビール"), pitch_answer]
    )
    result = resolve_word(
        "麦酒",
        sources.lookup_indexes,
        front_end,
        EMPTY_DECK,
        pitch_check=pitch_check(sources),
    )
    assert front_end.unused == []
    assert result.status is Status.RESOLVED
    assert result.resolved is not None
    return result.resolved, front_end


def test_beer_raises_the_pitch_decision(sources: CardSources) -> None:
    _, front_end = resolve_beer(sources, Answer.choose(DecisionKind.PITCH, 0))
    pitch = front_end.asked[-1]
    assert pitch.kind is DecisionKind.PITCH
    assert pitch.options == (PitchOption("麦酒", "ビール", 3),)


@pytest.mark.parametrize(
    ("downstep", "expected_type"),
    [
        pytest.param(0, 1, id="heiban"),
        pytest.param(1, 2, id="atamadaka"),
        pytest.param(2, 3, id="nakadaka"),
        pytest.param(3, 4, id="odaka"),
    ],
)
def test_pitch_answer_reaches_the_card(
    sources: CardSources, downstep: int, expected_type: int
) -> None:
    beer_resolved, _ = resolve_beer(
        sources, Answer.choose(DecisionKind.PITCH, downstep)
    )
    assert beer_resolved.manual_downstep == downstep
    card = build_card_data(beer_resolved, sources, CAP)
    assert card.pitch_type == expected_type
    assert card.pitch_accent == pitch_svg("ビール", downstep)
    assert card.pitch_step == StepOutcome(MANUAL_MARK, "entered manually")
    assert card.pitch_manual is True


def test_pitch_skip_reaches_the_card(sources: CardSources) -> None:
    beer_resolved, _ = resolve_beer(sources, Answer.skip())
    assert beer_resolved.manual_downstep is None
    card = build_card_data(beer_resolved, sources, CAP)
    assert card.pitch_type == SKIPPED_PITCH_TYPE
    assert card.pitch_accent == SKIPPED_PITCH_ACCENT
    assert card.pitch_step == StepOutcome(
        SKIPPED_MARK, "no data found, skipped"
    )
    assert card.pitch_manual is False


def test_word_with_a_row_raises_no_pitch_decision(
    sources: CardSources,
) -> None:
    front_end = ScriptedFrontEnd([])
    result = resolve_word(
        "ゴミ箱",
        sources.lookup_indexes,
        front_end,
        EMPTY_DECK,
        pitch_check=pitch_check(sources),
    )
    assert front_end.asked == []
    assert result.resolved is not None
    card = build_card_data(result.resolved, sources, CAP)
    assert card.pitch_manual is False
    assert card.pitch_source == "ごみ箱"


# ---------------------------------------------------------------------
# Furigana and the Reading field
# ---------------------------------------------------------------------


def test_found_furigana_gives_bracket_format(sources: CardSources) -> None:
    card = hiraku(sources)
    assert card.furigana_status is FuriganaStatus.FOUND
    assert card.reading_field == "開[ひら]く"


def test_found_furigana_reading_kana_is_plain(sources: CardSources) -> None:
    assert hiraku(sources).reading_kana == "ひらく"


def test_found_furigana_log_step(sources: CardSources) -> None:
    assert hiraku(sources).furigana_step == StepOutcome(DONE_MARK, "")


def test_found_furigana_with_kana_before_kanji(sources: CardSources) -> None:
    assert gomibako(sources).reading_field == "ゴミ 箱[ばこ]"


@pytest.mark.parametrize(
    ("builder", "reading"),
    [
        pytest.param(route, "ルート", id="katakana"),
        pytest.param(oishii, "おいしい", id="usually-kana"),
    ],
)
def test_kana_expression_is_not_applicable(
    sources: CardSources, builder: object, reading: str
) -> None:
    card = builder(sources)  # type: ignore[operator]
    assert card.furigana_status is FuriganaStatus.NOT_APPLICABLE
    assert card.reading_field == reading
    assert card.reading_kana == reading
    assert card.furigana_step == StepOutcome(
        NOT_APPLICABLE_MARK, "not applicable"
    )


def test_kanji_expression_without_row_is_no_data(
    sources: CardSources,
) -> None:
    card = beer(sources)
    assert card.furigana_status is FuriganaStatus.NO_DATA
    assert card.reading_field == "ビール"
    assert card.reading_kana == "ビール"


def test_no_data_log_step(sources: CardSources) -> None:
    assert beer(sources).furigana_step == step_outcome(FuriganaStatus.NO_DATA)


def test_mismatched_reading(sources: CardSources) -> None:
    # 開く has a row for ひらく only. The extract's あく entry
    # (1586270) also lists 開く, so the typed form is valid.
    card = build(sources, "開く", 1586270, "あく")
    assert card.furigana_status is FuriganaStatus.MISMATCHED_READING
    assert card.reading_field == "あく"
    assert card.reading_kana == "あく"
    assert card.furigana_step == step_outcome(
        FuriganaStatus.MISMATCHED_READING
    )


def test_mismatched_reading_and_no_pitch_row(sources: CardSources) -> None:
    # The same card has no pitch row either, so its pitch is skipped.
    card = build(sources, "開く", 1586270, "あく")
    assert card.pitch_type == 0
    assert card.pitch_accent == ""


# ---------------------------------------------------------------------
# The Notes field
# ---------------------------------------------------------------------


def test_notes_with_labels_and_block(sources: CardSources) -> None:
    card = hiraku(sources)
    assert card.notes == (
        POS_OPEN
        + "五段動詞／他動詞／自動詞</div>"
        + KANJI_OPEN
        + "<b>開</b>: open, unfold, unseal</div>"
    )


def test_notes_with_labels_only(sources: CardSources) -> None:
    assert oishii(sources).notes == POS_OPEN + "い形容詞</div>"


def test_notes_with_block_only(sources: CardSources) -> None:
    # A noun has no label (notes.NO_LABEL_CODES).
    assert gomibako(sources).notes == (
        KANJI_OPEN + "<b>箱</b>: box, chest, case</div>"
    )


def test_notes_with_neither(sources: CardSources) -> None:
    assert route(sources).notes == ""


def test_notes_labels_come_from_every_chosen_sense(
    sources: CardSources,
) -> None:
    # Every sense of 開く (ひらく) has v5k, vi and vt, so choosing
    # three gives the same line as choosing one.
    one = hiraku(sources, sense_numbers=(1,))
    three = hiraku(sources, sense_numbers=(1, 2, 3))
    assert one.notes == three.notes


def test_pos_div_uses_the_kanji_block_style() -> None:
    assert POS_START == POS_OPEN
    assert POS_END == "</div>"


def test_notes_field_both_parts() -> None:
    assert notes_field("名詞", "<div>block</div>") == (
        POS_OPEN + "名詞</div><div>block</div>"
    )


def test_notes_field_labels_only() -> None:
    assert notes_field("い形容詞", None) == POS_OPEN + "い形容詞</div>"


def test_notes_field_block_only() -> None:
    assert notes_field("", "<div>block</div>") == "<div>block</div>"


def test_notes_field_neither() -> None:
    assert notes_field("", None) == ""


def test_notes_field_empty_block_string_is_left_out() -> None:
    assert notes_field("", "") == ""


# ---------------------------------------------------------------------
# The kanji block and max_meanings
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("cap", "expected"),
    [
        pytest.param(1, "open", id="one"),
        pytest.param(2, "open, unfold", id="two"),
        pytest.param(3, "open, unfold, unseal", id="three"),
        pytest.param(4, "open, unfold, unseal, extra", id="four"),
        pytest.param(10, "open, unfold, unseal, extra", id="above-count"),
    ],
)
def test_max_meanings_reaches_the_block(
    sources: CardSources, cap: int, expected: str
) -> None:
    card = hiraku(sources, max_meanings=cap)
    assert f"<b>開</b>: {expected}</div>" in card.notes


def test_max_meanings_below_one_raises(sources: CardSources) -> None:
    with pytest.raises(ValueError, match="max_meanings"):
        hiraku(sources, max_meanings=0)


def test_block_matches_kanji_block(sources: CardSources) -> None:
    card = beer(sources)
    block = kanji_block("麦酒", KANJIDIC, {}, CAP)
    assert block is not None
    assert card.notes == block


def test_override_reaches_the_block(sources: CardSources) -> None:
    with_override = dataclasses.replace(
        sources, overrides=MappingProxyType({"箱": ("bin",)})
    )
    card = gomibako(with_override)
    assert card.notes == KANJI_OPEN + "<b>箱</b>: bin</div>"


def test_block_uses_the_expression_not_the_entry(
    sources: CardSources,
) -> None:
    # ゴミ箱's entry lists 塵箱 too, but only the typed form's kanji
    # get lines.
    assert "塵" not in gomibako(sources).notes


# ---------------------------------------------------------------------
# chosen_senses
# ---------------------------------------------------------------------


def sense(number: int, *codes: str) -> Sense:
    return Sense(
        number=number,
        part_of_speech=codes,
        applies_to_kanji=("*",),
        applies_to_kana=("*",),
        misc=(),
        glosses=("gloss",),
    )


SENSES = (sense(1, "n"), sense(2, "v1"), sense(3, "adj-i"))


def test_chosen_senses_keeps_the_chosen_numbers() -> None:
    assert chosen_senses(SENSES, (1, 3)) == (SENSES[0], SENSES[2])


def test_chosen_senses_keeps_entry_order() -> None:
    assert chosen_senses(SENSES, (3, 1)) == (SENSES[0], SENSES[2])


def test_chosen_senses_skipping_numbers() -> None:
    skipping = (sense(2, "n"), sense(5, "v1"))
    assert chosen_senses(skipping, (5,)) == (skipping[1],)


def test_chosen_senses_unknown_number_raises() -> None:
    with pytest.raises(ValueError, match=r"\[4\]"):
        chosen_senses(SENSES, (1, 4))


def test_build_with_an_unknown_sense_number_raises(
    sources: CardSources,
) -> None:
    with pytest.raises(ValueError, match="no sense"):
        build(sources, "ゴミ箱", GOMIBAKO_ID, "ごみばこ", sense_numbers=(2,))


# ---------------------------------------------------------------------
# The reading check
# ---------------------------------------------------------------------


def test_second_reading_of_the_entry_is_accepted(
    sources: CardSources,
) -> None:
    # 麦酒 lists ばくしゅ and ビール.
    card = build(sources, "麦酒", BEER_ID, "ばくしゅ")
    assert card.reading == "ばくしゅ"


def test_reading_outside_the_entry_raises(sources: CardSources) -> None:
    with pytest.raises(ValueError, match="no reading 'べんきょ'"):
        build(sources, "ゴミ箱", GOMIBAKO_ID, "べんきょ")


def test_reading_error_names_the_entry_id(sources: CardSources) -> None:
    with pytest.raises(ValueError, match="entry 1005010 "):
        build(sources, "ゴミ箱", GOMIBAKO_ID, "ごみ")


def test_reading_error_lists_the_entry_readings(
    sources: CardSources,
) -> None:
    with pytest.raises(ValueError) as caught:
        build(sources, "麦酒", BEER_ID, "びいる")
    assert "['ばくしゅ', 'ビール']" in str(caught.value)


def test_reading_in_the_other_script_raises(sources: CardSources) -> None:
    # The check is exact: ゴミバコ is not the entry's ごみばこ.
    with pytest.raises(ValueError, match="no reading 'ゴミバコ'"):
        build(sources, "ゴミ箱", GOMIBAKO_ID, "ゴミバコ")


def test_hiragana_spelling_of_a_katakana_reading_raises(
    sources: CardSources,
) -> None:
    with pytest.raises(ValueError, match="no reading 'びーる'"):
        build(sources, "麦酒", BEER_ID, "びーる")


def test_empty_reading_raises(sources: CardSources) -> None:
    with pytest.raises(ValueError, match="no reading ''"):
        build(sources, "ゴミ箱", GOMIBAKO_ID, "")


def test_reading_of_another_entry_raises(sources: CardSources) -> None:
    # ひらく is 開く's reading, not ゴミ箱's.
    with pytest.raises(ValueError, match="no reading 'ひらく'"):
        build(sources, "ゴミ箱", GOMIBAKO_ID, "ひらく")


def test_reading_with_extra_space_raises(sources: CardSources) -> None:
    with pytest.raises(ValueError, match="no reading"):
        build(sources, "ゴミ箱", GOMIBAKO_ID, "ごみばこ ")


def test_reading_is_checked_before_the_senses(sources: CardSources) -> None:
    # Both are wrong; the reading error comes first.
    with pytest.raises(ValueError, match="no reading"):
        build(sources, "ゴミ箱", GOMIBAKO_ID, "ごみ", sense_numbers=(2,))


def test_unknown_entry_raises_key_error_before_the_reading_check(
    sources: CardSources,
) -> None:
    with pytest.raises(KeyError):
        build(sources, "ゴミ箱", NOT_AN_ENTRY_ID, "べんきょ")


def test_wrong_reading_from_a_dict_raises(sources: CardSources) -> None:
    # The review's case: the add-on sends a reading that from_dict
    # accepts, since it checks types only.
    data = resolved("勉強", GOMIBAKO_ID, "ごみばこ").to_dict()
    data["reading"] = "べんきょ"
    with pytest.raises(ValueError, match="no reading 'べんきょ'"):
        build_card_data(Resolved.from_dict(data), sources, CAP)


def test_check_reading_accepts_every_kana_text(
    jmdict_extract: Dictionary,
) -> None:
    entry = jmdict_extract.entry(str(BEER_ID))
    for kana_form in entry.kana:
        check_reading(entry, kana_form.text)


# ---------------------------------------------------------------------
# The Meaning field
# ---------------------------------------------------------------------


def with_meaning(sources: CardSources, meaning: str) -> CardData:
    return build_card_data(
        resolved("ゴミ箱", GOMIBAKO_ID, "ごみばこ", meaning=meaning),
        sources,
        CAP,
    )


@pytest.mark.parametrize(
    ("meaning", "expected"),
    [
        pytest.param("R&D", "R&amp;D", id="ampersand"),
        pytest.param("a <b> tag", "a &lt;b&gt; tag", id="angle-brackets"),
        pytest.param("x > y < z", "x &gt; y &lt; z", id="lone-brackets"),
        pytest.param("one's", "one's", id="apostrophe-unchanged"),
        pytest.param('"the"', '"the"', id="double-quote-unchanged"),
        pytest.param(
            'Tom & Jerry\'s "<show>"',
            'Tom &amp; Jerry\'s "&lt;show&gt;"',
            id="all-together",
        ),
        pytest.param("trash can", "trash can", id="plain"),
    ],
)
def test_meaning_is_html_escaped(
    sources: CardSources, meaning: str, expected: str
) -> None:
    assert with_meaning(sources, meaning).meaning == expected


def test_already_escaped_meaning_is_escaped_again(
    sources: CardSources,
) -> None:
    # The resolver passes plain text, so an entity is literal text.
    assert with_meaning(sources, "R&amp;D").meaning == "R&amp;amp;D"


def test_user_entered_meaning_with_ampersand(sources: CardSources) -> None:
    # A meaning typed by the user travels in Resolved.meaning as text
    # (design doc 4.4) and gets the same escaping.
    typed = "salt & pepper; to season"
    assert with_meaning(sources, typed).meaning == (
        "salt &amp; pepper; to season"
    )


def test_meaning_separators_are_kept(sources: CardSources) -> None:
    # "; " between glosses and " / " between senses (task 10).
    meaning = "to open; to undo / to bloom"
    assert with_meaning(sources, meaning).meaning == meaning


def test_resolved_glosses_arrive_joined_by_semicolons(
    sources: CardSources,
    jmdict_extract: Dictionary,
    jmdict_extract_indexes: LookupIndexes,
) -> None:
    # ゴミ箱 resolves with no decision (one entry, reading and sense),
    # so the resolver builds the meaning from the extract's glosses.
    result = resolve("ゴミ箱", Choices(), jmdict_extract_indexes, EMPTY_DECK)
    assert result.status is Status.RESOLVED
    assert result.resolved is not None
    card = build_card_data(result.resolved, sources, CAP)
    glosses = jmdict_extract.entry(str(GOMIBAKO_ID)).senses[0].glosses
    assert len(glosses) > 1
    assert card.meaning == "; ".join(glosses)


def test_empty_meaning_stays_empty(sources: CardSources) -> None:
    assert with_meaning(sources, "").meaning == ""


# ---------------------------------------------------------------------
# Plain data
# ---------------------------------------------------------------------


def test_to_dict_of_a_fallback_card(sources: CardSources) -> None:
    card = gomibako(sources)
    assert card.to_dict() == {
        "expression": "ゴミ箱",
        "meaning": "a meaning",
        "reading": "ごみばこ",
        "reading_field": "ゴミ 箱[ばこ]",
        "reading_kana": card.reading_kana,
        "furigana_status": "found",
        "pitch_accent": pitch_svg("ごみばこ", 0),
        "pitch_type": 1,
        "pitch_manual": False,
        "pitch_source": "ごみ箱",
        "notes": KANJI_OPEN + "<b>箱</b>: box, chest, case</div>",
        "furigana_step": {"mark": "✓", "wording": ""},
        "pitch_step": {"mark": "✓", "wording": "from ごみ箱"},
    }


def test_to_dict_of_a_skipped_card(sources: CardSources) -> None:
    data = beer(sources).to_dict()
    assert data["furigana_status"] == "no data"
    assert data["pitch_accent"] == ""
    assert data["pitch_type"] == 0
    assert data["pitch_manual"] is False
    assert data["pitch_source"] is None
    assert data["pitch_step"] == {
        "mark": "–",
        "wording": "no data found, skipped",
    }


def test_to_dict_carries_the_escaped_meaning(sources: CardSources) -> None:
    data = with_meaning(sources, "R&D <lab>").to_dict()
    assert data["meaning"] == "R&amp;D &lt;lab&gt;"


def test_to_dict_carries_the_escaped_expression(
    sources: CardSources,
) -> None:
    data = build(sources, "a<b&c", GOMIBAKO_ID, "ごみばこ").to_dict()
    assert data["expression"] == "a&lt;b&amp;c"


def test_to_dict_of_a_manual_card(sources: CardSources) -> None:
    data = beer(sources, manual=1).to_dict()
    assert data["pitch_manual"] is True
    assert data["pitch_step"] == {"mark": "✎", "wording": "entered manually"}


def test_to_dict_has_one_key_per_field(sources: CardSources) -> None:
    card = hiraku(sources)
    names = {field.name for field in dataclasses.fields(card)}
    assert set(card.to_dict()) == names


@pytest.mark.parametrize(
    "builder", [gomibako, route, oishii, beer], ids=lambda f: f.__name__
)
def test_to_dict_is_json(sources: CardSources, builder: object) -> None:
    data = builder(sources).to_dict()  # type: ignore[operator]
    assert json.loads(json.dumps(data, ensure_ascii=False)) == data


def test_card_data_is_frozen(sources: CardSources) -> None:
    card = hiraku(sources)
    with pytest.raises(dataclasses.FrozenInstanceError):
        card.pitch_type = 0  # type: ignore[misc]


def test_card_sources_is_frozen(sources: CardSources) -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        sources.pitch = PITCH  # type: ignore[misc]
