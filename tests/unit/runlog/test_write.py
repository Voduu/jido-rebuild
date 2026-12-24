"""Tests for writing a log file (design doc 14.3)."""

from pathlib import Path

import pytest

from jido.runlog.write import write_log


def test_log_is_written_as_utf8_and_replaces_the_file(
    tmp_path: Path,
) -> None:
    path = tmp_path / "run.log"
    path.write_text("an older and longer log\n" * 5, encoding="utf-8")
    write_log(path, "1. 登る\n    ✓ Furigana\n")
    # The exact bytes: no byte-order mark, no "\r", nothing left of
    # the older file.
    written = path.read_bytes()
    assert written == "1. 登る\n    ✓ Furigana\n".encode()
    assert not written.startswith(b"\xef\xbb\xbf")
    assert b"\r" not in written


def test_missing_folder_raises_and_creates_nothing(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        write_log(tmp_path / "absent" / "run.log", "text\n")
    assert list(tmp_path.iterdir()) == []
