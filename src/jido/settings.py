"""Load the settings from jido.toml in the data folder.

The data folder is found through the environment variable
JIDO_DATA_DIR, with ./data as the default in development (design
doc 11.10). jido.toml lives inside it and is read once, when the
program starts (11.7).

Each setting is added in the slice that first needs it. The file
lists every setting of 11.7, so a key the loader does not know yet
is ignored rather than rejected.
"""

import os
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

DATA_DIR_VARIABLE = "JIDO_DATA_DIR"
DEFAULT_DATA_DIR = Path("data")
SETTINGS_FILE_NAME = "jido.toml"

KANJI_MEANINGS_KEY = "kanji_meanings"
# Design doc 9: at most 3 meanings per kanji.
DEFAULT_KANJI_MEANINGS = 3
# A kanji line with no meaning would say nothing.
MINIMUM_KANJI_MEANINGS = 1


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
    Raises SettingsError when the file is not valid TOML or a value
    is invalid.
    """
    path = data_dir / SETTINGS_FILE_NAME
    table = read_toml(path)
    if table is None:
        return Settings()
    kanji_meanings = table.get(KANJI_MEANINGS_KEY, DEFAULT_KANJI_MEANINGS)
    check_kanji_meanings(path, kanji_meanings)
    return Settings(kanji_meanings=kanji_meanings)


def read_toml(path: Path) -> dict[str, object] | None:
    """Return the parsed file, or None when it does not exist.

    TOML files are UTF-8 by definition, so a file that is not valid
    UTF-8 is invalid TOML too.
    """
    try:
        with path.open("rb") as file:
            return tomllib.load(file)
    except FileNotFoundError:
        return None
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        message = f"{path} is not valid TOML: {error}"
        raise SettingsError(message) from error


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
