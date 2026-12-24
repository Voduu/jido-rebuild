"""Open a connection to the SQLite database (design doc 11.4).

Each thread opens its own connection with open_connection, so there
is no pool. The database runs in WAL mode, which allows one writer
at a time; the others wait up to the busy timeout.

One write is one short transaction (one attempt row, or one
snapshot). Callers use `with connection:` for it, which commits at
the end of the block and rolls back when the block raises. It does
not close the connection.
"""

import sqlite3
from pathlib import Path

# Design doc 11.4: how long a connection waits for another writer.
BUSY_TIMEOUT_SECONDS = 5
MILLISECONDS_PER_SECOND = 1000


def open_connection(path: Path | str) -> sqlite3.Connection:
    """Return a new connection to the database at path.

    A missing file is created. ":memory:" gives a new in-memory
    database, which has no WAL mode: SQLite keeps its journal mode
    at "memory" and raises no error.
    """
    connection = sqlite3.connect(path, timeout=BUSY_TIMEOUT_SECONDS)
    busy_timeout = BUSY_TIMEOUT_SECONDS * MILLISECONDS_PER_SECOND
    connection.execute(f"PRAGMA busy_timeout = {busy_timeout}")
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    return connection
