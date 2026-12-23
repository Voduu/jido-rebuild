"""Write the generation_attempts table (design doc 11.2).

The table is the generation log: one row per sentence attempt. It is
a history, so rows are only added.

The module stores what it is given. The caller decides which attempt
is kept (design doc 6.6), and the CHECK constraints of the table
reject an invalid problem code.
"""

import json
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AttemptRow:
    """One sentence attempt.

    `japanese` and `english` are empty strings when there is no
    sentence. `unknown_words` is None when the attempt was not
    checked and an empty tuple when it was checked and passed.
    `problem` is None when the structure of the reply passed.
    `created_at` is in UTC Unix seconds.
    """

    word: str
    reading: str
    meaning: str
    attempt_number: int
    japanese: str
    english: str
    unknown_words: tuple[str, ...] | None
    kept: bool
    problem: str | None
    prompt_version: str
    model: str
    jmdict_version: str
    created_at: int


def insert_attempts(
    connection: sqlite3.Connection, rows: Sequence[AttemptRow]
) -> None:
    """Insert the rows in the order given, as one transaction.

    A row the table rejects raises sqlite3.IntegrityError, and none
    of the rows is stored. An empty sequence inserts nothing.
    """
    values = [
        (
            row.word,
            row.reading,
            row.meaning,
            row.attempt_number,
            row.japanese,
            row.english,
            unknown_words_json(row.unknown_words),
            int(row.kept),
            row.problem,
            row.prompt_version,
            row.model,
            row.jmdict_version,
            row.created_at,
        )
        for row in rows
    ]
    with connection:
        connection.executemany(
            "INSERT INTO generation_attempts ("
            "word, reading, meaning, attempt_number, japanese, english, "
            "unknown_words, kept, problem, prompt_version, model, "
            "jmdict_version, created_at"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            values,
        )


def unknown_words_json(unknown_words: tuple[str, ...] | None) -> str | None:
    """Return the words as a JSON list, or None when not checked.

    Japanese characters are kept as written instead of as ASCII escapes,
    so the column can be read and searched directly.
    """
    if unknown_words is None:
        return None
    return json.dumps(unknown_words, ensure_ascii=False)
