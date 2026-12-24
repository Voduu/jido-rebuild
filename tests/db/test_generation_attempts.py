"""Tests for the generation log table (design doc 11.2)."""

import json
import sqlite3
from dataclasses import replace

import pytest

from jido.db.generation_attempts import AttemptRow, insert_attempts

REJECTED = AttemptRow(
    word="目指す",
    reading="めざす",
    meaning="to aim at; to aim for",
    attempt_number=1,
    japanese="<span>目指す</span>目標を達成する。",
    english="I <span>aim</span> to reach the goal.",
    unknown_words=("達成", "目標"),
    kept=False,
    problem="no_span",
    prompt_version="v4",
    model="claude-sonnet-5-5",
    jmdict_version="3.6.2 (2026-11-23)",
    created_at=1_766_500_000,
)
# Every column differs from REJECTED, so a swapped column shows.
KEPT = AttemptRow(
    word="登山",
    reading="とざん",
    meaning="mountain climbing",
    attempt_number=2,
    japanese="<span>登山</span>が好きです。",
    english="I like <span>mountain climbing</span>.",
    unknown_words=(),
    kept=True,
    problem=None,
    prompt_version="v5",
    model="claude-opus-5-5",
    jmdict_version="3.6.3 (2026-11-30)",
    created_at=1_766_500_007,
)


def count_rows(connection: sqlite3.Connection) -> int:
    query = "SELECT COUNT(*) FROM generation_attempts"
    return connection.execute(query).fetchone()[0]


def test_rows_are_inserted_in_order(database: sqlite3.Connection) -> None:
    insert_attempts(database, [REJECTED, KEPT])
    rows = database.execute(
        "SELECT id, word, reading, meaning, attempt_number, japanese, "
        "english, unknown_words, kept, problem, prompt_version, model, "
        "jmdict_version, created_at FROM generation_attempts ORDER BY id"
    )
    assert rows.fetchall() == [
        (
            1,
            "目指す",
            "めざす",
            "to aim at; to aim for",
            1,
            "<span>目指す</span>目標を達成する。",
            "I <span>aim</span> to reach the goal.",
            '["達成", "目標"]',
            0,
            "no_span",
            "v4",
            "claude-sonnet-5-5",
            "3.6.2 (2026-11-23)",
            1_766_500_000,
        ),
        (
            2,
            "登山",
            "とざん",
            "mountain climbing",
            2,
            "<span>登山</span>が好きです。",
            "I like <span>mountain climbing</span>.",
            "[]",
            1,
            None,
            "v5",
            "claude-opus-5-5",
            "3.6.3 (2026-11-30)",
            1_766_500_007,
        ),
    ]


def test_unknown_words_are_stored_as_null_or_a_json_list(
    database: sqlite3.Connection,
) -> None:
    insert_attempts(
        database,
        [
            replace(KEPT, unknown_words=None),
            replace(KEPT, unknown_words=()),
            replace(KEPT, unknown_words=("猫", "犬")),
        ],
    )
    rows = database.execute(
        "SELECT unknown_words FROM generation_attempts ORDER BY id"
    )
    not_checked, passed, rejected = [value for (value,) in rows]
    assert not_checked is None
    assert passed == "[]"
    assert json.loads(rejected) == ["猫", "犬"]
    # The characters themselves, not \u escapes.
    assert rejected == '["猫", "犬"]'


def test_api_error_row_without_a_sentence_is_accepted(
    database: sqlite3.Connection,
) -> None:
    failed_call = replace(
        KEPT,
        japanese="",
        english="",
        unknown_words=None,
        problem="api_error",
    )
    insert_attempts(database, [failed_call])
    rows = database.execute(
        "SELECT japanese, english, problem FROM generation_attempts"
    )
    assert rows.fetchall() == [("", "", "api_error")]


def test_invalid_problem_code_rolls_back_the_batch(
    database: sqlite3.Connection,
) -> None:
    invalid = replace(KEPT, problem="bogus")
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        insert_attempts(database, [REJECTED, invalid])
    assert count_rows(database) == 0


def test_empty_sequence_inserts_nothing(
    database: sqlite3.Connection,
) -> None:
    insert_attempts(database, [])
    assert count_rows(database) == 0
