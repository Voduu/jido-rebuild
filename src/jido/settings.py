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
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DATA_DIR_VARIABLE = "JIDO_DATA_DIR"
DEFAULT_DATA_DIR = Path("data")
SETTINGS_FILE_NAME = "jido.toml"
# Read as UTF-8 with an optional byte-order mark, which some Windows
# editors write at the start of the file.
SETTINGS_FILE_ENCODING = "utf-8-sig"

WINDOW_DAYS_KEY = "window_days"
# Design doc 11.7: the length of the recent-words window (6.5).
DEFAULT_WINDOW_DAYS = 14
# 0 turns the recent-words window off (6.5).
MINIMUM_WINDOW_DAYS = 0

WORKER_COUNT_KEY = "worker_count"
# Design doc 11.7: the number of generation workers (6.14).
DEFAULT_WORKER_COUNT = 10
# Without a worker no card would be generated.
MINIMUM_WORKER_COUNT = 1

DECK_NAME_KEY = "deck_name"
# Design doc 11.7: the default deck name in the .apkg (13.1). The
# colon is the full-width colon U+FF1A.
DEFAULT_DECK_NAME = "日本語：単語"

KANJI_MEANINGS_KEY = "kanji_meanings"
# Design doc 9: at most 3 meanings per kanji.
DEFAULT_KANJI_MEANINGS = 3
# A kanji line with no meaning would say nothing.
MINIMUM_KANJI_MEANINGS = 1

AUDIO_RETRIES_KEY = "audio_retries"
# Design doc 11.7: retries after the first attempt (8).
DEFAULT_AUDIO_RETRIES = 3
# No retry at all is allowed: the first attempt is then the only one.
MINIMUM_AUDIO_RETRIES = 0

AUDIO_FIRST_WAIT_SECONDS_KEY = "audio_first_wait_seconds"
# Design doc 11.7: the first wait, which doubles on each retry (8).
DEFAULT_AUDIO_FIRST_WAIT_SECONDS = 1.0

MODEL_KEY = "model"
# Design doc 11.7: the Claude model that writes the sentences.
DEFAULT_MODEL = "claude-sonnet-5-5"

MAX_TOKENS_KEY = "max_tokens"
# Design doc 11.7: the most output tokens of one sentence reply.
DEFAULT_MAX_TOKENS = 4000
# A reply needs at least one token.
MINIMUM_MAX_TOKENS = 1

VOICE_KEY = "voice"
# Design doc 11.7: the Azure voice that speaks the audio.
DEFAULT_VOICE = "ja-JP-NanamiNeural"

TIMEZONE_KEY = "timezone"
# Design doc 11.7: the time zone of the times shown in the logs (11.2).
DEFAULT_TIMEZONE = "America/Los_Angeles"

# Every top-level key of design doc 11.7. sentence_retries,
# continue_every and input_delimiter are not used yet; they are
# accepted until their slice reads them.
KNOWN_KEYS = frozenset(
    {
        WINDOW_DAYS_KEY,
        "sentence_retries",
        WORKER_COUNT_KEY,
        "continue_every",
        DECK_NAME_KEY,
        "input_delimiter",
        KANJI_MEANINGS_KEY,
        AUDIO_RETRIES_KEY,
        AUDIO_FIRST_WAIT_SECONDS_KEY,
        MODEL_KEY,
        MAX_TOKENS_KEY,
        VOICE_KEY,
        TIMEZONE_KEY,
    }
)


class SettingsError(ValueError):
    """jido.toml cannot be read, or one of its values is invalid."""


@dataclass(frozen=True, slots=True)
class Settings:
    """The settings the program uses, with their defaults.

    `window_days` is the length of the recent-words window in days
    (design doc 6.5). `worker_count` is the number of generation workers
    (design doc 6.14). `deck_name` is the default deck name in the .apkg
    (design doc 13.1). `kanji_meanings` is the most meanings shown per
    kanji in the kanji info block (design doc 9). `audio_retries` is the
    number of retries after the first audio attempt, and
    `audio_first_wait_seconds` is the wait before the first retry, which
    doubles on each later retry (design doc 8). `model` is the Claude
    model that writes the sentences, and `max_tokens` is the most output
    tokens of one reply. `voice` is the Azure voice that speaks the
    audio. `timezone` is the time zone name for the times shown in the
    logs (design doc 11.2).
    """

    window_days: int = DEFAULT_WINDOW_DAYS
    worker_count: int = DEFAULT_WORKER_COUNT
    deck_name: str = DEFAULT_DECK_NAME
    kanji_meanings: int = DEFAULT_KANJI_MEANINGS
    audio_retries: int = DEFAULT_AUDIO_RETRIES
    audio_first_wait_seconds: float = DEFAULT_AUDIO_FIRST_WAIT_SECONDS
    model: str = DEFAULT_MODEL
    max_tokens: int = DEFAULT_MAX_TOKENS
    voice: str = DEFAULT_VOICE
    timezone: str = DEFAULT_TIMEZONE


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
    window_days = table.get(WINDOW_DAYS_KEY, DEFAULT_WINDOW_DAYS)
    check_window_days(path, window_days)
    worker_count = table.get(WORKER_COUNT_KEY, DEFAULT_WORKER_COUNT)
    check_worker_count(path, worker_count)
    deck_name = table.get(DECK_NAME_KEY, DEFAULT_DECK_NAME)
    check_deck_name(path, deck_name)
    kanji_meanings = table.get(KANJI_MEANINGS_KEY, DEFAULT_KANJI_MEANINGS)
    check_kanji_meanings(path, kanji_meanings)
    audio_retries = table.get(AUDIO_RETRIES_KEY, DEFAULT_AUDIO_RETRIES)
    check_audio_retries(path, audio_retries)
    audio_first_wait_seconds = table.get(
        AUDIO_FIRST_WAIT_SECONDS_KEY, DEFAULT_AUDIO_FIRST_WAIT_SECONDS
    )
    check_audio_first_wait_seconds(path, audio_first_wait_seconds)
    model = table.get(MODEL_KEY, DEFAULT_MODEL)
    check_model(path, model)
    max_tokens = table.get(MAX_TOKENS_KEY, DEFAULT_MAX_TOKENS)
    check_max_tokens(path, max_tokens)
    voice = table.get(VOICE_KEY, DEFAULT_VOICE)
    check_voice(path, voice)
    timezone = table.get(TIMEZONE_KEY, DEFAULT_TIMEZONE)
    check_timezone(path, timezone)
    return Settings(
        window_days=window_days,
        worker_count=worker_count,
        deck_name=deck_name,
        kanji_meanings=kanji_meanings,
        audio_retries=audio_retries,
        # TOML keeps 1 and 1.0 apart; the wait is always a float.
        audio_first_wait_seconds=float(audio_first_wait_seconds),
        model=model,
        max_tokens=max_tokens,
        voice=voice,
        timezone=timezone,
    )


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


def check_integer(path: Path, key: str, value: object, minimum: int) -> None:
    """Raise SettingsError unless value is an integer >= minimum.

    bool is a subclass of int in Python (True == 1), so it is
    rejected by name.
    """
    is_integer = isinstance(value, int) and not isinstance(value, bool)
    if is_integer and value >= minimum:
        return
    message = (
        f"{path}: {key} must be an integer of "
        f"{minimum} or more, found {value!r}"
    )
    raise SettingsError(message)


def check_non_empty_string(path: Path, key: str, value: object) -> None:
    """Raise SettingsError unless the value is a non-empty string.

    A blank string such as "  " is kept as written.
    """
    if isinstance(value, str) and value:
        return
    message = f"{path}: {key} must be a non-empty string, found {value!r}"
    raise SettingsError(message)


def check_window_days(path: Path, value: object) -> None:
    """Raise SettingsError unless value is an integer of 0 or more."""
    check_integer(path, WINDOW_DAYS_KEY, value, MINIMUM_WINDOW_DAYS)


def check_worker_count(path: Path, value: object) -> None:
    """Raise SettingsError unless value is an integer of 1 or more."""
    check_integer(path, WORKER_COUNT_KEY, value, MINIMUM_WORKER_COUNT)


def check_deck_name(path: Path, value: object) -> None:
    """Raise SettingsError unless the value is a non-empty string."""
    check_non_empty_string(path, DECK_NAME_KEY, value)


def check_kanji_meanings(path: Path, value: object) -> None:
    """Raise SettingsError unless value is an integer of 1 or more."""
    check_integer(path, KANJI_MEANINGS_KEY, value, MINIMUM_KANJI_MEANINGS)


def check_audio_retries(path: Path, value: object) -> None:
    """Raise SettingsError unless value is an integer of 0 or more."""
    check_integer(path, AUDIO_RETRIES_KEY, value, MINIMUM_AUDIO_RETRIES)


def check_audio_first_wait_seconds(path: Path, value: object) -> None:
    """Raise SettingsError unless the value is a number above 0.

    An integer or a float is accepted. bool is rejected by name,
    because it is a subclass of int. NaN fails the comparison, so it
    is rejected too.
    """
    is_number = isinstance(value, int | float) and not isinstance(value, bool)
    # A wait of 0 would double to 0 forever, so it must be positive.
    if is_number and value > 0:
        return
    message = (
        f"{path}: {AUDIO_FIRST_WAIT_SECONDS_KEY} must be a number "
        f"greater than 0, found {value!r}"
    )
    raise SettingsError(message)


def check_model(path: Path, value: object) -> None:
    """Raise SettingsError unless the value is a non-empty string."""
    check_non_empty_string(path, MODEL_KEY, value)


def check_max_tokens(path: Path, value: object) -> None:
    """Raise SettingsError unless value is an integer of 1 or more."""
    check_integer(path, MAX_TOKENS_KEY, value, MINIMUM_MAX_TOKENS)


def check_voice(path: Path, value: object) -> None:
    """Raise SettingsError unless the value is a non-empty string."""
    check_non_empty_string(path, VOICE_KEY, value)


def check_timezone(path: Path, value: object) -> None:
    """Raise SettingsError unless the value is a time zone name.

    A name is valid when ZoneInfo can load it from the time zone data
    of the machine.
    """
    message = (
        f"{path}: {TIMEZONE_KEY} must be a valid time zone name, "
        f"found {value!r}"
    )
    if not isinstance(value, str):
        raise SettingsError(message)
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError, OSError) as error:
        # ValueError: an empty name or a path outside the time zone
        # data. OSError: the file for the name cannot be read.
        raise SettingsError(message) from error
