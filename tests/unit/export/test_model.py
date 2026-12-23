"""Tests for the genanki note type "Jido Model"."""

import re

import pytest

from jido.export.model import (
    CARD_1_NAME,
    CARD_2_NAME,
    MODEL_ID,
    MODEL_NAME,
    build_model,
)
from jido.export.template_files import (
    CARD1_BACK_FILE_NAME,
    CARD1_FRONT_FILE_NAME,
    CARD2_BACK_FILE_NAME,
    CARD2_FRONT_FILE_NAME,
    MODEL_CSS_FILE_NAME,
    load_template_text,
)

# Design doc 5.1, written out here so that a change to the constant
# in model.py does not change what the test expects.
TEN_FIELDS_OF_5_1 = [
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
]

# Template name -> (front file, back file).
TEMPLATE_FILES = {
    CARD_1_NAME: (CARD1_FRONT_FILE_NAME, CARD1_BACK_FILE_NAME),
    CARD_2_NAME: (CARD2_FRONT_FILE_NAME, CARD2_BACK_FILE_NAME),
}

TEMPLATE_FILE_NAMES = [
    CARD1_FRONT_FILE_NAME,
    CARD1_BACK_FILE_NAME,
    CARD2_FRONT_FILE_NAME,
    CARD2_BACK_FILE_NAME,
]

# Any {{...}} tag of an Anki template.
TAG_PATTERN = re.compile(r"\{\{(.*?)\}\}")
# The section markers that can open a tag: {{#F}}, {{/F}}, {{^F}}.
SECTION_MARKERS = "#/^"


def field_name_of_tag(tag: str) -> str:
    # {{#Pitch Type}} -> Pitch Type; {{furigana:Reading}} -> Reading.
    name = tag.strip().lstrip(SECTION_MARKERS)
    return name.rsplit(":", 1)[-1].strip()


def test_model_id_is_the_reference_id() -> None:
    assert MODEL_ID == 1098463829
    assert build_model().model_id == 1098463829


def test_model_name_is_jido_model() -> None:
    assert MODEL_NAME == "Jido Model"
    assert build_model().name == "Jido Model"


def test_field_names_are_the_ten_of_5_1_in_order() -> None:
    names = [field["name"] for field in build_model().fields]
    assert names == TEN_FIELDS_OF_5_1


def test_template_names_are_card_1_and_card_2() -> None:
    names = [template["name"] for template in build_model().templates]
    assert names == ["Card 1", "Card 2"]


def test_templates_and_css_are_the_shipped_file_texts() -> None:
    model = build_model()
    for template in model.templates:
        front_file, back_file = TEMPLATE_FILES[template["name"]]
        assert template["qfmt"] == load_template_text(front_file)
        assert template["afmt"] == load_template_text(back_file)
    assert model.css == load_template_text(MODEL_CSS_FILE_NAME)


@pytest.mark.parametrize("file_name", TEMPLATE_FILE_NAMES)
def test_template_references_only_the_ten_fields(file_name: str) -> None:
    tags = TAG_PATTERN.findall(load_template_text(file_name))
    # Every template file has at least one field reference, so an
    # empty list would mean the pattern is broken.
    assert tags
    unknown = [
        tag for tag in tags if field_name_of_tag(tag) not in TEN_FIELDS_OF_5_1
    ]
    assert unknown == []
