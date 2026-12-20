"""Tests for the known-grammar file loader (design doc 6.2).

Every grammar file here is made up and written to tmp_path.
"""

from pathlib import Path

import pytest

from jido.sentences.grammar import (
    COMMENT_PREFIX,
    is_grammar_point,
    load_known_grammar,
)


def write_grammar(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "known_grammar.txt"
    path.write_text(text, encoding="utf-8")
    return path


# ---------------------------------------------------------------------
# Normal files
# ---------------------------------------------------------------------


def test_one_point_per_line(tmp_path: Path) -> None:
    path = write_grammar(
        tmp_path, "～てから (after doing)\n～ましょう (let's...)\n"
    )
    assert load_known_grammar(path) == [
        "～てから (after doing)",
        "～ましょう (let's...)",
    ]


def test_points_keep_file_order(tmp_path: Path) -> None:
    # The order is the file's, not sorted: Nによると sorts first in
    # code point order (N is ASCII) but comes last here.
    path = write_grammar(tmp_path, "～なら\n～ましょう\nNによると\n")
    expected = ["～なら", "～ましょう", "Nによると"]
    assert sorted(expected) != expected
    assert load_known_grammar(path) == expected


def test_returns_a_list(tmp_path: Path) -> None:
    path = write_grammar(tmp_path, "～なら\n")
    assert isinstance(load_known_grammar(path), list)


def test_last_line_without_newline_is_read(tmp_path: Path) -> None:
    path = write_grammar(tmp_path, "～なら\n～らしい")
    assert load_known_grammar(path) == ["～なら", "～らしい"]


def test_a_point_with_a_colon_is_kept(tmp_path: Path) -> None:
    # Genki writes some points with a label and a colon.
    path = write_grammar(tmp_path, "Particles: を、で、に、へ\n")
    assert load_known_grammar(path) == ["Particles: を、で、に、へ"]


def test_a_hash_inside_a_point_is_kept(tmp_path: Path) -> None:
    # Only a line that starts with # is a comment.
    path = write_grammar(tmp_path, "～ために #1 (purpose)\n")
    assert load_known_grammar(path) == ["～ために #1 (purpose)"]


def test_duplicate_points_are_kept(tmp_path: Path) -> None:
    # The loader copies the file as written; the seeded file has one
    # point twice (～ましょう in Genki 3 and Genki 5).
    path = write_grammar(tmp_path, "～ましょう\n～なら\n～ましょう\n")
    assert load_known_grammar(path) == ["～ましょう", "～なら", "～ましょう"]


# ---------------------------------------------------------------------
# Comments
# ---------------------------------------------------------------------


def test_comment_lines_are_skipped(tmp_path: Path) -> None:
    path = write_grammar(
        tmp_path, "# Genki 1\n～です\n# Quartet 1\nNといえば\n"
    )
    assert load_known_grammar(path) == ["～です", "Nといえば"]


def test_comment_with_no_space_after_hash_is_skipped(tmp_path: Path) -> None:
    path = write_grammar(tmp_path, "#～てから\n～なら\n")
    assert load_known_grammar(path) == ["～なら"]


def test_bare_hash_line_is_skipped(tmp_path: Path) -> None:
    path = write_grammar(tmp_path, "#\n～なら\n")
    assert load_known_grammar(path) == ["～なら"]


def test_indented_comment_is_skipped(tmp_path: Path) -> None:
    # The line is stripped before the comment check.
    path = write_grammar(tmp_path, "   # indented note\n\t# tab\n～なら\n")
    assert load_known_grammar(path) == ["～なら"]


def test_full_width_hash_is_not_a_comment(tmp_path: Path) -> None:
    # Only the ASCII # starts a comment; ＃ (U+FF03) is text.
    path = write_grammar(tmp_path, "＃ not a comment\n")
    assert load_known_grammar(path) == ["＃ not a comment"]


def test_comment_prefix_is_ascii_hash() -> None:
    assert COMMENT_PREFIX == "#"


def test_file_of_comments_only_gives_no_points(tmp_path: Path) -> None:
    path = write_grammar(tmp_path, "# one\n# two\n")
    assert load_known_grammar(path) == []


# ---------------------------------------------------------------------
# Blank lines and whitespace
# ---------------------------------------------------------------------


def test_blank_lines_are_skipped(tmp_path: Path) -> None:
    path = write_grammar(tmp_path, "\n～なら\n\n\n～らしい\n\n")
    assert load_known_grammar(path) == ["～なら", "～らしい"]


def test_whitespace_only_lines_are_skipped(tmp_path: Path) -> None:
    # Spaces, a tab and a full-width space (U+3000) count as blank.
    path = write_grammar(tmp_path, "   \n\t\n\u3000\n～なら\n")
    assert load_known_grammar(path) == ["～なら"]


def test_surrounding_whitespace_is_stripped(tmp_path: Path) -> None:
    path = write_grammar(tmp_path, "  ～なら  \n\t～らしい\t\n")
    assert load_known_grammar(path) == ["～なら", "～らしい"]


def test_full_width_space_around_a_point_is_stripped(tmp_path: Path) -> None:
    path = write_grammar(tmp_path, "\u3000～なら\u3000\n")
    assert load_known_grammar(path) == ["～なら"]


def test_inner_whitespace_is_kept(tmp_path: Path) -> None:
    path = write_grammar(tmp_path, "X は Y です (X is Y)\n")
    assert load_known_grammar(path) == ["X は Y です (X is Y)"]


def test_windows_line_endings(tmp_path: Path) -> None:
    path = tmp_path / "known_grammar.txt"
    path.write_bytes("～なら\r\n# note\r\n\r\n～らしい\r\n".encode())
    assert load_known_grammar(path) == ["～なら", "～らしい"]


def test_byte_order_mark_before_a_point_is_dropped(tmp_path: Path) -> None:
    path = tmp_path / "known_grammar.txt"
    path.write_bytes(b"\xef\xbb\xbf" + "～なら\n～らしい\n".encode())
    points = load_known_grammar(path)
    assert points == ["～なら", "～らしい"]
    assert "\ufeff" not in points[0]


def test_byte_order_mark_before_a_comment_keeps_it_a_comment(
    tmp_path: Path,
) -> None:
    # Without the BOM removed, the first line would start with U+FEFF
    # instead of #, and the comment would be sent as a point.
    path = tmp_path / "known_grammar.txt"
    path.write_bytes(b"\xef\xbb\xbf" + "# Genki 1\n～です\n".encode())
    assert load_known_grammar(path) == ["～です"]


def test_empty_file_gives_no_points(tmp_path: Path) -> None:
    path = write_grammar(tmp_path, "")
    assert load_known_grammar(path) == []


# ---------------------------------------------------------------------
# Failures
# ---------------------------------------------------------------------


def test_missing_file_raises_file_not_found(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_known_grammar(tmp_path / "known_grammar.txt")


def test_folder_in_place_of_the_file_raises_os_error(tmp_path: Path) -> None:
    folder = tmp_path / "known_grammar.txt"
    folder.mkdir()
    with pytest.raises(OSError):
        load_known_grammar(folder)


def test_file_that_is_not_utf8_raises(tmp_path: Path) -> None:
    path = tmp_path / "known_grammar.txt"
    path.write_bytes("なら\n".encode("shift_jis"))
    with pytest.raises(UnicodeDecodeError):
        load_known_grammar(path)


# ---------------------------------------------------------------------
# is_grammar_point
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("stripped_line", "expected"),
    [
        ("～なら", True),
        ("Particles: を", True),
        ("a # in the middle", True),
        ("", False),
        ("#", False),
        ("# comment", False),
        ("#comment", False),
    ],
)
def test_is_grammar_point(stripped_line: str, expected: bool) -> None:
    assert is_grammar_point(stripped_line) is expected
