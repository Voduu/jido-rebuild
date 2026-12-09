"""Tests for the jido.toml loader and the data folder lookup."""

import os
from pathlib import Path

import pytest

from jido.settings import (
    DEFAULT_KANJI_MEANINGS,
    KNOWN_KEYS,
    Settings,
    SettingsError,
    load_settings,
    resolve_data_dir,
)

# A jido.toml with every setting of design doc 11.7, as Devonte's
# file will have it. Only kanji_meanings is used by the loader yet.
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


def test_full_file_with_all_13_keys_loads(tmp_path: Path) -> None:
    # The 12 keys the loader does not use yet are accepted.
    write_settings(tmp_path, FULL_FILE)
    assert load_settings(tmp_path) == Settings(kanji_meanings=5)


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


def test_file_that_is_a_folder_is_rejected(tmp_path: Path) -> None:
    # A folder named jido.toml: the read fails with an OSError
    # (IsADirectoryError on Linux) that is not a missing file.
    path = tmp_path / "jido.toml"
    path.mkdir()
    with pytest.raises(SettingsError) as raised:
        load_settings(tmp_path)
    assert str(raised.value).startswith(f"cannot read {path}: ")
    assert isinstance(raised.value.__cause__, OSError)


def test_permission_error_is_wrapped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # chmod would not block a test run as root, so the read itself
    # is replaced with one that fails.
    path = write_settings(tmp_path, "kanji_meanings = 4\n")
    error = PermissionError(13, "Permission denied", str(path))

    def refuse(self: Path) -> bytes:
        raise error

    monkeypatch.setattr(Path, "read_bytes", refuse)
    with pytest.raises(SettingsError) as raised:
        load_settings(tmp_path)
    assert str(raised.value) == f"cannot read {path}: Permission denied"
    assert raised.value.__cause__ is error


# ---------------------------------------------------------------------
# Byte-order mark
# ---------------------------------------------------------------------


def test_file_with_a_bom_loads(tmp_path: Path) -> None:
    # Some Windows editors start a UTF-8 file with a byte-order mark.
    (tmp_path / "jido.toml").write_bytes(b"\xef\xbb\xbfkanji_meanings = 4\n")
    assert load_settings(tmp_path).kanji_meanings == 4


def test_full_file_with_a_bom_loads(tmp_path: Path) -> None:
    # The BOM must not change how the Japanese deck name is read.
    (tmp_path / "jido.toml").write_bytes(FULL_FILE.encode("utf-8-sig"))
    assert load_settings(tmp_path) == Settings(kanji_meanings=5)


def test_bom_only_file_gives_defaults(tmp_path: Path) -> None:
    (tmp_path / "jido.toml").write_bytes(b"\xef\xbb\xbf")
    assert load_settings(tmp_path) == Settings()


def test_bom_in_the_middle_is_still_rejected(tmp_path: Path) -> None:
    # Only a leading BOM is skipped; elsewhere it is a stray
    # character, and the file is invalid TOML.
    (tmp_path / "jido.toml").write_bytes(
        b"kanji_meanings = 4\n\xef\xbb\xbfwindow_days = 14\n"
    )
    with pytest.raises(SettingsError, match="is not valid TOML"):
        load_settings(tmp_path)


# ---------------------------------------------------------------------
# Unknown keys
# ---------------------------------------------------------------------


def test_known_keys_are_the_13_keys_of_section_11_7() -> None:
    assert KNOWN_KEYS == frozenset(
        {
            "window_days",
            "sentence_retries",
            "worker_count",
            "continue_every",
            "deck_name",
            "input_delimiter",
            "kanji_meanings",
            "audio_retries",
            "audio_first_wait_seconds",
            "model",
            "max_tokens",
            "voice",
            "timezone",
        }
    )


def test_misspelled_key_is_rejected(tmp_path: Path) -> None:
    path = write_settings(tmp_path, "kanji_meaning = 5\n")
    with pytest.raises(SettingsError) as raised:
        load_settings(tmp_path)
    message = str(raised.value)
    assert message.startswith(f"{path}: unknown keys: kanji_meaning. ")
    # The known keys are listed, so the right spelling is visible.
    assert "kanji_meanings" in message
    assert "window_days" in message


def test_two_unknown_keys_are_both_named_sorted(tmp_path: Path) -> None:
    write_settings(tmp_path, "zeta = 1\nalpha = 2\nkanji_meanings = 4\n")
    with pytest.raises(SettingsError) as raised:
        load_settings(tmp_path)
    assert "unknown keys: alpha, zeta. " in str(raised.value)


def test_unknown_table_is_rejected(tmp_path: Path) -> None:
    write_settings(tmp_path, "kanji_meanings = 4\n\n[later]\nx = 1\n")
    with pytest.raises(SettingsError, match="unknown keys: later. "):
        load_settings(tmp_path)


def test_key_inside_an_unknown_table_is_not_listed(tmp_path: Path) -> None:
    # Only top-level keys are checked: the table is the unknown key.
    write_settings(tmp_path, "[extra]\nkanji_meanings = 4\n")
    with pytest.raises(SettingsError) as raised:
        load_settings(tmp_path)
    assert "unknown keys: extra. " in str(raised.value)


def test_known_key_as_a_table_is_not_an_unknown_key(tmp_path: Path) -> None:
    # [kanji_meanings] is a known key with an invalid value, so the
    # value check reports it.
    write_settings(tmp_path, "[kanji_meanings]\nx = 1\n")
    with pytest.raises(SettingsError, match="must be an integer"):
        load_settings(tmp_path)


def test_unknown_key_message_lists_known_keys_sorted(tmp_path: Path) -> None:
    write_settings(tmp_path, "extra = 1\n")
    with pytest.raises(SettingsError) as raised:
        load_settings(tmp_path)
    known = ", ".join(sorted(KNOWN_KEYS))
    assert str(raised.value).endswith(f"The known keys are: {known}")


def test_key_case_matters(tmp_path: Path) -> None:
    write_settings(tmp_path, "Kanji_Meanings = 4\n")
    with pytest.raises(SettingsError, match="unknown keys: Kanji_Meanings"):
        load_settings(tmp_path)


def test_unknown_key_is_reported_before_an_invalid_value(
    tmp_path: Path,
) -> None:
    write_settings(tmp_path, "kanji_meanings = 0\nextra = 1\n")
    with pytest.raises(SettingsError, match="unknown keys: extra"):
        load_settings(tmp_path)


# ---------------------------------------------------------------------
# The data folder check
# ---------------------------------------------------------------------


def test_missing_data_folder_is_rejected(tmp_path: Path) -> None:
    data_dir = tmp_path / "absent"
    with pytest.raises(SettingsError) as raised:
        load_settings(data_dir)
    message = str(raised.value)
    assert message.startswith(f"the data folder {data_dir} does not exist")
    assert "JIDO_DATA_DIR" in message


def test_data_folder_that_is_a_file_is_rejected(tmp_path: Path) -> None:
    data_dir = tmp_path / "file"
    data_dir.write_text("", encoding="utf-8")
    with pytest.raises(SettingsError) as raised:
        load_settings(data_dir)
    message = str(raised.value)
    assert f"{data_dir} is not a folder" in message
    assert "JIDO_DATA_DIR" in message


def test_data_folder_without_jido_toml_gives_defaults(
    tmp_path: Path,
) -> None:
    # Other files in the folder do not matter.
    (tmp_path / "known_grammar.txt").write_text("", encoding="utf-8")
    assert load_settings(tmp_path) == Settings()


def test_data_folder_messages_are_exact(tmp_path: Path) -> None:
    absent = tmp_path / "absent"
    with pytest.raises(SettingsError) as raised:
        load_settings(absent)
    assert str(raised.value) == (
        f"the data folder {absent} does not exist "
        "(set JIDO_DATA_DIR or create it)"
    )
    a_file = tmp_path / "file"
    a_file.write_text("", encoding="utf-8")
    with pytest.raises(SettingsError) as raised:
        load_settings(a_file)
    assert str(raised.value) == (
        f"the data folder {a_file} is not a folder (check JIDO_DATA_DIR)"
    )


def test_data_folder_below_a_file_does_not_exist(tmp_path: Path) -> None:
    # The parent is a regular file, so stat fails with ENOTDIR.
    parent = tmp_path / "file"
    parent.write_text("", encoding="utf-8")
    data_dir = parent / "data"
    with pytest.raises(SettingsError) as raised:
        load_settings(data_dir)
    assert str(raised.value) == (
        f"the data folder {data_dir} does not exist "
        "(set JIDO_DATA_DIR or create it)"
    )
    assert isinstance(raised.value.__cause__, NotADirectoryError)


def test_missing_data_folder_keeps_the_cause(tmp_path: Path) -> None:
    with pytest.raises(SettingsError) as raised:
        load_settings(tmp_path / "absent")
    assert isinstance(raised.value.__cause__, FileNotFoundError)


def test_data_folder_stat_permission_error_is_wrapped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # chmod would not block a test run as root, so stat is replaced
    # with one that fails for the data folder only. Every other path
    # goes to the real stat, so tmp_path keeps working.
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    error = PermissionError(13, "Permission denied", str(data_dir))
    original_stat = Path.stat

    def refuse_data_dir(
        self: Path, *, follow_symlinks: bool = True
    ) -> os.stat_result:
        if self == data_dir:
            raise error
        return original_stat(self, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(Path, "stat", refuse_data_dir)
    with pytest.raises(SettingsError) as raised:
        load_settings(data_dir)
    assert str(raised.value) == f"cannot read {data_dir}: Permission denied"
    assert raised.value.__cause__ is error


# ---------------------------------------------------------------------
# Finding the data folder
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


# ---------------------------------------------------------------------
# An OSError without a reason
# ---------------------------------------------------------------------


def test_data_folder_error_without_strerror_does_not_end_in_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A bare OSError() has no errno and no strerror. The message used
    # to end in "None" then.
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    error = OSError()
    assert error.strerror is None
    original_stat = Path.stat

    def fail_for_data_dir(
        self: Path, *, follow_symlinks: bool = True
    ) -> os.stat_result:
        if self == data_dir:
            raise error
        return original_stat(self, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(Path, "stat", fail_for_data_dir)
    with pytest.raises(SettingsError) as raised:
        load_settings(data_dir)
    message = str(raised.value)
    assert message.startswith(f"cannot read {data_dir}: ")
    assert not message.endswith("None")
    assert raised.value.__cause__ is error


def test_settings_file_error_without_strerror_does_not_end_in_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = write_settings(tmp_path, "kanji_meanings = 4\n")
    error = OSError()
    assert error.strerror is None

    def fail(self: Path) -> bytes:
        raise error

    monkeypatch.setattr(Path, "read_bytes", fail)
    with pytest.raises(SettingsError) as raised:
        load_settings(tmp_path)
    message = str(raised.value)
    assert message.startswith(f"cannot read {path}: ")
    assert not message.endswith("None")
    assert raised.value.__cause__ is error


def test_error_without_strerror_uses_the_error_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # An OSError made from a message string only, as some mounts
    # raise it: the string becomes the reason.
    path = write_settings(tmp_path, "kanji_meanings = 4\n")
    error = OSError("transport endpoint gone")
    assert error.strerror is None

    def fail(self: Path) -> bytes:
        raise error

    monkeypatch.setattr(Path, "read_bytes", fail)
    with pytest.raises(SettingsError) as raised:
        load_settings(tmp_path)
    assert str(raised.value) == (
        f"cannot read {path}: transport endpoint gone"
    )
