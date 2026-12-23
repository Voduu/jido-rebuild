"""Build the genanki note type "Jido Model" (design doc 5.1-5.3).

The ID, the name, the field names and their order, and the template
names stay fixed, so Anki matches the package's note type with the
existing one on import and creates no second note type (5.3). The
template and CSS text comes from the files shipped in
`jido/templates/` (5.2). A missing file raises, with no fallback.
"""

import genanki

from .template_files import (
    CARD1_BACK_FILE_NAME,
    CARD1_FRONT_FILE_NAME,
    CARD2_BACK_FILE_NAME,
    CARD2_FRONT_FILE_NAME,
    MODEL_CSS_FILE_NAME,
    load_template_text,
)

# Design doc 5.3: the reference's note type ID, kept so that Anki
# matches the note type on import.
MODEL_ID = 1098463829
MODEL_NAME = "Jido Model"

# Design doc 5.1: the ten fields, in this order. A change to a name
# or to the order stops existing cards from updating on import (5.3).
FIELD_NAMES = (
    "Expression",
    "Meaning",
    "Reading",
    "Sentence",
    "Sentence Meaning",
    "Pitch Accent",
    "Pitch Type",
    "Audio",
    "Sentence Audio",
    "Notes",
)

# Design doc 5.2: recognition (Card 1) and audio (Card 2).
CARD_1_NAME = "Card 1"
CARD_2_NAME = "Card 2"


def build_model() -> genanki.Model:
    """Return the "Jido Model" note type built from the shipped files.

    Raises FileNotFoundError when a template or CSS file is missing.
    """
    fields = [{"name": name} for name in FIELD_NAMES]
    templates = [
        {
            "name": CARD_1_NAME,
            "qfmt": load_template_text(CARD1_FRONT_FILE_NAME),
            "afmt": load_template_text(CARD1_BACK_FILE_NAME),
        },
        {
            "name": CARD_2_NAME,
            "qfmt": load_template_text(CARD2_FRONT_FILE_NAME),
            "afmt": load_template_text(CARD2_BACK_FILE_NAME),
        },
    ]
    css = load_template_text(MODEL_CSS_FILE_NAME)
    return genanki.Model(
        MODEL_ID, MODEL_NAME, fields=fields, templates=templates, css=css
    )
