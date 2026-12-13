"""Tests for the KANJIDIC2 measurements, on made-up data only."""

import json
from pathlib import Path

from support.kanjidic_checks import (
    JOUYOU_GRADES,
    KanjidicCoverage,
    jouyou_characters,
    measure_kanjidic,
)

from jido.cards.kanji import Kanjidic


def made_up_kanjidic(meanings: dict[str, tuple[str, ...]]) -> Kanjidic:
    return Kanjidic(
        meanings_by_character=meanings,
        version="9.9.9",
        dict_date=None,
        character_count=len(meanings),
    )


def write_raw(tmp_path: Path, grades: dict[str, int | None]) -> Path:
    characters = []
    for literal, grade in grades.items():
        entry: dict = {"literal": literal, "misc": {"grade": grade}}
        characters.append(entry)
    data = {"version": "9.9.9", "characters": characters}
    path = tmp_path / "kanjidic.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def test_jouyou_grades_are_one_to_six_and_eight() -> None:
    assert JOUYOU_GRADES == {1, 2, 3, 4, 5, 6, 8}


def test_jouyou_characters_keep_file_order(tmp_path: Path) -> None:
    path = write_raw(
        tmp_path,
        {"山": 1, "川": 9, "木": 8, "火": None, "水": 6, "金": 10, "土": 7},
    )
    assert jouyou_characters(path) == ["山", "木", "水"]


def test_entry_without_misc_is_not_jouyou(tmp_path: Path) -> None:
    path = tmp_path / "kanjidic.json"
    data = {"characters": [{"literal": "山"}, {"literal": "川", "misc": {}}]}
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert jouyou_characters(path) == []


def test_counts_with_and_without_meanings() -> None:
    kanjidic = made_up_kanjidic({"山": ("alpha",), "川": (), "木": ("beta",)})
    coverage = measure_kanjidic(kanjidic, [], 3, 35)
    assert coverage == KanjidicCoverage(
        characters=3,
        with_meanings=2,
        without_meanings=1,
        jouyou=0,
        long_lines=(),
    )


def test_line_at_the_limit_is_not_long() -> None:
    # "山: " is 3 characters, so 7 more make 10.
    kanjidic = made_up_kanjidic({"山": ("abcdefg",), "川": ("abcdefgh",)})
    coverage = measure_kanjidic(kanjidic, ["山", "川"], 3, 10)
    assert coverage.long_lines == ("川: abcdefgh",)


def test_cap_is_applied_before_measuring() -> None:
    kanjidic = made_up_kanjidic({"山": ("alpha", "beta", "gamma", "delta")})
    capped = measure_kanjidic(kanjidic, ["山"], 3, 22)
    uncapped = measure_kanjidic(kanjidic, ["山"], 4, 22)
    # "山: alpha, beta, gamma" is 22 characters.
    assert capped.long_lines == ()
    assert uncapped.long_lines == ("山: alpha, beta, gamma, delta",)


def test_only_jouyou_kanji_are_measured() -> None:
    kanjidic = made_up_kanjidic({"山": ("a" * 50,), "川": ("b" * 50,)})
    coverage = measure_kanjidic(kanjidic, ["川"], 3, 35)
    assert coverage.jouyou == 1
    assert coverage.long_lines == ("川: " + "b" * 50,)


def test_length_is_of_the_plain_text() -> None:
    # "&" counts as one character, not as "&amp;".
    kanjidic = made_up_kanjidic({"山": ("a&b",)})
    coverage = measure_kanjidic(kanjidic, ["山"], 3, 6)
    assert coverage.long_lines == ()


def test_jouyou_kanji_without_meanings_has_no_line() -> None:
    kanjidic = made_up_kanjidic({"山": ()})
    coverage = measure_kanjidic(kanjidic, ["山", "川"], 3, 0)
    assert coverage.long_lines == ()
    assert coverage.jouyou == 2
