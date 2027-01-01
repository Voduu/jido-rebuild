"""Load the data files and build the parts of the program.

`start` runs every step between launching the program and taking the
first word, in the order of design doc 14.3 (slice 6b): the data
folder and the settings, the environment variables, the audio folder,
the migrations, the data files, the prompt with the client and the
synthesizer, and last Deps with the pool. The cheap checks come
first, because loading the data files takes several seconds.

The server calls it, and the slice 8 CLI is meant to reuse it, so
this module imports nothing from a server or web package. It makes no
network call: creating the client and the synthesizer only stores
their settings.

The loaders take a path and hold no file names, so the names of the
files in the data folder are the constants of this module (design doc
11.7, 11.10).
"""

import os
import time
from collections.abc import Callable, Mapping
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from .audio.synthesis import make_synthesizer
from .cards.card_data import CardSources
from .cards.furigana import load_furigana
from .cards.kanji import load_kanjidic, load_overrides
from .cards.pitch import load_pitch
from .db.connection import open_connection
from .db.migrate import apply_migrations
from .lookup.index import build_indexes
from .lookup.jmdict import format_jmdict_version, load_jmdict
from .pipeline import CardPool, Deps
from .sentences.call import make_client
from .sentences.grammar import load_known_grammar
from .sentences.prompt import PROMPT_VERSION, build_system_prompt
from .settings import Settings, load_settings, resolve_data_dir

ANTHROPIC_KEY_VARIABLE = "ANTHROPIC_API_KEY"
AZURE_KEY_VARIABLE = "AZURE_SPEECH_KEY"
AZURE_ENDPOINT_VARIABLE = "AZURE_SPEECH_ENDPOINT"

# The layout of the data folder (design doc 11.10).
DATABASE_FILE_NAME = "jido.db"
AUDIO_FOLDER_NAME = "audio"
GRAMMAR_FILE_NAME = "known_grammar.txt"
OVERRIDES_FILE_NAME = "kanji_overrides.txt"
DICTIONARIES_FOLDER_NAME = "dictionaries"

# The data files in the dictionaries folder (design doc 11.7). There
# is no fallback to the older names.
JMDICT_FILE_NAME = "jmdict.json"
KANJIDIC_FILE_NAME = "kanjidic2.json"
FURIGANA_FILE_NAME = "furigana.json"
ACCENTS_FILE_NAME = "accents.txt"

# This file is src/jido/startup.py: parents[2] is the repository. The
# migrations sit outside the package, so the package is installed in
# editable mode (design doc 11.8).
MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"

# The known-word list of the prompt is empty until slice 7 (14.3).
NO_KNOWN_WORDS: tuple[str, ...] = ()


class StartupError(Exception):
    """A variable or a file that startup needs is missing or empty."""


@dataclass(frozen=True, slots=True)
class AppParts:
    """What `start` built, for the server and later the CLI.

    `sources` is the loaded dictionary data. `pool` has not been
    entered: the caller uses it as a context manager for as long as
    the program runs. `audio_dir` and `database_path` are inside
    `data_dir`.
    """

    settings: Settings
    data_dir: Path
    audio_dir: Path
    database_path: Path
    sources: CardSources
    deps: Deps
    pool: CardPool


def start(environ: Mapping[str, str] | None = None) -> AppParts:
    """Run the startup steps in order and return the built parts.

    `environ` stands in for os.environ; None reads the real
    environment. Raises StartupError for a missing environment
    variable, data file or grammar file and for a grammar file with no
    points, and SettingsError for a problem with the data folder or
    jido.toml. Every other error, such as a data file with the wrong
    shape or a failed migration, propagates from the code that raised
    it.
    """
    if environ is None:
        environ = os.environ
    data_dir = resolve_data_dir(environ)
    settings = load_settings(data_dir)

    anthropic_key = read_variable(ANTHROPIC_KEY_VARIABLE, environ)
    azure_key = read_variable(AZURE_KEY_VARIABLE, environ)
    azure_endpoint = read_variable(AZURE_ENDPOINT_VARIABLE, environ)

    audio_dir = data_dir / AUDIO_FOLDER_NAME
    audio_dir.mkdir(exist_ok=True)

    database_path = data_dir / DATABASE_FILE_NAME
    migrate_database(database_path)

    sources = load_sources(data_dir)
    dictionary = sources.dictionary

    system_prompt = load_prompt(data_dir)
    client = make_client(anthropic_key)
    synthesizer = make_synthesizer(azure_key, azure_endpoint, settings.voice)

    deps = Deps(
        client=client,
        model=settings.model,
        max_tokens=settings.max_tokens,
        system_prompt=system_prompt,
        prompt_version=PROMPT_VERSION,
        jmdict_version=format_jmdict_version(
            dictionary.version, dictionary.dict_date
        ),
        clock=current_unix_seconds,
        audio_dir=audio_dir,
        audio_retries=settings.audio_retries,
        audio_first_wait_seconds=settings.audio_first_wait_seconds,
        synthesizer=synthesizer,
    )
    return AppParts(
        settings=settings,
        data_dir=data_dir,
        audio_dir=audio_dir,
        database_path=database_path,
        sources=sources,
        deps=deps,
        pool=CardPool(deps, database_path, settings.worker_count),
    )


def read_variable(name: str, environ: Mapping[str, str]) -> str:
    """Return the variable's value without outer whitespace.

    Raises StartupError when the variable is unset, empty or blank.
    The message names the variable and never holds a value.
    """
    value = environ.get(name, "").strip()
    if not value:
        message = f"the environment variable {name} is not set or is empty"
        raise StartupError(message)
    return value


def migrate_database(database_path: Path) -> None:
    """Apply the new migrations, with a backup before each one.

    The backups go next to the database, as jido.db.before-N.bak
    (design doc 11.9). A missing database is created.
    """
    with closing(open_connection(database_path)) as connection:
        apply_migrations(
            connection, MIGRATIONS_DIR, backup_folder=database_path.parent
        )


def load_sources(data_dir: Path) -> CardSources:
    """Load the dictionary data that resolving and card data read.

    Raises StartupError for a missing file of the dictionaries
    folder. The kanji override file is optional, and its loader
    returns an empty mapping without it (design doc 9).
    """
    folder = data_dir / DICTIONARIES_FOLDER_NAME
    dictionary = load_required(load_jmdict, folder / JMDICT_FILE_NAME)
    return CardSources(
        dictionary=dictionary,
        lookup_indexes=build_indexes(dictionary),
        furigana=load_required(load_furigana, folder / FURIGANA_FILE_NAME),
        pitch=load_required(load_pitch, folder / ACCENTS_FILE_NAME),
        kanjidic=load_required(load_kanjidic, folder / KANJIDIC_FILE_NAME),
        overrides=load_overrides(data_dir / OVERRIDES_FILE_NAME),
    )


def load_prompt(data_dir: Path) -> str:
    """Return the system prompt with the grammar and no known words.

    Raises StartupError when known_grammar.txt is missing, or when it
    holds no grammar points: the model would then get a closed
    grammar list with nothing in it.
    """
    grammar_path = data_dir / GRAMMAR_FILE_NAME
    grammar_points = load_required(load_known_grammar, grammar_path)
    if not grammar_points:
        raise StartupError(f"the file {grammar_path} has no grammar points")
    return build_system_prompt(grammar_points, NO_KNOWN_WORDS)


def load_required[Loaded](
    loader: Callable[[Path], Loaded], path: Path
) -> Loaded:
    """Return what the loader reads from a file that must exist.

    Raises StartupError, naming the file, when it is missing. Every
    other error of the loader propagates.
    """
    try:
        return loader(path)
    except FileNotFoundError as error:
        raise StartupError(f"the file {path} is missing") from error


def current_unix_seconds() -> int:
    """Return the current time in UTC Unix seconds."""
    return int(time.time())
