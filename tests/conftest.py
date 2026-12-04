"""Fixtures shared by all test folders."""

from pathlib import Path

import pytest

from jido.lookup.index import LookupIndexes, build_indexes
from jido.lookup.jmdict import Dictionary, load_jmdict

PROJECT_ROOT = Path(__file__).resolve().parents[1]
JMDICT_EXTRACT_PATH = (
    PROJECT_ROOT / "tests" / "fixtures" / "jmdict-extract.json"
)


@pytest.fixture(scope="session")
def jmdict_extract_path() -> Path:
    """Return the path of the committed JMdict test extract."""
    return JMDICT_EXTRACT_PATH


@pytest.fixture(scope="session")
def jmdict_extract(jmdict_extract_path: Path) -> Dictionary:
    """Return the extract, loaded once for the whole test session.

    The Dictionary consists of frozen dataclasses and tuples, but its
    internal mappings (`tags` and `entries_by_id`) are ordinary dicts,
    and so are the mappings of the lookup indexes built from it. The
    fixture is shared by the whole session, so tests must not modify
    any of them.
    """
    return load_jmdict(jmdict_extract_path)


@pytest.fixture(scope="session")
def jmdict_extract_indexes(jmdict_extract: Dictionary) -> LookupIndexes:
    """Return the lookup indexes of the extract, built once.

    The same rule as for `jmdict_extract` applies: tests must not
    modify the mappings.
    """
    return build_indexes(jmdict_extract)
