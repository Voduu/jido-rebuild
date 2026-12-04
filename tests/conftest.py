"""Fixtures shared by all test folders."""

from pathlib import Path

import pytest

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

    The Dictionary is frozen, so sharing it between tests is safe.
    """
    return load_jmdict(jmdict_extract_path)
