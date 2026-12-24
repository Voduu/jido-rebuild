"""Tests for writing audio files (8, 12.5)."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest

from jido.audio.files import write_audio

NAME = "jido-87d16b72403f84231857cef8dc663ce088c35912.mp3"
OTHER_NAME = "jido-f89dc46f6e287746d719ec3ddd2acfd2f747d1f8.mp3"
CLIP = b"ID3\x04\x00first clip\xff\xfb"
NEWER_CLIP = b"ID3\x04\x00newer clip, longer\xff\xfb"
SHORTER_CLIP = b"ID3"

# Large enough that two writers overlap, and of different lengths.
MEGABYTE = 1024 * 1024
LARGE_CLIP = b"a" * (2 * MEGABYTE)
LARGER_CLIP = b"b" * (3 * MEGABYTE)
CONCURRENT_ROUNDS = 20
BARRIER_TIMEOUT_SECONDS = 10


def test_file_holds_the_bytes_passed_in(tmp_path: Path) -> None:
    path = write_audio(tmp_path, NAME, CLIP)
    assert path.read_bytes() == CLIP


def test_returned_path_is_directory_slash_name(tmp_path: Path) -> None:
    path = write_audio(tmp_path, NAME, CLIP)
    assert path == tmp_path / NAME


def test_rerun_with_the_same_name_keeps_only_the_newer_bytes(
    tmp_path: Path,
) -> None:
    write_audio(tmp_path, NAME, CLIP)
    path = write_audio(tmp_path, NAME, NEWER_CLIP)
    assert path.read_bytes() == NEWER_CLIP
    assert list(tmp_path.iterdir()) == [tmp_path / NAME]


def test_rerun_with_shorter_bytes_leaves_no_tail(tmp_path: Path) -> None:
    # The new file replaces the old one as a whole, so no part of the
    # longer clip remains.
    write_audio(tmp_path, NAME, NEWER_CLIP)
    path = write_audio(tmp_path, NAME, SHORTER_CLIP)
    assert path.read_bytes() == SHORTER_CLIP


def test_another_name_leaves_the_first_file_untouched(tmp_path: Path) -> None:
    first = write_audio(tmp_path, NAME, CLIP)
    second = write_audio(tmp_path, OTHER_NAME, NEWER_CLIP)
    assert first.read_bytes() == CLIP
    assert second.read_bytes() == NEWER_CLIP
    assert sorted(tmp_path.iterdir()) == sorted([first, second])


def test_missing_directory_raises_and_creates_nothing(tmp_path: Path) -> None:
    missing = tmp_path / "audio"
    with pytest.raises(FileNotFoundError):
        write_audio(missing, NAME, CLIP)
    assert not missing.exists()
    assert list(tmp_path.iterdir()) == []


def test_empty_bytes_make_an_empty_file(tmp_path: Path) -> None:
    path = write_audio(tmp_path, NAME, b"")
    assert path.is_file()
    assert path.read_bytes() == b""


def test_failed_write_keeps_the_old_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / NAME).write_bytes(CLIP)

    def fail_partway(path: Path, data: bytes) -> int:
        with path.open("wb") as file:
            file.write(data[:4])
        raise OSError("disk full")

    monkeypatch.setattr(Path, "write_bytes", fail_partway)
    with pytest.raises(OSError, match="disk full"):
        write_audio(tmp_path, NAME, NEWER_CLIP)
    assert (tmp_path / NAME).read_bytes() == CLIP
    assert list(tmp_path.iterdir()) == [tmp_path / NAME]


def test_concurrent_writers_leave_one_whole_file(tmp_path: Path) -> None:
    # Two senses of one word share a file name, and the workers of
    # the pool write in parallel.
    barrier = Barrier(2, timeout=BARRIER_TIMEOUT_SECONDS)

    def write_together(audio: bytes) -> None:
        barrier.wait()
        write_audio(tmp_path, NAME, audio)

    with ThreadPoolExecutor(max_workers=2) as executor:
        for round_number in range(CONCURRENT_ROUNDS):
            # list() waits for both writers and raises their errors.
            list(executor.map(write_together, [LARGE_CLIP, LARGER_CLIP]))
            content = (tmp_path / NAME).read_bytes()
            # A plain boolean keeps pytest from comparing megabytes.
            is_whole = content == LARGE_CLIP or content == LARGER_CLIP
            assert is_whole, f"mixed file in round {round_number}"


def test_successful_write_leaves_no_temporary_file(tmp_path: Path) -> None:
    write_audio(tmp_path, NAME, CLIP)
    assert list(tmp_path.iterdir()) == [tmp_path / NAME]
