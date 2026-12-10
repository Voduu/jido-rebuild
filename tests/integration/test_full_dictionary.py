r"""Run the full-dictionary checks on the real JMdict file.

Run this after every JMdict refresh (design doc 4.5):

    pytest -m full_dictionary \
        tests/integration/test_full_dictionary.py -v

The module is marked `full_dictionary`, so a plain `pytest` leaves it
out (the marker is excluded in pyproject.toml's addopts).

The file is $JIDO_DATA_DIR/jmdict-eng-3.6.2.json, with the data
folder at the repository root as the default, whatever folder pytest
runs from. It is never committed; when it is missing, the fixture
that loads it skips every test.
"""

import os
from collections.abc import Sequence
from pathlib import Path

import pytest
from support.full_dictionary_checks import (
    find_hidden_sense_offenders,
    find_separator_offenders,
    find_unclassified_codes,
)

from jido.lookup.jmdict import Dictionary, load_jmdict

pytestmark = pytest.mark.full_dictionary

DATA_DIR_VARIABLE = "JIDO_DATA_DIR"
# This file is tests/integration/, two folders below the root.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
DICTIONARY_FILE_NAME = "jmdict-eng-3.6.2.json"

# How many offenders a failure message shows.
OFFENDERS_SHOWN = 20


def dictionary_path() -> Path:
    # $JIDO_DATA_DIR keeps its meaning as given (a relative value is
    # still relative to the current folder, as for the script).
    data_dir = Path(os.environ.get(DATA_DIR_VARIABLE, DEFAULT_DATA_DIR))
    return data_dir / DICTIONARY_FILE_NAME


@pytest.fixture(scope="module")
def full_dictionary() -> Dictionary:
    # The skip lives here, not at import: a plain pytest deselects
    # the module by its marker and never reaches this fixture.
    path = dictionary_path()
    if not path.is_file():
        pytest.skip(
            f"the full JMdict file is not at {path} "
            f"(set {DATA_DIR_VARIABLE} to the folder that holds it)"
        )
    return load_jmdict(path)


def failure_message(check: str, offenders: Sequence[object]) -> str:
    shown = "\n".join(
        f"  {offender}" for offender in offenders[:OFFENDERS_SHOWN]
    )
    heading = f"{check}: {len(offenders)} offenders, first {OFFENDERS_SHOWN}:"
    return f"{heading}\n{shown}"


def test_no_gloss_contains_the_sense_separator(
    full_dictionary: Dictionary,
) -> None:
    offenders = find_separator_offenders(full_dictionary)
    assert not offenders, failure_message("separator check", offenders)


def test_hidden_readings_hide_no_sense(full_dictionary: Dictionary) -> None:
    offenders = find_hidden_sense_offenders(full_dictionary)
    assert not offenders, failure_message("twin-rule check", offenders)


def test_every_part_of_speech_code_is_classified(
    full_dictionary: Dictionary,
) -> None:
    # A code with no label and not in NO_LABEL_CODES is new: give it
    # a label in jido.cards.notes or add it to NO_LABEL_CODES.
    offenders = find_unclassified_codes(full_dictionary)
    assert not offenders, failure_message("part-of-speech check", offenders)
