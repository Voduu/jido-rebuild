"""Apply the numbered SQL files in migrations/ (design doc 11.9).

The number of the last applied script is the database's own
PRAGMA user_version, so no extra table exists. A script must not
hold BEGIN, COMMIT or ROLLBACK, because apply_script puts it in a
transaction of its own.
"""

import re
import sqlite3
from contextlib import closing
from pathlib import Path

MIGRATION_SUFFIX = ".sql"
LEADING_DIGITS = re.compile(r"[0-9]+")


class MigrationError(Exception):
    """A migration file has a name without a leading number."""


def apply_migrations(
    connection: sqlite3.Connection,
    migrations_dir: Path,
    backup_folder: Path | None = None,
) -> list[int]:
    """Apply every script newer than the database, in numeric order.

    Returns the numbers of the applied scripts. The connection comes
    from open_connection and has no open transaction. A script that
    fails raises its sqlite3 error and leaves the database as the
    script before it left it.

    With a backup_folder, which must exist, a file database is backed
    up before each script. An in-memory database is never backed up.
    """
    current_version = read_version(connection)
    applied = []
    for number, script_path in numbered_scripts(migrations_dir):
        if number <= current_version:
            continue
        if backup_folder is not None:
            back_up_database(connection, backup_folder, number)
        apply_script(connection, script_path, number)
        applied.append(number)
    return applied


def read_version(connection: sqlite3.Connection) -> int:
    """Return PRAGMA user_version, which is 0 in a new database."""
    return connection.execute("PRAGMA user_version").fetchone()[0]


def numbered_scripts(migrations_dir: Path) -> list[tuple[int, Path]]:
    """Return the SQL files with their numbers, in numeric order.

    Every name is checked before any script runs. Files with another
    suffix are not migrations and are skipped.
    """
    scripts = [
        (migration_number(path), path)
        for path in migrations_dir.iterdir()
        if path.suffix == MIGRATION_SUFFIX
    ]
    return sorted(scripts)


def migration_number(script_path: Path) -> int:
    """Return the number a migration file name starts with."""
    match = LEADING_DIGITS.match(script_path.name)
    if match is None:
        message = f"{script_path}: a migration file name starts with a number"
        raise MigrationError(message)
    return int(match.group())


def apply_script(
    connection: sqlite3.Connection, script_path: Path, number: int
) -> None:
    """Run one script and set the version, as one transaction.

    executescript commits an open transaction before it starts, so a
    BEGIN run before it would be lost. The BEGIN is therefore the
    first statement of the script text itself. The transaction is
    still open when executescript returns, and the version, which is
    part of the database file, joins it. The with block then commits,
    or rolls everything back on an error.
    """
    script = script_path.read_text(encoding="utf-8")
    with connection:
        connection.executescript(f"BEGIN IMMEDIATE;\n{script}")
        # A PRAGMA takes no ? parameters; number is an int.
        connection.execute(f"PRAGMA user_version = {number}")


def back_up_database(
    connection: sqlite3.Connection, backup_folder: Path, number: int
) -> None:
    """Back up the database before the script with this number.

    SQLite's backup function is used and never a file copy, because
    WAL mode keeps recent writes in a separate file. A backup left by
    an earlier failed run of the same script is replaced.
    """
    database_name = database_file_name(connection)
    if database_name is None:
        return
    backup_path = backup_folder / f"{database_name}.before-{number}.bak"
    backup_path.unlink(missing_ok=True)
    with closing(sqlite3.connect(backup_path)) as backup:
        connection.backup(backup)


def database_file_name(connection: sqlite3.Connection) -> str | None:
    """Return the database's file name, or None for an in-memory one."""
    for _, schema_name, file_path in connection.execute(
        "PRAGMA database_list"
    ):
        if schema_name == "main" and file_path:
            return Path(file_path).name
    return None
