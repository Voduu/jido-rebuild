"""Tests for the field text of a stored Anki field (5.1)."""

import pytest

from jido.field_text import field_text


@pytest.mark.parametrize(
    ("stored", "expected"),
    [
        pytest.param("勉強", "勉強", id="plain"),
        pytest.param("勉強&nbsp;", "勉強", id="trailing-nbsp"),
        pytest.param(
            "to be<br><br>(I am)", "to be (I am)", id="two-line-breaks"
        ),
        # An escaped tag is text, so it stays in the output.
        pytest.param(
            "R&amp;D &lt;lab&gt;", "R&D <lab>", id="escaped-characters"
        ),
        # Design doc 5.1: a tag inside a word becomes a space too.
        pytest.param(
            "熱が<span>ある</span>", "熱が ある", id="tag-inside-a-word"
        ),
        pytest.param("", "", id="empty"),
    ],
)
def test_field_text(stored: str, expected: str) -> None:
    assert field_text(stored) == expected
