"""Tests for the jido.toml loader and the data folder lookup."""

from pathlib import Path

import pytest

from jido.settings import (
    DEFAULT_KANJI_MEANINGS,
    Settings,
    SettingsError,
    load_settings,
    resolve_data_dir,
)

# A jido.toml with every setting of design doc 11.7, as Devonte's
# file will have it. Only kanji_meanings is known to the loader yet.
FULL_FILE = """\
# jido.toml

window_days      = 14
sentence_retries = 3
worker_count     = 10
continue_every   = 25
deck_name        = "日本語：単語"
input_delimiter  = "\\n"
kanji_meanings   = 5

audio_retries            = 3
audio_first_wait_seconds = 1

model      = "claude-sonnet-5-5"
max_tokens = 4000
voice      = "ja-JP-NanamiNeural"
timezone   = "America/Los_Angeles"
"""


def write_settings(data_dir: Path, text: str) -> Path:
    path = data_dir / "jido.toml"
    path.write_text(text, encoding="utf-8")
    return path


# ---------------------------------------------------------------------
# Defaults
# ---------------------------------------------------------------------


def test_default_kanji_meanings_is_three() -> None:
    # Design doc 9: at most 3 meanings per kanji.
    assert DEFAULT_KANJI_MEANINGS == 3
    assert Settings().kanji_meanings == 3


def test_settings_are_frozen() -> None:
    settings = Settings()
    with pytest.raises(AttributeError):
        settings.kanji_meanings = 4  # type: ignore[misc]


def test_missing_file_gives_defaults(tmp_path: Path) -> None:
    assert load_settings(tmp_path) == Settings()


def test_missing_data_folder_gives_defaults(tmp_path: Path) -> None:
    # The folder itself does not exist: still no file, so defaults.
    assert load_settings(tmp_path / "absent") == Settings()


def test_empty_file_gives_defaults(tmp_path: Path) -> None:
    write_settings(tmp_path, "")
    assert load_settings(tmp_path) == Settings()


def test_absent_key_gives_the_default(tmp_path: Path) -> None:
    write_settings(tmp_path, "window_days = 14\n")
    assert load_settings(tmp_path).kanji_meanings == 3


def test_comment_only_file_gives_defaults(tmp_path: Path) -> None:
    write_settings(tmp_path, "# kanji_meanings = 7\n")
    assert load_settings(tmp_path).kanji_meanings == 3


# ---------------------------------------------------------------------
# Valid values
# ---------------------------------------------------------------------


def test_value_is_read(tmp_path: Path) -> None:
    write_settings(tmp_path, "kanji_meanings = 5\n")
    assert load_settings(tmp_path) == Settings(kanji_meanings=5)


def test_one_is_the_smallest_valid_value(tmp_path: Path) -> None:
    write_settings(tmp_path, "kanji_meanings = 1\n")
    assert load_settings(tmp_path).kanji_meanings == 1


def test_large_value_is_accepted(tmp_path: Path) -> None:
    # No upper limit: a kanji with fewer meanings shows them all.
    write_settings(tmp_path, "kanji_meanings = 50\n")
    assert load_settings(tmp_path).kanji_meanings == 50


def test_value_with_a_trailing_comment_is_read(tmp_path: Path) -> None:
    write_settings(tmp_path, "kanji_meanings = 2   # meanings per kanji\n")
    assert load_settings(tmp_path).kanji_meanings == 2


def test_unknown_keys_are_ignored(tmp_path: Path) -> None:
    write_settings(tmp_path, FULL_FILE)
    assert load_settings(tmp_path) == Settings(kanji_meanings=5)


def test_unknown_table_is_ignored(tmp_path: Path) -> None:
    write_settings(tmp_path, "kanji_meanings = 4\n\n[later]\nx = 1\n")
    assert load_settings(tmp_path).kanji_meanings == 4


def test_value_is_an_int(tmp_path: Path) -> None:
    write_settings(tmp_path, "kanji_meanings = 5\n")
    assert type(load_settings(tmp_path).kanji_meanings) is int


# ---------------------------------------------------------------------
# Rejected values
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("toml_value", "shown"),
    [
        ('"3"', "'3'"),
        ("3.0", "3.0"),
        ("2.5", "2.5"),
        ("true", "True"),
        ("false", "False"),
        ("0", "0"),
        ("-1", "-1"),
        ("[3]", "[3]"),
    ],
    ids=[
        "string",
        "whole-float",
        "float",
        "true",
        "false",
        "zero",
        "negative",
        "array",
    ],
)
def test_invalid_value_is_rejected(
    tmp_path: Path, toml_value: str, shown: str
) -> None:
    path = write_settings(tmp_path, f"kanji_meanings = {toml_value}\n")
    with pytest.raises(SettingsError) as raised:
        load_settings(tmp_path)
    message = str(raised.value)
    assert str(path) in message
    assert "kanji_meanings" in message
    assert message.endswith(f"found {shown}")


def test_rejection_message_states_the_rule(tmp_path: Path) -> None:
    path = write_settings(tmp_path, "kanji_meanings = 0\n")
    with pytest.raises(SettingsError) as raised:
        load_settings(tmp_path)
    assert str(raised.value) == (
        f"{path}: kanji_meanings must be an integer of 1 or more, found 0"
    )


def test_settings_error_is_a_value_error(tmp_path: Path) -> None:
    write_settings(tmp_path, "kanji_meanings = -1\n")
    with pytest.raises(ValueError):
        load_settings(tmp_path)


# ---------------------------------------------------------------------
# Invalid files
# ---------------------------------------------------------------------


def test_invalid_toml_is_rejected(tmp_path: Path) -> None:
    path = write_settings(tmp_path, "kanji_meanings = \n")
    with pytest.raises(SettingsError) as raised:
        load_settings(tmp_path)
    message = str(raised.value)
    assert message.startswith(f"{path} is not valid TOML: ")
    # The parser's own message follows, with the line it failed on.
    assert "line 1" in message


def test_duplicate_key_is_rejected(tmp_path: Path) -> None:
    write_settings(tmp_path, "kanji_meanings = 3\nkanji_meanings = 4\n")
    with pytest.raises(SettingsError, match="is not valid TOML"):
        load_settings(tmp_path)


def test_parser_error_is_kept_as_the_cause(tmp_path: Path) -> None:
    write_settings(tmp_path, "= 3\n")
    with pytest.raises(SettingsError) as raised:
        load_settings(tmp_path)
    assert raised.value.__cause__ is not None


def test_file_that_is_not_utf8_is_rejected(tmp_path: Path) -> None:
    # TOML is UTF-8 by definition; Shift JIS bytes are invalid.
    (tmp_path / "jido.toml").write_bytes(
        'deck_name = "単語"\n'.encode("cp932")
    )
    with pytest.raises(SettingsError, match="is not valid TOML"):
        load_settings(tmp_path)


# ---------------------------------------------------------------------
# The data folder
# ---------------------------------------------------------------------


def test_data_dir_from_the_variable() -> None:
    environ = {"JIDO_DATA_DIR": "/data"}
    assert resolve_data_dir(environ) == Path("/data")


def test_data_dir_keeps_a_relative_path() -> None:
    environ = {"JIDO_DATA_DIR": "other/folder"}
    assert resolve_data_dir(environ) == Path("other/folder")


def test_data_dir_default_when_unset() -> None:
    assert resolve_data_dir({}) == Path("./data")


def test_data_dir_default_when_empty() -> None:
    assert resolve_data_dir({"JIDO_DATA_DIR": ""}) == Path("./data")


def test_data_dir_ignores_other_variables() -> None:
    environ = {"DATA_DIR": "/elsewhere", "HOME": "/home/user"}
    assert resolve_data_dir(environ) == Path("data")


def test_data_dir_reads_the_real_environment_by_default(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # The one test of the None path; it sets the variable only for
    # the length of this test.
    monkeypatch.setenv("JIDO_DATA_DIR", str(tmp_path))
    assert resolve_data_dir() == tmp_path
