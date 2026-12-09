"""Load the settings from jido.toml in the data folder.

The data folder is found through the environment variable
JIDO_DATA_DIR, with ./data as the default in development (design
doc 11.10). jido.toml lives inside it and is read once, when the
program starts (11.7).

Each setting is added in the slice that first needs it. The file
lists every setting of 11.7, so every key of 11.7 is accepted, even
one the loader does not use yet. A key outside 11.7 is rejected, so
a misspelled key does not silently fall back to its default.
"""

import os
import stat
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

DATA_DIR_VARIABLE = "JIDO_DATA_DIR"
DEFAULT_DATA_DIR = Path("data")
SETTINGS_FILE_NAME = "jido.toml"
# Read as UTF-8 with an optional byte-order mark, which some Windows
# editors write at the start of the file.
SETTINGS_FILE_ENCODING = "utf-8-sig"

KANJI_MEANINGS_KEY = "kanji_meanings"
# Design doc 9: at most 3 meanings per kanji.
DEFAULT_KANJI_MEANINGS = 3
# A kanji line with no meaning would say nothing.
MINIMUM_KANJI_MEANINGS = 1

# Every top-level key of design doc 11.7. Only kanji_meanings is
# used so far; the others are accepted until their slice reads them.
KNOWN_KEYS = frozenset(
    {
        "window_days",
        "sentence_retries",
        "worker_count",
        "continue_every",
        "deck_name",
        "input_delimiter",
        KANJI_MEANINGS_KEY,
        "audio_retries",
        "audio_first_wait_seconds",
        "model",
        "max_tokens",
        "voice",
        "timezone",
    }
)


class SettingsError(ValueError):
    """jido.toml cannot be read, or one of its values is invalid."""


@dataclass(frozen=True, slots=True)
class Settings:
    """The settings the program uses, with their defaults.

    `kanji_meanings` is the most meanings shown per kanji in the
    kanji info block (design doc 9).
    """

    kanji_meanings: int = DEFAULT_KANJI_MEANINGS


def resolve_data_dir(environ: Mapping[str, str] | None = None) -> Path:
    """Return the data folder from JIDO_DATA_DIR, or ./data.

    An unset or empty variable gives the default. `environ` stands
    in for os.environ, so a test can pass its own mapping; None
    reads the real environment.
    """
    if environ is None:
        environ = os.environ
    value = environ.get(DATA_DIR_VARIABLE, "")
    if not value:
        return DEFAULT_DATA_DIR
    return Path(value)


def load_settings(data_dir: Path) -> Settings:
    """Return the settings in data_dir/jido.toml.

    A missing file gives the defaults, and so does a missing key.
    Raises SettingsError when the data folder does not exist or is
    not a folder, when the file cannot be read or is not valid TOML,
    when it has a key outside design doc 11.7, or when a value is
    invalid.
    """
    check_data_dir(data_dir)
    path = data_dir / SETTINGS_FILE_NAME
    table = read_toml(path)
    if table is None:
        return Settings()
    check_known_keys(path, table)
    kanji_meanings = table.get(KANJI_MEANINGS_KEY, DEFAULT_KANJI_MEANINGS)
    check_kanji_meanings(path, kanji_meanings)
    return Settings(kanji_meanings=kanji_meanings)


def check_data_dir(data_dir: Path) -> None:
    """Raise SettingsError unless data_dir is an existing folder.

    A wrong JIDO_DATA_DIR would otherwise look like a folder without
    jido.toml and quietly give the defaults. stat() is called
    directly, because Path.exists and Path.is_dir let errors such as
    a PermissionError escape instead of returning False.
    """
    try:
        status = data_dir.stat()
    except (FileNotFoundError, NotADirectoryError) as error:
        # NotADirectoryError: a part of the path above it is a file.
        # The hint names both fixes, because the default ./data is
        # used when the variable is not set.
        message = (
            f"the data folder {data_dir} does not exist "
            f"(set {DATA_DIR_VARIABLE} or create it)"
        )
        raise SettingsError(message) from error
    except OSError as error:
        message = f"cannot read {data_dir}: {os_error_reason(error)}"
        raise SettingsError(message) from error
    if not stat.S_ISDIR(status.st_mode):
        message = (
            f"the data folder {data_dir} is not a folder "
            f"(check {DATA_DIR_VARIABLE})"
        )
        raise SettingsError(message)


def os_error_reason(error: OSError) -> str:
    """Return the reason text of an OSError for a message.

    strerror is None for an OSError raised without an errno, and the
    message would then end in "None".
    """
    return error.strerror or str(error)


def read_toml(path: Path) -> dict[str, object] | None:
    """Return the parsed file, or None when it does not exist.

    TOML files are UTF-8 by definition, so a file that is not valid
    UTF-8 is invalid TOML too. A leading byte-order mark is skipped.
    """
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError as error:
        message = f"cannot read {path}: {os_error_reason(error)}"
        raise SettingsError(message) from error
    try:
        return tomllib.loads(data.decode(SETTINGS_FILE_ENCODING))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        message = f"{path} is not valid TOML: {error}"
        raise SettingsError(message) from error


def check_known_keys(path: Path, table: Mapping[str, object]) -> None:
    """Raise SettingsError if a top-level key is not in KNOWN_KEYS.

    A table such as [extra] is a top-level key too, so it is
    rejected the same way.
    """
    unknown = sorted(set(table) - KNOWN_KEYS)
    if not unknown:
        return
    message = (
        f"{path}: unknown keys: {', '.join(unknown)}. "
        f"The known keys are: {', '.join(sorted(KNOWN_KEYS))}"
    )
    raise SettingsError(message)


def check_kanji_meanings(path: Path, value: object) -> None:
    """Raise SettingsError unless the value is an integer of 1 or more.

    bool is a subclass of int in Python (True == 1), so it is
    rejected by name.
    """
    is_integer = isinstance(value, int) and not isinstance(value, bool)
    if is_integer and value >= MINIMUM_KANJI_MEANINGS:
        return
    message = (
        f"{path}: {KANJI_MEANINGS_KEY} must be an integer of "
        f"{MINIMUM_KANJI_MEANINGS} or more, found {value!r}"
    )
    raise SettingsError(message)
