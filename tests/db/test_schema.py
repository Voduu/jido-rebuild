"""Tests for the constraints of 001_create_tables.sql (11.2)."""

import sqlite3

import pytest


def insert_attempt(
    connection: sqlite3.Connection,
    *,
    kept: int = 1,
    problem: str | None = None,
    unknown_words: str | None = "[]",
) -> None:
    with connection:
        connection.execute(
            "INSERT INTO generation_attempts ("
            "word, reading, meaning, attempt_number, japanese, english, "
            "unknown_words, kept, problem, prompt_version, model, "
            "jmdict_version, created_at"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "目指す",
                "めざす",
                "to aim at; to aim for",
                1,
                "",
                "",
                unknown_words,
                kept,
                problem,
                "v5",
                "claude-sonnet-5-5",
                "3.6.2 (2026-11-23)",
                1_766_500_000,
            ),
        )


def insert_known_word(connection: sqlite3.Connection, note_id: int) -> None:
    with connection:
        connection.execute(
            "INSERT INTO known_words VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                note_id,
                "Jido Model",
                "食べる",
                "たべる",
                "to eat",
                1,
                1_766_500_000,
            ),
        )


def test_kept_outside_0_and_1_is_rejected(
    database: sqlite3.Connection,
) -> None:
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        insert_attempt(database, kept=2)


def test_unknown_problem_code_is_rejected(
    database: sqlite3.Connection,
) -> None:
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        insert_attempt(database, problem="bogus")


@pytest.mark.parametrize(
    "problem",
    [None, "invalid_json", "missing_field", "no_span", "api_error"],
)
def test_null_and_the_four_problem_codes_are_accepted(
    database: sqlite3.Connection, problem: str | None
) -> None:
    insert_attempt(database, problem=problem)
    rows = database.execute("SELECT problem FROM generation_attempts")
    assert rows.fetchall() == [(problem,)]


def test_null_unknown_words_is_accepted(
    database: sqlite3.Connection,
) -> None:
    insert_attempt(database, unknown_words=None)
    rows = database.execute("SELECT unknown_words FROM generation_attempts")
    assert rows.fetchall() == [(None,)]


def test_second_known_word_with_the_same_note_id_is_rejected(
    database: sqlite3.Connection,
) -> None:
    insert_known_word(database, 1704067200000)
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        insert_known_word(database, 1704067200000)
    rows = database.execute("SELECT note_id FROM known_words")
    assert rows.fetchall() == [(1704067200000,)]
