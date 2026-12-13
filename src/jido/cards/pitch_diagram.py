"""Pitch Type and the pitch accent diagram (design doc 5.1 and 7).

A reading is split into morae; the downstep number and the mora
count give the Pitch Type, and the reading and the downstep give the
SVG for the Pitch Accent field.

The rules and the SVG text follow the reference (jido/pitch.py,
fetch_pitch_accent), so a new card's diagram matches the cards in
the deck:

- A small kana (the small vowels, ゃゅょ, ゎ, and katakana ヵ ヶ)
  joins the mora before it. っ, ー and ん are morae of their own.
- The diagram has one dot per mora plus one for the particle that
  follows the word. The particle's dot is hollow.
- Each mora takes 35 pixels. A small kana is drawn in a smaller font
  just after the kana it joins, and that kana moves 5 pixels left.

A skipped pitch is not handled here: the caller writes type 0 and
an empty diagram (design doc 7).
"""

from html import escape

# ---------------------------------------------------------------------
# Morae
# ---------------------------------------------------------------------

# The kana that join the mora before them. This is the reference's
# list: the small vowels, small ゃゅょ, small ゎ, and katakana ヵ ヶ.
SMALL_KANA = frozenset("ぁぃぅぇぉゃゅょゎァィゥェォャュョヮヵヶ")


def split_morae(reading: str) -> tuple[str, ...]:
    """Return the morae of a kana reading, in order.

    A small kana joins the mora before it, so きょう gives きょ and
    う, and ファン gives ファ and ン. Every other character is a mora
    of its own, including っ, ー and ん. A small kana at the start,
    with no mora before it, is a mora of its own. Hiragana and
    katakana are treated alike.
    """
    morae: list[str] = []
    for character in reading:
        if character in SMALL_KANA and morae:
            morae[-1] += character
        else:
            morae.append(character)
    return tuple(morae)


# ---------------------------------------------------------------------
# Pitch Type
# ---------------------------------------------------------------------

# The Pitch Type values of design doc 5.1. Type 0 (unknown or
# skipped) is written by the caller and never returned here.
HEIBAN = 1
ATAMADAKA = 2
NAKADAKA = 3
ODAKA = 4

# The downstep numbers with a type of their own.
HEIBAN_DOWNSTEP = 0
ATAMADAKA_DOWNSTEP = 1

MINIMUM_MORA_COUNT = 1


def pitch_type(downstep: int, mora_count: int) -> int:
    """Return the Pitch Type for a downstep and a mora count.

    0 is heiban and 1 atamadaka, also for a word of one mora. A
    downstep on the last mora of a longer word is odaka, and one in
    between nakadaka. Raises ValueError when the mora count is below
    1 or the downstep is negative or larger than the mora count.
    """
    check_downstep(downstep, mora_count)
    if downstep == HEIBAN_DOWNSTEP:
        return HEIBAN
    if downstep == ATAMADAKA_DOWNSTEP:
        return ATAMADAKA
    if downstep == mora_count:
        return ODAKA
    return NAKADAKA


def check_downstep(downstep: int, mora_count: int) -> None:
    """Raise ValueError unless the downstep fits the mora count."""
    if mora_count < MINIMUM_MORA_COUNT:
        message = f"a word has at least one mora, found {mora_count}"
        raise ValueError(message)
    if not HEIBAN_DOWNSTEP <= downstep <= mora_count:
        message = (
            f"the downstep must be from {HEIBAN_DOWNSTEP} to the mora "
            f"count {mora_count}, found {downstep}"
        )
        raise ValueError(message)


def is_high(position: int, downstep: int) -> bool:
    """Return whether the dot at a position is high.

    Positions count from 0 over the morae and then the particle.
    Heiban starts low and stays high, including the particle.
    Atamadaka starts high and drops after the first mora. Otherwise
    the pitch starts low, is high from the second mora through the
    downstep mora, and drops after it.
    """
    if downstep == HEIBAN_DOWNSTEP:
        return position > 0
    if downstep == ATAMADAKA_DOWNSTEP:
        return position == 0
    return 1 <= position <= downstep - 1


# ---------------------------------------------------------------------
# The SVG
# ---------------------------------------------------------------------

# Horizontal layout, in pixels. Every mora and the particle take one
# step; dots and lines start at the first dot's centre.
MORA_STEP = 35
FIRST_KANA_X = 5
FIRST_DOT_X = 16
# A kana followed by a small kana moves left, and the small kana
# sits this far right of the moved kana.
JOINED_KANA_SHIFT = 5
SMALL_KANA_OFFSET = 17
# The reference never drew more than one small kana in a mora; a
# further one is placed this far right of the previous one.
EXTRA_SMALL_KANA_OFFSET = 14
# The width is the last dot's centre plus this margin.
WIDTH_MARGIN = 16

# Vertical layout.
HEIGHT = 75
KANA_Y = "67.5"
HIGH_Y = 5
LOW_Y = 30
NORMAL_FONT_SIZE = 20
SMALL_FONT_SIZE = 14

DOT_RADIUS = "5"
HOLLOW_RADIUS = "3.25"
DOT_FILL = "#000"
HOLLOW_FILL = "#fff"


def pitch_svg(reading: str, downstep: int) -> str:
    """Return the Pitch Accent diagram for a reading and a downstep.

    The SVG holds the kana along the bottom, one connecting line per
    step, and one dot per mora plus a hollow dot for the particle,
    in that order, as the reference wrote it. Raises ValueError for
    an empty reading or a downstep that does not fit (pitch_type).
    """
    morae = split_morae(reading)
    check_downstep(downstep, len(morae))
    heights = [
        is_high(position, downstep) for position in range(len(morae) + 1)
    ]
    width = FIRST_DOT_X + MORA_STEP * (len(heights) - 1) + WIDTH_MARGIN
    return (
        f'<svg class="pitch" width="{width}px" height="{HEIGHT}px" '
        f'viewBox="0 0 {width} {HEIGHT}">'
        + kana_elements(morae)
        + line_elements(heights)
        + dot_elements(heights)
        + "</svg>"
    )


def kana_elements(morae: tuple[str, ...]) -> str:
    """Return the text elements for the kana, one mora per step."""
    elements = []
    for index, mora in enumerate(morae):
        x = FIRST_KANA_X + MORA_STEP * index
        first, smalls = mora[0], mora[1:]
        if not smalls:
            elements.append(text_element(x, NORMAL_FONT_SIZE, first))
            continue
        x -= JOINED_KANA_SHIFT
        elements.append(text_element(x, NORMAL_FONT_SIZE, first))
        x += SMALL_KANA_OFFSET
        for small in smalls:
            elements.append(text_element(x, SMALL_FONT_SIZE, small))
            x += EXTRA_SMALL_KANA_OFFSET
    return "".join(elements)


def text_element(x: int, font_size: int, character: str) -> str:
    """Return one text element of the kana row."""
    return (
        f'<text x="{x}" y="{KANA_Y}" style="font-size:{font_size}px;'
        f'font-family:sans-serif;fill:#000;">{escape(character)}</text>'
    )


def line_elements(heights: list[bool]) -> str:
    """Return a path from each dot to the next."""
    elements = []
    for index in range(len(heights) - 1):
        x = FIRST_DOT_X + MORA_STEP * index
        start_y = dot_y(heights[index])
        rise = dot_y(heights[index + 1]) - start_y
        elements.append(
            f'<path d="m {x},{start_y} {MORA_STEP},{rise}" '
            'style="fill:none;stroke:#000;stroke-width:1.5;"></path>'
        )
    return "".join(elements)


def dot_elements(heights: list[bool]) -> str:
    """Return the dots; the last one gets a white centre on top."""
    elements = []
    for index, high in enumerate(heights):
        x = FIRST_DOT_X + MORA_STEP * index
        y = dot_y(high)
        elements.append(circle_element(DOT_RADIUS, x, y, DOT_FILL))
    last_x = FIRST_DOT_X + MORA_STEP * (len(heights) - 1)
    last_y = dot_y(heights[-1])
    elements.append(circle_element(HOLLOW_RADIUS, last_x, last_y, HOLLOW_FILL))
    return "".join(elements)


def circle_element(radius: str, x: int, y: int, fill: str) -> str:
    """Return one circle element."""
    return (
        f'<circle r="{radius}" cx="{x}" cy="{y}" '
        f'style="opacity:1;fill:{fill};"></circle>'
    )


def dot_y(high: bool) -> int:
    """Return the vertical position of a high or low dot."""
    return HIGH_Y if high else LOW_Y
