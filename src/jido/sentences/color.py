"""The pitch color of the highlighted spans (design doc 5.1, 6.9).

The model always writes its spans in the type-0 color, and the code
sets the final color after generation, once the card's Pitch Type is
known. `recolor` finds each `color: rgb(...)` declaration in the
style attribute of a span tag and replaces the rgb value with the
color of the Pitch Type. Any spacing inside `rgb(...)` is accepted,
because the reference's exact-string swap failed when the model
wrote `rgb(177,156,217)`, and any rgb color is replaced, so a
sentence can be recolored again after its Pitch Type changes.

The module is pure and imports nothing Japanese-specific.
"""

import re

# The color for each Pitch Type (design doc 5.1).
TYPE_0_COLOR = "rgb(177, 156, 217)"  # 0: unknown or skipped
TYPE_1_COLOR = "rgb(141, 211, 111)"  # 1: heiban
TYPE_2_COLOR = "rgb(255, 105, 97)"  # 2: atamadaka
TYPE_3_COLOR = "rgb(111, 168, 220)"  # 3: nakadaka
TYPE_4_COLOR = "rgb(255, 179, 71)"  # 4: odaka

PITCH_COLORS = {
    0: TYPE_0_COLOR,
    1: TYPE_1_COLOR,
    2: TYPE_2_COLOR,
    3: TYPE_3_COLOR,
    4: TYPE_4_COLOR,
}

# An opening span tag, up to its closing bracket. The model writes
# no ">" inside an attribute value.
SPAN_TAG = re.compile(r"<span\b[^>]*>")

# The style attribute inside a span tag, quoted with double or single
# quotes. Group "opening" runs up to and including the opening quote,
# and group "value" is the text between the quotes. DOTALL lets the
# value run over a line break.
STYLE_ATTRIBUTE = re.compile(
    r"""(?P<opening>(?<![\w-])style\s*=\s*(?P<quote>["']))"""
    r"""(?P<value>.*?)(?P=quote)""",
    re.DOTALL,
)

# A color declaration with an rgb value inside a style attribute.
# The lookbehind keeps background-color and border-color out: the
# property name must not follow a letter, digit or hyphen. Group
# "name" is everything before the value, kept as written.
COLOR_DECLARATION = re.compile(r"(?P<name>(?<![\w-])color\s*:\s*)rgb\([^)]*\)")


def recolor(text: str, pitch_type: int) -> str:
    """Return the text with every span color set for the Pitch Type.

    Only the rgb value of a `color` declaration inside a span tag's
    style attribute changes; everything else, including text outside
    the tags, comes back as it was. Text without a span, and a span
    whose color is not an rgb value, is returned unchanged. Applying
    the function twice with the same type gives the same text.

    Raise ValueError when pitch_type is not one of 0 to 4.
    """
    color = color_for(pitch_type)

    def recolor_declaration(match: re.Match[str]) -> str:
        return match.group("name") + color

    def recolor_style(match: re.Match[str]) -> str:
        value = COLOR_DECLARATION.sub(
            recolor_declaration, match.group("value")
        )
        return match.group("opening") + value + match.group("quote")

    def recolor_tag(match: re.Match[str]) -> str:
        return STYLE_ATTRIBUTE.sub(recolor_style, match.group(0))

    return SPAN_TAG.sub(recolor_tag, text)


def color_for(pitch_type: int) -> str:
    """Return the span color of the Pitch Type.

    Raise ValueError when pitch_type is not an int from 0 to 4. A bool
    is refused too, although Python counts True as 1.
    """
    is_int = isinstance(pitch_type, int) and not isinstance(pitch_type, bool)
    if not is_int or pitch_type not in PITCH_COLORS:
        raise ValueError(f"pitch type must be 0 to 4, got {pitch_type!r}")
    return PITCH_COLORS[pitch_type]
