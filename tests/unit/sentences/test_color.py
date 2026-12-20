"""Tests for the pitch color of the highlighted spans (5.1, 6.9).

The sentences follow the span format of the packaged prompt,
`<span style="color: rgb(177, 156, 217);"><b>expr</b></span>`, with
the prompt's own examples (食べたい, Thank you).
"""

import pytest

from jido.sentences.color import (
    PITCH_COLORS,
    TYPE_0_COLOR,
    TYPE_1_COLOR,
    TYPE_2_COLOR,
    TYPE_3_COLOR,
    TYPE_4_COLOR,
    color_for,
    recolor,
)
from jido.sentences.prompt import load_system_prompt


def span(word: str, color: str = TYPE_0_COLOR) -> str:
    return f'<span style="color: {color};"><b>{word}</b></span>'


def japanese(color: str = TYPE_0_COLOR) -> str:
    return f"晩ご飯を{span('食べたい', color)}です。"


def english(color: str = TYPE_0_COLOR) -> str:
    return f"{span('Thank you', color)}."


ALL_TYPES = [0, 1, 2, 3, 4]


# --- the color constants ---------------------------------------------


def test_colors_match_design_5_1() -> None:
    assert TYPE_0_COLOR == "rgb(177, 156, 217)"
    assert TYPE_1_COLOR == "rgb(141, 211, 111)"
    assert TYPE_2_COLOR == "rgb(255, 105, 97)"
    assert TYPE_3_COLOR == "rgb(111, 168, 220)"
    assert TYPE_4_COLOR == "rgb(255, 179, 71)"


def test_pitch_colors_maps_each_type_to_its_color() -> None:
    assert PITCH_COLORS == {
        0: TYPE_0_COLOR,
        1: TYPE_1_COLOR,
        2: TYPE_2_COLOR,
        3: TYPE_3_COLOR,
        4: TYPE_4_COLOR,
    }


def test_prompt_span_format_uses_the_type_0_color() -> None:
    # The model writes the type-0 color (6.9); the prompt file and
    # the constant must agree, or recolor would start from a color
    # the prompt does not ask for.
    assert span("expr") in load_system_prompt()


# --- each type on the prompt's sentences -----------------------------


@pytest.mark.parametrize("pitch_type", ALL_TYPES)
def test_japanese_sentence_gets_the_type_color(pitch_type: int) -> None:
    color = PITCH_COLORS[pitch_type]
    assert recolor(japanese(), pitch_type) == japanese(color)


@pytest.mark.parametrize("pitch_type", ALL_TYPES)
def test_english_sentence_gets_the_type_color(pitch_type: int) -> None:
    color = PITCH_COLORS[pitch_type]
    assert recolor(english(), pitch_type) == english(color)


def test_japanese_text_outside_the_tag_is_unchanged() -> None:
    result = recolor(japanese(), 3)
    assert result.startswith("晩ご飯を<span ")
    assert result.endswith("><b>食べたい</b></span>です。")


def test_japanese_text_with_full_width_characters_is_unchanged() -> None:
    text = f"　「{span('ごみ箱')}」は、どこ？　"
    expected = f"　「{span('ごみ箱', TYPE_2_COLOR)}」は、どこ？　"
    assert recolor(text, 2) == expected


# --- spacing inside rgb(...) -----------------------------------------


@pytest.mark.parametrize(
    "old_value",
    [
        pytest.param("rgb(177,156,217)", id="no spaces"),
        pytest.param("rgb( 177 , 156 , 217 )", id="spaces everywhere"),
        pytest.param("rgb(177,  156,   217)", id="several spaces"),
        pytest.param("rgb(\t177,\n156, 217)", id="tab and newline"),
        pytest.param("rgb()", id="empty"),
    ],
)
def test_any_spacing_inside_rgb_is_replaced(old_value: str) -> None:
    text = f'<span style="color: {old_value};"><b>x</b></span>'
    expected = f'<span style="color: {TYPE_1_COLOR};"><b>x</b></span>'
    assert recolor(text, 1) == expected


@pytest.mark.parametrize(
    ("declaration", "kept_name"),
    [
        pytest.param("color:rgb(1, 2, 3)", "color:", id="no space"),
        pytest.param("color : rgb(1, 2, 3)", "color : ", id="both sides"),
        pytest.param("color:  rgb(1,2,3)", "color:  ", id="two spaces"),
    ],
)
def test_spacing_around_the_colon_is_kept(
    declaration: str, kept_name: str
) -> None:
    text = f'<span style="{declaration};">x</span>'
    expected = f'<span style="{kept_name}{TYPE_4_COLOR};">x</span>'
    assert recolor(text, 4) == expected


def test_declaration_without_semicolon_is_replaced() -> None:
    text = '<span style="color: rgb(177,156,217)">x</span>'
    expected = f'<span style="color: {TYPE_3_COLOR}">x</span>'
    assert recolor(text, 3) == expected


# --- several spans and recoloring ------------------------------------


def test_two_spans_are_both_changed() -> None:
    text = f"{span('明日')}も{span('明日')}も雨です。"
    expected = (
        f"{span('明日', TYPE_2_COLOR)}も{span('明日', TYPE_2_COLOR)}も雨です。"
    )
    assert recolor(text, 2) == expected


def test_two_spans_with_different_spacing_are_both_changed() -> None:
    text = (
        '<span style="color:rgb(177,156,217);"><b>x</b></span>'
        '<span style="color: rgb(177, 156, 217);"><b>y</b></span>'
    )
    result = recolor(text, 2)
    assert result.count(TYPE_2_COLOR) == 2
    assert "177" not in result


def test_span_that_already_has_the_target_color_is_unchanged() -> None:
    text = japanese(TYPE_3_COLOR)
    assert recolor(text, 3) == text


def test_recolor_from_type_2_to_type_3() -> None:
    text = japanese(TYPE_2_COLOR)
    assert recolor(text, 3) == japanese(TYPE_3_COLOR)


def test_recolor_back_to_type_0() -> None:
    assert recolor(english(TYPE_4_COLOR), 0) == english()


def test_any_rgb_color_is_replaced() -> None:
    text = span("x", "rgb(0, 0, 0)")
    assert recolor(text, 1) == span("x", TYPE_1_COLOR)


@pytest.mark.parametrize("first_type", ALL_TYPES)
@pytest.mark.parametrize("second_type", ALL_TYPES)
def test_applying_twice_with_the_same_type_changes_nothing(
    first_type: int, second_type: int
) -> None:
    once = recolor(japanese(PITCH_COLORS[first_type]), second_type)
    assert recolor(once, second_type) == once


def test_applying_twice_to_two_spans_changes_nothing() -> None:
    text = f"{span('明日')}も{span('明日')}も雨です。"
    once = recolor(text, 4)
    assert recolor(once, 4) == once


# --- what stays untouched ---------------------------------------------


def test_background_color_is_untouched() -> None:
    text = '<span style="background-color: rgb(1, 2, 3);">x</span>'
    assert recolor(text, 2) == text


def test_background_color_before_color_keeps_its_value() -> None:
    text = (
        '<span style="background-color: rgb(1, 2, 3); '
        'color: rgb(177, 156, 217);">x</span>'
    )
    expected = (
        '<span style="background-color: rgb(1, 2, 3); '
        f'color: {TYPE_2_COLOR};">x</span>'
    )
    assert recolor(text, 2) == expected


def test_background_color_after_color_keeps_its_value() -> None:
    text = (
        '<span style="color: rgb(177, 156, 217); '
        'background-color: rgb(1, 2, 3);">x</span>'
    )
    expected = (
        f'<span style="color: {TYPE_2_COLOR}; '
        'background-color: rgb(1, 2, 3);">x</span>'
    )
    assert recolor(text, 2) == expected


def test_border_color_is_untouched() -> None:
    text = '<span style="border-color: rgb(1, 2, 3);">x</span>'
    assert recolor(text, 1) == text


def test_other_style_properties_are_kept() -> None:
    text = (
        '<span style="font-weight: bold; color: rgb(177, 156, 217); '
        'font-size: 1.2em">x</span>'
    )
    expected = (
        f'<span style="font-weight: bold; color: {TYPE_1_COLOR}; '
        'font-size: 1.2em">x</span>'
    )
    assert recolor(text, 1) == expected


def test_other_span_attributes_are_kept() -> None:
    text = '<span class="target" style="color: rgb(1,2,3)" id="t">x</span>'
    expected = (
        f'<span class="target" style="color: {TYPE_3_COLOR}" id="t">x</span>'
    )
    assert recolor(text, 3) == expected


def test_style_with_single_quotes_is_changed() -> None:
    text = "<span style='color: rgb(177, 156, 217);'>x</span>"
    expected = f"<span style='color: {TYPE_4_COLOR};'>x</span>"
    assert recolor(text, 4) == expected


def test_color_in_another_attribute_is_untouched() -> None:
    text = '<span data-style="color: rgb(1, 2, 3)">x</span>'
    assert recolor(text, 2) == text


def test_color_in_a_title_attribute_is_untouched() -> None:
    text = (
        '<span title="color: rgb(1, 2, 3)" '
        'style="color: rgb(177, 156, 217)">x</span>'
    )
    expected = (
        '<span title="color: rgb(1, 2, 3)" '
        f'style="color: {TYPE_1_COLOR}">x</span>'
    )
    assert recolor(text, 1) == expected


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("晩ご飯を食べたいです。", id="japanese"),
        pytest.param("Thank you.", id="english"),
        pytest.param("", id="empty"),
        pytest.param("<b>食べたい</b>", id="other tag"),
    ],
)
def test_text_without_a_span_is_unchanged(text: str) -> None:
    assert recolor(text, 2) == text


def test_color_in_another_tag_is_untouched() -> None:
    text = '<b style="color: rgb(1, 2, 3)">x</b>'
    assert recolor(text, 2) == text


def test_spanner_tag_is_not_a_span() -> None:
    text = '<spanner style="color: rgb(1, 2, 3)">x</spanner>'
    assert recolor(text, 2) == text


@pytest.mark.parametrize(
    "value",
    [
        pytest.param("#b19cd9", id="hex"),
        pytest.param("purple", id="name"),
        pytest.param("rgba(177, 156, 217, 0.5)", id="rgba"),
        pytest.param("hsl(260, 45%, 73%)", id="hsl"),
    ],
)
def test_span_with_a_non_rgb_color_is_unchanged(value: str) -> None:
    text = f'<span style="color: {value};"><b>x</b></span>'
    assert recolor(text, 2) == text


def test_span_without_a_style_is_unchanged() -> None:
    text = "<span><b>x</b></span>"
    assert recolor(text, 2) == text


def test_color_text_outside_the_span_is_untouched() -> None:
    text = (
        "The word color: rgb(1, 2, 3) is plain text, and "
        f"{span('this')} is not."
    )
    expected = (
        "The word color: rgb(1, 2, 3) is plain text, and "
        f"{span('this', TYPE_3_COLOR)} is not."
    )
    assert recolor(text, 3) == expected


def test_color_text_inside_the_span_content_is_untouched() -> None:
    text = (
        '<span style="color: rgb(177, 156, 217);">'
        "<b>color: rgb(1, 2, 3)</b></span>"
    )
    expected = (
        f'<span style="color: {TYPE_1_COLOR};">'
        "<b>color: rgb(1, 2, 3)</b></span>"
    )
    assert recolor(text, 1) == expected


# --- invalid pitch types ---------------------------------------------


@pytest.mark.parametrize("pitch_type", [-1, 5])
def test_pitch_type_outside_0_to_4_raises(pitch_type: int) -> None:
    with pytest.raises(ValueError, match="pitch type must be 0 to 4"):
        recolor(japanese(), pitch_type)


def test_invalid_type_raises_even_without_a_span() -> None:
    with pytest.raises(ValueError):
        recolor("no span here", 7)


@pytest.mark.parametrize(
    "pitch_type",
    [
        pytest.param(True, id="bool"),
        pytest.param(1.0, id="float"),
        pytest.param("1", id="string"),
        pytest.param(None, id="none"),
    ],
)
def test_pitch_type_that_is_not_an_int_raises(pitch_type: object) -> None:
    with pytest.raises(ValueError):
        recolor(japanese(), pitch_type)  # type: ignore[arg-type]


@pytest.mark.parametrize("pitch_type", ALL_TYPES)
def test_color_for_returns_the_type_color(pitch_type: int) -> None:
    assert color_for(pitch_type) == PITCH_COLORS[pitch_type]
