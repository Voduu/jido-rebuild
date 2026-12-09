r"""Run the full-dictionary checks on the real JMdict file.

Run this after every JMdict refresh (design doc 4.5):

    pytest -m full_dictionary \
        tests/integration/test_full_dictionary.py -v

The module is marked `full_dictionary`, so a plain `pytest` leaves it
out (the marker is excluded in pyproject.toml's addopts).

The file is found like scripts/parity_check.py finds it:
$JIDO_DATA_DIR/jmdict-eng-3.6.2.json, with ./data as the default. It
is never committed, so in CI the module skips itself.
"""

import os
from collections.abc import Sequence
from pathlib import Path

import pytest
from support.full_dictionary_checks import (
    find_hidden_sense_offenders,
    find_separator_offenders,
)

from jido.lookup.jmdict import Dictionary, load_jmdict

pytestmark = pytest.mark.full_dictionary

DATA_DIR_VARIABLE = "JIDO_DATA_DIR"
DEFAULT_DATA_DIR = Path("data")
DICTIONARY_FILE_NAME = "jmdict-eng-3.6.2.json"

# How many offenders a failure message shows.
OFFENDERS_SHOWN = 20

DICTIONARY_PATH = (
    Path(os.environ.get(DATA_DIR_VARIABLE, DEFAULT_DATA_DIR))
    / DICTIONARY_FILE_NAME
)

if not DICTIONARY_PATH.is_file():
    pytest.skip(
        f"the full JMdict file is not at {DICTIONARY_PATH} "
        f"(set {DATA_DIR_VARIABLE} to the folder that holds it)",
        allow_module_level=True,
    )


@pytest.fixture(scope="module")
def full_dictionary() -> Dictionary:
    return load_jmdict(DICTIONARY_PATH)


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
