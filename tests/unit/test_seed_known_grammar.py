"""Tests for the grammar seed script (design doc 6.2).

Every textbook file here is made up and written to tmp_path. The
real textbook files contain textbook text and never appear in tests.
"""

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

from jido.sentences.grammar import load_known_grammar

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "seed_known_grammar.py"


def load_seed_script() -> ModuleType:
    # scripts/ is not a package, so the script is loaded from its path.
    spec = importlib.util.spec_from_file_location(
        "seed_known_grammar", SCRIPT_PATH
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SEED = load_seed_script()


# ---------------------------------------------------------------------
# Made-up textbook files
# ---------------------------------------------------------------------


def chapter_text(chapter: int, points: list[str]) -> str:
    # The layout of the real files: a chapter line, the vocabulary
    # section, a blank line, then the grammar section at the end.
    grammar = "".join(f"{point}\n" for point in points)
    return (
        f"Chapter {chapter}\n"
        "\n"
        "Vocabulary:\n"
        "朝 (あさ) [n.] — morning\n"
        "～ごろ [suf.] — at about . . .\n"
        "\n"
        "Grammar:\n"
        f"{grammar}"
    )


def chapter_points(textbook: str, chapter: int, count: int) -> list[str]:
    # Points that name their textbook and chapter, so a test can see
    # where each one came from.
    return [f"{textbook} {chapter} point {n}" for n in range(1, count + 1)]


def write_chapter(
    levels_dir: Path, folder: str, chapter: int, text: str
) -> Path:
    path = levels_dir / folder / f"{folder}_ch{chapter:02d}.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def write_levels(
    levels_dir: Path, genki_chapters: int = 25, quartet_chapters: int = 5
) -> None:
    # More chapters than the seed copies, so a test can check that the
    # later ones are left out. Chapter N has N points, which makes
    # each textbook's count a known sum.
    for chapter in range(1, genki_chapters + 1):
        points = chapter_points("genki", chapter, chapter)
        write_chapter(
            levels_dir, "genki", chapter, chapter_text(chapter, points)
        )
    for chapter in range(1, quartet_chapters + 1):
        points = chapter_points("quartet", chapter, chapter)
        write_chapter(
            levels_dir, "quartet", chapter, chapter_text(chapter, points)
        )


def triangle(last: int) -> int:
    # 1 + 2 + ... + last: the point count of chapters 1 to last.
    return last * (last + 1) // 2


GENKI_COUNT = triangle(23)  # 276
QUARTET_COUNT = triangle(3)  # 6


# ---------------------------------------------------------------------
# The textbook table
# ---------------------------------------------------------------------


def test_textbooks_are_genki_1_to_23_then_quartet_1_to_3() -> None:
    table = [
        (t.name, t.folder, t.first_chapter, t.last_chapter)
        for t in SEED.TEXTBOOKS
    ]
    assert table == [
        ("Genki", "genki", 1, 23),
        ("Quartet", "quartet", 1, 3),
    ]


def test_chapters_include_the_last_chapter() -> None:
    textbook = SEED.Textbook("Quartet", "quartet", "quartet_ch", 1, 3)
    assert list(textbook.chapters()) == [1, 2, 3]


def test_chapter_path_uses_two_digit_numbers(tmp_path: Path) -> None:
    genki = SEED.TEXTBOOKS[0]
    assert genki.chapter_path(tmp_path, 3) == (
        tmp_path / "genki" / "genki_ch03.txt"
    )
    assert genki.chapter_path(tmp_path, 23) == (
        tmp_path / "genki" / "genki_ch23.txt"
    )


# ---------------------------------------------------------------------
# grammar_points_in: one chapter's text
# ---------------------------------------------------------------------


def test_points_are_the_lines_after_the_grammar_header() -> None:
    points = ["～ませんか (invitation)", "～ましょう (let's...)"]
    text = chapter_text(3, points)
    assert SEED.grammar_points_in(text) == [
        "～ませんか (invitation)",
        "～ましょう (let's...)",
    ]


def test_vocabulary_lines_are_not_points() -> None:
    points = SEED.grammar_points_in(chapter_text(1, ["～です"]))
    assert "朝 (あさ) [n.] — morning" not in points
    assert points == ["～です"]


def test_points_keep_the_textbook_format() -> None:
    # Brackets, slashes, full-width parentheses and English glosses are
    # copied as they are.
    raw = [
        "～てから (after doing)",
        "～とおり（に）／Nどおり（に）",
        "～ために／～ためのN [purpose]",
        "X は Y です (X is Y)",
    ]
    assert SEED.grammar_points_in(chapter_text(1, raw)) == raw


def test_a_point_with_a_label_and_colon_is_not_a_header() -> None:
    text = chapter_text(3, ["Particles: を、で、に、へ", "Word order"])
    assert SEED.grammar_points_in(text) == [
        "Particles: を、で、に、へ",
        "Word order",
    ]


def test_blank_lines_in_the_grammar_section_are_skipped() -> None:
    text = "Grammar:\n\n～なら\n\n\n～らしい\n\n"
    assert SEED.grammar_points_in(text) == ["～なら", "～らしい"]


def test_surrounding_whitespace_is_stripped() -> None:
    text = "Grammar:\n  ～なら  \n\t～らしい\u3000\n"
    assert SEED.grammar_points_in(text) == ["～なら", "～らしい"]


def test_header_with_surrounding_whitespace_is_found() -> None:
    text = "  Grammar:  \n～なら\n"
    assert SEED.grammar_points_in(text) == ["～なら"]


def test_section_ends_at_the_next_header() -> None:
    # The real files end with the grammar section, but a later section
    # would not be copied.
    text = "Grammar:\n～なら\n\nNotes:\nnot a point\n"
    assert SEED.grammar_points_in(text) == ["～なら"]


def test_grammar_section_before_vocabulary() -> None:
    text = "Grammar:\n～なら\nVocabulary:\n朝 (あさ) — morning\n"
    assert SEED.grammar_points_in(text) == ["～なら"]


def test_windows_line_endings() -> None:
    text = "Vocabulary:\r\n朝\r\n\r\nGrammar:\r\n～なら\r\n～らしい\r\n"
    assert SEED.grammar_points_in(text) == ["～なら", "～らしい"]


def test_last_line_without_newline_is_read() -> None:
    assert SEED.grammar_points_in("Grammar:\n～なら\n～らしい") == [
        "～なら",
        "～らしい",
    ]


def test_duplicate_points_are_kept() -> None:
    text = "Grammar:\n～ましょう\n～ましょう\n"
    assert SEED.grammar_points_in(text) == ["～ましょう", "～ましょう"]


def test_missing_grammar_header_fails() -> None:
    text = "Chapter 1\n\nVocabulary:\n朝 (あさ) — morning\n"
    with pytest.raises(SEED.TextbookError, match='no "Grammar:" line'):
        SEED.grammar_points_in(text)


def test_header_word_inside_a_line_is_not_the_header() -> None:
    # "Grammar:" must be the whole line.
    text = "Vocabulary:\nGrammar: see below\n"
    with pytest.raises(SEED.TextbookError, match='no "Grammar:" line'):
        SEED.grammar_points_in(text)


def test_lower_case_header_is_not_the_header() -> None:
    with pytest.raises(SEED.TextbookError):
        SEED.grammar_points_in("grammar:\n～なら\n")


def test_empty_grammar_section_fails() -> None:
    with pytest.raises(SEED.TextbookError, match="section is empty"):
        SEED.grammar_points_in("Vocabulary:\n朝\n\nGrammar:\n\n\n")


def test_grammar_section_with_only_a_next_header_fails() -> None:
    with pytest.raises(SEED.TextbookError, match="section is empty"):
        SEED.grammar_points_in("Grammar:\nVocabulary:\n朝\n")


def test_point_that_starts_with_hash_fails() -> None:
    # The grammar file would read it as a comment and drop it.
    with pytest.raises(SEED.TextbookError, match="comment"):
        SEED.grammar_points_in("Grammar:\n～なら\n# not a point\n")


def test_hash_inside_a_point_is_kept() -> None:
    assert SEED.grammar_points_in("Grammar:\n～なら #1\n") == ["～なら #1"]


@pytest.mark.parametrize(
    "line", ["Vocabulary:", "Grammar:", "Notes:", "Reading Practice:"]
)
def test_section_header_pattern_matches_headers(line: str) -> None:
    assert SEED.SECTION_HEADER.fullmatch(line)


@pytest.mark.parametrize(
    "line",
    [
        "Particles: を、で、に、へ",
        "Time references (に for specific times)",
        "～なら:",
        ":",
        "",
    ],
)
def test_section_header_pattern_skips_points(line: str) -> None:
    assert not SEED.SECTION_HEADER.fullmatch(line)


# ---------------------------------------------------------------------
# read_chapter_points: one chapter file
# ---------------------------------------------------------------------


def test_reads_a_chapter_file(tmp_path: Path) -> None:
    path = write_chapter(tmp_path, "genki", 1, chapter_text(1, ["～です"]))
    assert SEED.read_chapter_points(path) == ["～です"]


def test_missing_chapter_file_names_the_path(tmp_path: Path) -> None:
    path = tmp_path / "genki" / "genki_ch01.txt"
    with pytest.raises(SEED.TextbookError, match="genki_ch01.txt"):
        SEED.read_chapter_points(path)


def test_chapter_file_that_is_not_utf8_fails(tmp_path: Path) -> None:
    path = tmp_path / "genki_ch01.txt"
    path.write_bytes("Grammar:\nです\n".encode("shift_jis"))
    with pytest.raises(SEED.TextbookError, match="not UTF-8"):
        SEED.read_chapter_points(path)


def test_malformed_chapter_file_names_the_path(tmp_path: Path) -> None:
    path = write_chapter(tmp_path, "genki", 4, "Chapter 4\nVocabulary:\n")
    with pytest.raises(SEED.TextbookError) as raised:
        SEED.read_chapter_points(path)
    assert "genki_ch04.txt" in str(raised.value)
    assert "Grammar:" in str(raised.value)


# ---------------------------------------------------------------------
# collect_points: only the right chapters, count per textbook
# ---------------------------------------------------------------------


def test_count_per_textbook(tmp_path: Path) -> None:
    write_levels(tmp_path)
    collected = SEED.collect_points(tmp_path)
    counts = [(t.name, len(t.points)) for t in collected]
    assert counts == [("Genki", GENKI_COUNT), ("Quartet", QUARTET_COUNT)]


def test_later_chapters_are_left_out(tmp_path: Path) -> None:
    write_levels(tmp_path, genki_chapters=25, quartet_chapters=5)
    points = SEED.all_points(SEED.collect_points(tmp_path))
    assert not [p for p in points if p.startswith("genki 24 ")]
    assert not [p for p in points if p.startswith("genki 25 ")]
    assert not [p for p in points if p.startswith("quartet 4 ")]
    assert not [p for p in points if p.startswith("quartet 5 ")]


def test_first_and_last_chapters_are_included(tmp_path: Path) -> None:
    write_levels(tmp_path)
    points = SEED.all_points(SEED.collect_points(tmp_path))
    assert "genki 1 point 1" in points
    assert "genki 23 point 23" in points
    assert "quartet 1 point 1" in points
    assert "quartet 3 point 3" in points


def test_points_run_genki_then_quartet_in_chapter_order(
    tmp_path: Path,
) -> None:
    write_levels(tmp_path)
    points = SEED.all_points(SEED.collect_points(tmp_path))
    expected = [
        *[
            point
            for chapter in range(1, 24)
            for point in chapter_points("genki", chapter, chapter)
        ],
        *[
            point
            for chapter in range(1, 4)
            for point in chapter_points("quartet", chapter, chapter)
        ],
    ]
    assert points == expected


def test_chapter_10_comes_after_chapter_9(tmp_path: Path) -> None:
    # Chapters go by number, not by file-name sorting.
    write_levels(tmp_path)
    points = SEED.all_points(SEED.collect_points(tmp_path))
    assert points.index("genki 9 point 1") < points.index("genki 10 point 1")


def test_other_files_in_the_folders_are_ignored(tmp_path: Path) -> None:
    write_levels(tmp_path)
    (tmp_path / "genki" / "notes.txt").write_text(
        "Grammar:\nstray\n", encoding="utf-8"
    )
    (tmp_path / "other").mkdir()
    write_chapter(tmp_path, "other", 1, "Grammar:\nstray\n")
    points = SEED.all_points(SEED.collect_points(tmp_path))
    assert "stray" not in points


def test_missing_chapter_fails(tmp_path: Path) -> None:
    write_levels(tmp_path)
    (tmp_path / "genki" / "genki_ch12.txt").unlink()
    with pytest.raises(SEED.TextbookError, match="genki_ch12.txt"):
        SEED.collect_points(tmp_path)


def test_missing_quartet_folder_fails(tmp_path: Path) -> None:
    write_levels(tmp_path, quartet_chapters=0)
    with pytest.raises(SEED.TextbookError, match="quartet_ch01.txt"):
        SEED.collect_points(tmp_path)


def test_missing_later_chapters_are_not_needed(tmp_path: Path) -> None:
    # Genki 24 and Quartet 4 are not read, so they may be missing.
    write_levels(tmp_path, genki_chapters=23, quartet_chapters=3)
    counts = [len(t.points) for t in SEED.collect_points(tmp_path)]
    assert counts == [GENKI_COUNT, QUARTET_COUNT]


def test_collect_takes_a_custom_textbook_table(tmp_path: Path) -> None:
    write_levels(tmp_path)
    table = [SEED.Textbook("Quartet", "quartet", "quartet_ch", 2, 2)]
    collected = SEED.collect_points(tmp_path, table)
    assert collected == [
        SEED.TextbookPoints(
            "Quartet", ("quartet 2 point 1", "quartet 2 point 2")
        )
    ]


def test_count_lines_list_each_textbook_and_the_total() -> None:
    collected = [
        SEED.TextbookPoints("Genki", ("a", "b", "c")),
        SEED.TextbookPoints("Quartet", ("d",)),
    ]
    assert SEED.count_lines(collected) == [
        "Genki: 3 points",
        "Quartet: 1 points",
        "Total: 4 points",
    ]


# ---------------------------------------------------------------------
# write_points: one point per line, never overwrite
# ---------------------------------------------------------------------


def test_writes_one_point_per_line(tmp_path: Path) -> None:
    output = tmp_path / "known_grammar.txt"
    SEED.write_points(["～てから (after doing)", "Nによると"], output)
    assert output.read_bytes() == (
        "～てから (after doing)\nNによると\n".encode()
    )


def test_written_file_loads_back_unchanged(tmp_path: Path) -> None:
    points = ["Particles: を、で", "～とおり（に）／Nどおり（に）", "～なら"]
    output = tmp_path / "known_grammar.txt"
    SEED.write_points(points, output)
    assert load_known_grammar(output) == points


def test_write_refuses_an_existing_file(tmp_path: Path) -> None:
    output = tmp_path / "known_grammar.txt"
    output.write_text("# my own list\n～なら\n", encoding="utf-8")
    with pytest.raises(FileExistsError):
        SEED.write_points(["new"], output)
    assert output.read_text(encoding="utf-8") == "# my own list\n～なら\n"


def test_write_into_a_missing_folder_fails(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        SEED.write_points(["～なら"], tmp_path / "missing" / "out.txt")


# ---------------------------------------------------------------------
# main
# ---------------------------------------------------------------------


def run_main(levels_dir: Path, output: Path) -> int:
    return SEED.main([str(levels_dir), str(output)])


def test_main_writes_the_file_and_prints_counts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_levels(tmp_path / "levels")
    output = tmp_path / "known_grammar.txt"
    assert run_main(tmp_path / "levels", output) == SEED.EXIT_SUCCESS
    lines = output.read_text(encoding="utf-8").splitlines()
    assert len(lines) == GENKI_COUNT + QUARTET_COUNT
    printed = capsys.readouterr().out.splitlines()
    assert printed[:3] == [
        f"Genki: {GENKI_COUNT} points",
        f"Quartet: {QUARTET_COUNT} points",
        f"Total: {GENKI_COUNT + QUARTET_COUNT} points",
    ]
    assert printed[3] == f"Wrote {output}"


def test_main_refuses_an_existing_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_levels(tmp_path / "levels")
    output = tmp_path / "known_grammar.txt"
    output.write_text("# hand-edited\n", encoding="utf-8")
    assert run_main(tmp_path / "levels", output) == SEED.EXIT_OUTPUT_EXISTS
    assert output.read_text(encoding="utf-8") == "# hand-edited\n"
    assert "not overwritten" in capsys.readouterr().err


def test_main_refuses_an_empty_existing_output(tmp_path: Path) -> None:
    # Even an empty file is kept: the script never overwrites.
    write_levels(tmp_path / "levels")
    output = tmp_path / "known_grammar.txt"
    output.touch()
    assert run_main(tmp_path / "levels", output) == SEED.EXIT_OUTPUT_EXISTS
    assert output.read_bytes() == b""


def test_main_refuses_before_reading_the_textbooks(tmp_path: Path) -> None:
    # The levels folder does not exist, but the refusal comes first.
    output = tmp_path / "known_grammar.txt"
    output.write_text("kept\n", encoding="utf-8")
    assert run_main(tmp_path / "missing", output) == SEED.EXIT_OUTPUT_EXISTS


def test_main_second_run_is_refused(tmp_path: Path) -> None:
    write_levels(tmp_path / "levels")
    output = tmp_path / "known_grammar.txt"
    assert run_main(tmp_path / "levels", output) == SEED.EXIT_SUCCESS
    first = output.read_bytes()
    assert run_main(tmp_path / "levels", output) == SEED.EXIT_OUTPUT_EXISTS
    assert output.read_bytes() == first


def test_main_missing_chapter_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_levels(tmp_path / "levels")
    (tmp_path / "levels" / "quartet" / "quartet_ch03.txt").unlink()
    output = tmp_path / "known_grammar.txt"
    assert run_main(tmp_path / "levels", output) == SEED.EXIT_TEXTBOOK_ERROR
    assert not output.exists()
    assert "quartet_ch03.txt" in capsys.readouterr().err


def test_main_missing_levels_folder_fails(tmp_path: Path) -> None:
    output = tmp_path / "known_grammar.txt"
    assert run_main(tmp_path / "missing", output) == SEED.EXIT_TEXTBOOK_ERROR
    assert not output.exists()


def test_main_unwritable_output_folder_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_levels(tmp_path / "levels")
    output = tmp_path / "no_such_folder" / "known_grammar.txt"
    assert run_main(tmp_path / "levels", output) == SEED.EXIT_WRITE_ERROR
    assert "no_such_folder" in capsys.readouterr().err


def test_main_needs_both_arguments(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as raised:
        SEED.main([str(tmp_path)])
    assert raised.value.code == 2


def test_exit_codes_are_distinct_and_skip_1_and_2() -> None:
    codes = [
        SEED.EXIT_SUCCESS,
        SEED.EXIT_OUTPUT_EXISTS,
        SEED.EXIT_TEXTBOOK_ERROR,
        SEED.EXIT_WRITE_ERROR,
    ]
    assert len(set(codes)) == len(codes)
    assert 1 not in codes
    assert 2 not in codes
