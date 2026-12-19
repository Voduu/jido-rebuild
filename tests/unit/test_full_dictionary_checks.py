"""Tests for the full-dictionary checks, on made-up data only."""

import json
from pathlib import Path

import pytest
import support.full_dictionary_checks as checks
from support.full_dictionary_checks import (
    KANJI_AND_KANA_TEXTS,
    KANJI_TEXTS_ONLY,
    DownstepRangeOffender,
    FallbackRowOffender,
    HiddenSenseOffender,
    PitchCoverage,
    RoundTripOffender,
    SeparatorOffender,
    UnclassifiedCode,
    WrittenFormReading,
    find_fallback_row_offenders,
    find_hidden_sense_offenders,
    find_out_of_range_downsteps,
    find_round_trip_offenders,
    find_rowless_common_form_entries,
    find_separator_offenders,
    find_unclassified_codes,
    first_numbers_by_row,
    is_classified,
    measure_pitch_coverage,
    same_in_hiragana,
    written_form_readings,
)
from support.made_up_jmdict import entry, reading, sense

from jido.cards.furigana import FuriganaIndex, load_furigana
from jido.cards.notes import NO_LABEL_CODES, PART_OF_SPEECH_LABELS
from jido.cards.pitch import PitchIndex, PitchMatch, load_pitch
from jido.lookup.index import LookupIndexes, build_indexes
from jido.lookup.jmdict import Dictionary, load_jmdict
from jido.lookup.matching import MatchType, find_matches
from jido.resolution.decisions import SENSE_SEPARATOR


def load(tmp_path: Path, entries: list[dict]) -> Dictionary:
    # build() in made_up_jmdict returns indexes; the checks take the
    # dictionary, so the same file shape is written and loaded here.
    data = {
        "version": "9.9.9",
        "languages": ["eng"],
        "commonOnly": False,
        "dictDate": "2000-01-01",
        "tags": {},
        "words": entries,
    }
    path = tmp_path / "jmdict.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return load_jmdict(path)


def clean_entries() -> list[dict]:
    return [
        # A katakana variant whose senses a kept reading also reaches.
        entry(
            "100",
            ["開く"],
            ["ひらく", "ヒラく"],
            [sense(["to open"], ["v5k"]), sense(["to bloom"], ["v5k"])],
        ),
        # A reading restricted to one kanji form, with its own sense.
        entry(
            "200",
            ["上る", "登る"],
            ["のぼる", reading("あがる", ["上る"])],
            [
                sense(["to ascend"], ["v5r"]),
                sense(["to go up"], ["v5r"], kanji=["上る"], kana=["あがる"]),
            ],
        ),
        # A reading with no sense: dropped, and it reaches nothing.
        entry(
            "300",
            ["食べる"],
            ["たべる", "くう"],
            [sense(["to eat"], ["v1"], kana=["たべる"])],
        ),
        # A usually-kana entry and a kana-only entry.
        entry(
            "400",
            ["美味しい"],
            ["おいしい"],
            [sense(["delicious"], ["adj-i"], misc=["uk"])],
        ),
        entry("500", [], ["コーヒー"], [sense(["coffee"])]),
        # A gloss with a slash but not the separator.
        entry(
            "600", ["及び"], ["および"], [sense(["and/or", "a /b", "c/ d"])]
        ),
    ]


# ---------------------------------------------------------------------
# A. The separator check
# ---------------------------------------------------------------------


def test_separator_check_passes_clean_data(tmp_path: Path) -> None:
    assert find_separator_offenders(load(tmp_path, clean_entries())) == []


def test_separator_check_finds_a_planted_gloss(tmp_path: Path) -> None:
    planted = entry(
        "900",
        ["表"],
        ["ひょう"],
        [sense(["table"]), sense(["chart", "either / or"])],
    )
    dictionary = load(tmp_path, [*clean_entries(), planted])
    assert find_separator_offenders(dictionary) == [
        SeparatorOffender("900", 2, "either / or")
    ]


def test_separator_check_finds_every_planted_gloss(tmp_path: Path) -> None:
    planted = [
        entry("901", ["甲"], ["こう"], [sense(["a / b", "c / d"])]),
        entry("902", [], ["おつ"], [sense([" / "])]),
    ]
    dictionary = load(tmp_path, [*clean_entries(), *planted])
    assert find_separator_offenders(dictionary) == [
        SeparatorOffender("901", 1, "a / b"),
        SeparatorOffender("901", 1, "c / d"),
        SeparatorOffender("902", 1, " / "),
    ]


def test_separator_check_uses_the_real_separator(tmp_path: Path) -> None:
    gloss = f"x{SENSE_SEPARATOR}y"
    planted = entry("903", ["乙"], ["おつ"], [sense([gloss])])
    offenders = find_separator_offenders(load(tmp_path, [planted]))
    assert [offender.gloss for offender in offenders] == [gloss]


# ---------------------------------------------------------------------
# B. The twin-rule check
# ---------------------------------------------------------------------


def test_twin_rule_check_passes_clean_data(tmp_path: Path) -> None:
    assert find_hidden_sense_offenders(load(tmp_path, clean_entries())) == []


def test_twin_rule_check_passes_empty_dictionary(tmp_path: Path) -> None:
    assert find_hidden_sense_offenders(load(tmp_path, [])) == []


def test_twin_rule_check_finds_a_sense_only_the_variant_reaches(
    tmp_path: Path,
) -> None:
    # Sense 2 applies to the katakana variant ヒラく only. The reading
    # prompt hides ヒラく next to ひらく, so sense 2 can never be chosen
    # when 開く is typed.
    planted = entry(
        "910",
        ["開く"],
        ["ひらく", "ヒラく"],
        [
            sense(["to open"], ["v5k"], kana=["ひらく"]),
            sense(["to bloom"], ["v5k"], kana=["ヒラく"]),
        ],
    )
    dictionary = load(tmp_path, [planted])
    assert find_hidden_sense_offenders(dictionary) == [
        HiddenSenseOffender(
            entry_id="910",
            typed_form="開く",
            match_type="primary_form",
            sense_number=2,
            readings=("ヒラく",),
        )
    ]


def test_twin_rule_check_finds_it_for_every_kanji_form(
    tmp_path: Path,
) -> None:
    planted = entry(
        "920",
        ["開く", "披く"],
        ["ひらく", "ヒラく"],
        [
            sense(["to open"], ["v5k"], kana=["ひらく"]),
            sense(["to bloom"], ["v5k"], kana=["ヒラく"]),
        ],
    )
    offenders = find_hidden_sense_offenders(load(tmp_path, [planted]))
    assert [(o.typed_form, o.match_type) for o in offenders] == [
        ("開く", "primary_form"),
        ("披く", "alternate_form"),
    ]


def test_twin_rule_typing_the_variant_reaches_its_sense(
    tmp_path: Path,
) -> None:
    # Kana input offers only the typed reading, so typing ヒラく
    # reaches sense 2; only the kanji input hides it. Sense 2 carries
    # uk, so the first lookup matches the typed ヒラく.
    planted = entry(
        "930",
        ["開く"],
        ["ひらく", "ヒラく"],
        [
            sense(["to open"], ["v5k"], kana=["ひらく"]),
            sense(["to bloom"], ["v5k"], kana=["ヒラく"], misc=["uk"]),
        ],
    )
    dictionary = load(tmp_path, [planted])
    (variant,) = find_matches("ヒラく", build_indexes(dictionary))
    assert variant.match_type is MatchType.USUALLY_KANA
    offenders = find_hidden_sense_offenders(dictionary)
    assert {o.typed_form for o in offenders} == {"開く"}


def test_twin_rule_check_ignores_a_variant_without_its_own_sense(
    tmp_path: Path,
) -> None:
    planted = entry(
        "940",
        ["開く"],
        ["ひらく", "ヒラく"],
        [sense(["to open"], ["v5k"], kana=["ひらく", "ヒラく"])],
    )
    assert find_hidden_sense_offenders(load(tmp_path, [planted])) == []


def test_twin_rule_check_lists_each_hidden_sense(tmp_path: Path) -> None:
    planted = entry(
        "950",
        ["開く"],
        ["ひらく", "ヒラく"],
        [
            sense(["to open"], ["v5k"], kana=["ひらく"]),
            sense(["to bloom"], ["v5k"], kana=["ヒラく"]),
            sense(["to found"], ["v5k"], kana=["ヒラく"]),
        ],
    )
    offenders = find_hidden_sense_offenders(load(tmp_path, [planted]))
    assert [o.sense_number for o in offenders] == [2, 3]


# ---------------------------------------------------------------------
# C. The part-of-speech classification check
# ---------------------------------------------------------------------

# Made-up codes that JMdict does not use, so they stay unclassified
# whatever the label table and NO_LABEL_CODES hold.
NEW_CODE = "zz-new"
OTHER_NEW_CODE = "zz-other"


def test_classification_check_passes_clean_data(tmp_path: Path) -> None:
    # The clean entries use v5k, v5r, v1, adj-i and n.
    assert find_unclassified_codes(load(tmp_path, clean_entries())) == []


def test_classification_check_passes_empty_dictionary(
    tmp_path: Path,
) -> None:
    assert find_unclassified_codes(load(tmp_path, [])) == []


def test_classification_check_accepts_labeled_and_no_label_codes(
    tmp_path: Path,
) -> None:
    planted = entry(
        "910",
        ["甲"],
        ["こう"],
        [sense(["a"], ["vs", "vs-i", "suf"]), sense(["b"], ["n", "adj-no"])],
    )
    assert find_unclassified_codes(load(tmp_path, [planted])) == []


def test_classification_check_finds_a_new_code(tmp_path: Path) -> None:
    planted = entry(
        "911", ["乙"], ["おつ"], [sense(["a"], ["v5r", NEW_CODE, "vi"])]
    )
    dictionary = load(tmp_path, [*clean_entries(), planted])
    assert find_unclassified_codes(dictionary) == [
        UnclassifiedCode(NEW_CODE, 1)
    ]


def test_classification_check_counts_senses(tmp_path: Path) -> None:
    planted = [
        entry(
            "912",
            ["丙"],
            ["へい"],
            [sense(["a"], [NEW_CODE]), sense(["b"], [NEW_CODE, "n"])],
        ),
        entry("913", [], ["てい"], [sense(["c"], [NEW_CODE])]),
    ]
    dictionary = load(tmp_path, planted)
    assert find_unclassified_codes(dictionary) == [
        UnclassifiedCode(NEW_CODE, 3)
    ]


def test_classification_check_counts_a_repeated_code_once(
    tmp_path: Path,
) -> None:
    planted = entry(
        "914", ["丁"], ["てい"], [sense(["a"], [NEW_CODE, NEW_CODE])]
    )
    assert find_unclassified_codes(load(tmp_path, [planted])) == [
        UnclassifiedCode(NEW_CODE, 1)
    ]


def test_classification_check_sorts_by_sense_count(tmp_path: Path) -> None:
    planted = entry(
        "915",
        ["戊"],
        ["ぼ"],
        [
            sense(["a"], [NEW_CODE]),
            sense(["b"], [OTHER_NEW_CODE]),
            sense(["c"], [OTHER_NEW_CODE]),
        ],
    )
    assert find_unclassified_codes(load(tmp_path, [planted])) == [
        UnclassifiedCode(OTHER_NEW_CODE, 2),
        UnclassifiedCode(NEW_CODE, 1),
    ]


def test_classification_check_sorts_equal_counts_by_code(
    tmp_path: Path,
) -> None:
    planted = entry(
        "916",
        ["己"],
        ["き"],
        [sense(["a"], [OTHER_NEW_CODE]), sense(["b"], [NEW_CODE])],
    )
    assert find_unclassified_codes(load(tmp_path, [planted])) == [
        UnclassifiedCode(NEW_CODE, 1),
        UnclassifiedCode(OTHER_NEW_CODE, 1),
    ]


def test_classification_check_ignores_codes_only_in_the_tags_table(
    tmp_path: Path,
) -> None:
    # Only codes on senses count; the tags table is not read. The
    # made-up file's table is empty, and v5uru is on no sense.
    assert find_unclassified_codes(load(tmp_path, clean_entries())) == []


def test_is_classified_for_each_kind_of_code() -> None:
    assert is_classified("vt")
    assert "vt" in PART_OF_SPEECH_LABELS
    assert is_classified("n")
    assert "n" in NO_LABEL_CODES
    assert not is_classified(NEW_CODE)
    assert not is_classified("")


# ---------------------------------------------------------------------
# D. The furigana round-trip check
# ---------------------------------------------------------------------


def furigana_row(text: str, reading: str, *parts: tuple[str, ...]) -> dict:
    """Return a made-up row; a part is (ruby,) or (ruby, rt)."""
    furigana = []
    for part in parts:
        if len(part) == 1:
            furigana.append({"ruby": part[0]})
        else:
            furigana.append({"ruby": part[0], "rt": part[1]})
    return {"text": text, "reading": reading, "furigana": furigana}


def load_rows(tmp_path: Path, rows: list[dict]) -> FuriganaIndex:
    path = tmp_path / "furigana.json"
    path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    return load_furigana(path)


def clean_furigana_rows() -> list[dict]:
    return [
        # Okurigana after a bracket.
        furigana_row("食べる", "たべる", ("食", "た"), ("べ",), ("る",)),
        # Two kanji, each with its own bracket.
        furigana_row("漢字", "かんじ", ("漢", "かん"), ("字", "じ")),
        # Kana before a kanji: bracket_format writes a space.
        furigana_row("お風呂", "おふろ", ("お",), ("風呂", "ふろ")),
        # Kana between two bracketed kanji.
        furigana_row(
            "食べ物", "たべもの", ("食", "た"), ("べ",), ("物", "もの")
        ),
        # A kana ruby with an rt (the counter ヶ).
        furigana_row(
            "何ヶ月",
            "なんかげつ",
            ("何", "なん"),
            ("ヶ", "か"),
            ("月", "げつ"),
        ),
        # A ruby that holds kana.
        furigana_row("真っ赤", "まっか", ("真っ赤", "まっか")),
        # The iteration mark under its own bracket.
        furigana_row("人々", "ひとびと", ("人", "ひと"), ("々", "びと")),
    ]


def test_round_trip_check_passes_clean_rows(tmp_path: Path) -> None:
    index = load_rows(tmp_path, clean_furigana_rows())
    assert find_round_trip_offenders(index) == []


def test_round_trip_check_passes_empty_file(tmp_path: Path) -> None:
    assert find_round_trip_offenders(load_rows(tmp_path, [])) == []


def test_round_trip_check_accepts_the_other_kana_script(
    tmp_path: Path,
) -> None:
    # The ruby ゴミ is katakana and the reading is hiragana.
    rows = [
        furigana_row("ゴミ箱", "ごみばこ", ("ゴミ",), ("箱", "ばこ")),
        # And the other way round.
        furigana_row(
            "くすくす笑う",
            "クスクスわらう",
            ("くすくす",),
            ("笑", "わら"),
            ("う",),
        ),
    ]
    assert find_round_trip_offenders(load_rows(tmp_path, rows)) == []


def test_round_trip_check_finds_a_planted_row(tmp_path: Path) -> None:
    # The segments spell たべる but the reading says たべれ.
    planted = furigana_row("食べる", "たべれ", ("食", "た"), ("べ",), ("る",))
    rows = [*clean_furigana_rows(), planted]
    assert find_round_trip_offenders(load_rows(tmp_path, rows)) == [
        RoundTripOffender("食べる", "たべれ", "食[た]べる", "たべる")
    ]


def test_round_trip_check_finds_a_base_rule_failure(tmp_path: Path) -> None:
    # A ruby with a space splits the base, so 漢 is kept as text.
    planted = furigana_row("漢字", "かんじ", ("漢 字", "かんじ"))
    assert find_round_trip_offenders(load_rows(tmp_path, [planted])) == [
        RoundTripOffender("漢字", "かんじ", "漢 字[かんじ]", "漢かんじ")
    ]


def test_round_trip_check_lists_each_offender_in_order(
    tmp_path: Path,
) -> None:
    rows = [
        furigana_row("開く", "ひらく", ("開", "あ"), ("く",)),
        furigana_row("漢字", "かんじ", ("漢", "かん"), ("字", "じ")),
        furigana_row("開く", "あく", ("開", "ひら"), ("く",)),
    ]
    assert find_round_trip_offenders(load_rows(tmp_path, rows)) == [
        RoundTripOffender("開く", "ひらく", "開[あ]く", "あく"),
        RoundTripOffender("開く", "あく", "開[ひら]く", "ひらく"),
    ]


def test_same_in_hiragana() -> None:
    assert same_in_hiragana("ゴミばこ", "ごみばこ")
    assert same_in_hiragana("ルート", "るーと")
    assert same_in_hiragana("", "")
    assert not same_in_hiragana("たべる", "たべれ")
    # Kanji is not converted, so it never matches its reading.
    assert not same_in_hiragana("漢", "かん")


# ---------------------------------------------------------------------
# E. The pitch fallback checks
# ---------------------------------------------------------------------


def indexes_of(dictionary: Dictionary) -> LookupIndexes:
    return build_indexes(dictionary)


def load_pitch_rows(tmp_path: Path, rows: list[str]) -> PitchIndex:
    path = tmp_path / "accents.txt"
    path.write_text("".join(row + "\n" for row in rows), encoding="utf-8")
    return load_pitch(path)


def common_first_form(raw_entry: dict) -> dict:
    # entry() marks every form alike; this makes only the first
    # kanji form common, as ゴミ箱 is in the real entry.
    for form in raw_entry["kanji"]:
        form["common"] = False
    raw_entry["kanji"][0]["common"] = True
    return raw_entry


def pitch_entries() -> list[dict]:
    return [
        # The ゴミ箱 shape: the common form has no row, a sibling does.
        common_first_form(
            entry("100", ["ゴミ箱", "ごみ箱"], ["ごみばこ"], [sense(["bin"])])
        ),
        # Common kana form without a row, kanji sibling with one.
        entry("200", ["美味しい"], ["おいしい"], [sense(["tasty"])], True),
        # The common form has its own row: not counted.
        entry("300", ["箸"], ["はし"], [sense(["chopsticks"])], True),
        # No form has a row at all: not counted.
        entry("400", ["甲", "乙"], ["こう"], [sense(["first"])], True),
    ]


PITCH_ROWS = [
    "ごみ箱\tごみばこ\t0,2,3",
    "美味しい\tおいしい\t0,3",
    "箸\tはし\t1",
]


def test_written_form_readings_follow_applies_to(tmp_path: Path) -> None:
    dictionary = load(
        tmp_path,
        [
            entry(
                "100",
                ["上る", "登る"],
                ["のぼる", reading("あがる", ["上る"])],
                [sense(["to go up"])],
            )
        ],
    )
    the_entry = dictionary.entry("100")
    assert written_form_readings(the_entry, KANJI_TEXTS_ONLY) == [
        WrittenFormReading("上る", False, "のぼる"),
        WrittenFormReading("上る", False, "あがる"),
        WrittenFormReading("登る", False, "のぼる"),
    ]
    assert written_form_readings(the_entry, KANJI_AND_KANA_TEXTS)[3:] == [
        WrittenFormReading("のぼる", False, "のぼる"),
        WrittenFormReading("あがる", False, "あがる"),
    ]


def test_rowless_common_forms_with_kanji_texts_only(tmp_path: Path) -> None:
    dictionary = load(tmp_path, pitch_entries())
    index = load_pitch_rows(tmp_path, PITCH_ROWS)
    found = find_rowless_common_form_entries(
        dictionary, index, KANJI_TEXTS_ONLY
    )
    assert found == ["100"]


def test_rowless_common_forms_with_kana_texts(tmp_path: Path) -> None:
    # The common kana forms おいしい and はし have no row of their
    # own, while their kanji forms do. Every common word written in
    # kanji is counted this way, which is why this reading of
    # "written form" gives a far larger number on the real files.
    dictionary = load(tmp_path, pitch_entries())
    index = load_pitch_rows(tmp_path, PITCH_ROWS)
    found = find_rowless_common_form_entries(
        dictionary, index, KANJI_AND_KANA_TEXTS
    )
    assert found == ["100", "200", "300"]


def test_rowless_common_forms_ignore_an_uncommon_rowless_form(
    tmp_path: Path,
) -> None:
    # ごみ箱 lacks a row and ゴミ箱 has one, but ごみ箱 is uncommon.
    dictionary = load(tmp_path, pitch_entries()[:1])
    index = load_pitch_rows(tmp_path, ["ゴミ箱\tごみばこ\t3"])
    assert (
        find_rowless_common_form_entries(dictionary, index, KANJI_TEXTS_ONLY)
        == []
    )


def test_first_numbers_by_row_reads_labels_and_keeps_the_first() -> None:
    rows = [
        "２つ\tふたつ\t(副)0,(名)3",
        "語\tご\t2",
        "語\tご\t1",
        "Ａ\tエー\t1",
    ]
    assert first_numbers_by_row(rows) == {
        ("２つ", "ふたつ"): 0,
        ("語", "ご"): 2,
        ("Ａ", "エー"): 1,
    }


def test_fallback_row_check_passes_real_rows(tmp_path: Path) -> None:
    dictionary = load(tmp_path, pitch_entries())
    index = load_pitch_rows(tmp_path, PITCH_ROWS)
    assert (
        find_fallback_row_offenders(
            dictionary, index, PITCH_ROWS, indexes_of(dictionary)
        )
        == []
    )


def test_fallback_row_check_finds_a_row_missing_from_the_file(
    tmp_path: Path,
) -> None:
    # The index has the ごみ箱 row; the raw rows given to the check
    # do not, as if the loader had invented it.
    dictionary = load(tmp_path, pitch_entries()[:1])
    index = load_pitch_rows(tmp_path, PITCH_ROWS[:1])
    assert find_fallback_row_offenders(
        dictionary, index, [], indexes_of(dictionary)
    ) == [
        FallbackRowOffender("100", "ゴミ箱", "ごみばこ", "ごみ箱", 0),
        FallbackRowOffender("100", "ごみばこ", "ごみばこ", "ごみ箱", 0),
    ]


def test_fallback_row_check_finds_a_wrong_number(tmp_path: Path) -> None:
    dictionary = load(tmp_path, pitch_entries()[:1])
    index = load_pitch_rows(tmp_path, PITCH_ROWS[:1])
    offenders = find_fallback_row_offenders(
        dictionary, index, ["ごみ箱\tごみばこ\t2,0"], indexes_of(dictionary)
    )
    assert [offender.typed_form for offender in offenders] == [
        "ゴミ箱",
        "ごみばこ",
    ]


def test_fallback_row_check_accepts_a_katakana_reading_row(
    tmp_path: Path,
) -> None:
    dictionary = load(
        tmp_path,
        [
            common_first_form(
                entry("100", ["Ａ判", "Ａ版"], ["えーばん"], [sense(["a"])])
            )
        ],
    )
    rows = ["Ａ版\tエーばん\t1"]
    index = load_pitch_rows(tmp_path, rows)
    assert (
        find_fallback_row_offenders(
            dictionary, index, rows, indexes_of(dictionary)
        )
        == []
    )


def test_pitch_coverage_counts(tmp_path: Path) -> None:
    dictionary = load(tmp_path, pitch_entries())
    index = load_pitch_rows(tmp_path, PITCH_ROWS)
    # Pairs: 100 has ゴミ箱 (step 2), ごみ箱 (step 1), ごみばこ
    # (step 2); 200 has 美味しい (step 1), おいしい (step 2); 300 has
    # 箸 (step 1), はし (step 2); 400 has 甲, 乙, こう (none).
    coverage = measure_pitch_coverage(
        dictionary, index, indexes_of(dictionary)
    )
    assert coverage == PitchCoverage(
        pairs=10,
        step_1_typed_reading_row=3,
        step_2_sibling_reading_row=4,
        step_3_typed_empty_row=0,
        step_4_kana_sibling_empty_row=0,
        pairs_without_row=3,
        entries=4,
        entries_without_row=1,
    )


def empty_row_entries() -> list[dict]:
    return [
        # A kana-only word with its own empty-reading row: step 3.
        entry("500", [], ["ああ"], [sense(["like that"])]),
        # こう belongs to this entry alone: 甲 takes its empty-reading
        # row (step 4), and こう typed takes it as its own (step 3).
        entry("600", ["甲"], ["こう"], [sense(["first"])]),
        # おつ belongs to two entries: 乙 gets no row (step 4 refused),
        # while both entries' おつ typed in kana take it (step 3).
        entry("700", ["乙"], ["おつ"], [sense(["second"])]),
        entry("701", [], ["おつ"], [sense(["chic"])]),
    ]


EMPTY_ROWS = ["ああ\t\t0", "こう\t\t1", "おつ\t\t2"]


def test_pitch_coverage_counts_the_empty_reading_steps(
    tmp_path: Path,
) -> None:
    dictionary = load(tmp_path, empty_row_entries())
    index = load_pitch_rows(tmp_path, EMPTY_ROWS)
    coverage = measure_pitch_coverage(
        dictionary, index, indexes_of(dictionary)
    )
    # Pairs: ああ (step 3); 甲 (step 4), こう (step 3); 乙 (none),
    # おつ (step 3); 701's おつ (step 3).
    assert coverage == PitchCoverage(
        pairs=6,
        step_1_typed_reading_row=0,
        step_2_sibling_reading_row=0,
        step_3_typed_empty_row=4,
        step_4_kana_sibling_empty_row=1,
        pairs_without_row=1,
        entries=4,
        entries_without_row=0,
    )


def test_fallback_row_check_accepts_a_step_4_row(tmp_path: Path) -> None:
    dictionary = load(tmp_path, empty_row_entries())
    index = load_pitch_rows(tmp_path, EMPTY_ROWS)
    offenders = find_fallback_row_offenders(
        dictionary, index, EMPTY_ROWS, indexes_of(dictionary)
    )
    assert offenders == []


def test_rowless_common_forms_count_an_empty_reading_row(
    tmp_path: Path,
) -> None:
    # The common form 乙 has no row; its kana form おつ has an empty-
    # reading row, which counts as a row for the kana-text reading.
    raw = entry("700", ["乙"], ["おつ"], [sense(["second"])], True)
    dictionary = load(tmp_path, [raw])
    index = load_pitch_rows(tmp_path, ["おつ\t\t2"])
    found = find_rowless_common_form_entries(
        dictionary, index, KANJI_AND_KANA_TEXTS
    )
    assert found == ["700"]


# ---------------------------------------------------------------------
# The downstep range check
# ---------------------------------------------------------------------


def test_range_check_passes_rows_that_fit(tmp_path: Path) -> None:
    dictionary = load(tmp_path, pitch_entries())
    index = load_pitch_rows(tmp_path, PITCH_ROWS)
    assert (
        find_out_of_range_downsteps(dictionary, index, indexes_of(dictionary))
        == []
    )


def test_range_check_passes_a_row_the_lookup_skips(tmp_path: Path) -> None:
    # The real 言論機関 row: lookup_pitch skips it, so no result.
    raw = entry("800", ["言論機関"], ["げんろんきかん"], [sense(["media"])])
    dictionary = load(tmp_path, [raw])
    index = load_pitch_rows(tmp_path, ["言論機関\tげんろんきかん\t8,7"])
    assert (
        find_out_of_range_downsteps(dictionary, index, indexes_of(dictionary))
        == []
    )


def test_range_check_passes_an_odaka_row(tmp_path: Path) -> None:
    raw = entry("300", ["箸"], ["はし"], [sense(["chopsticks"])])
    dictionary = load(tmp_path, [raw])
    index = load_pitch_rows(tmp_path, ["箸\tはし\t2"])
    assert (
        find_out_of_range_downsteps(dictionary, index, indexes_of(dictionary))
        == []
    )


def test_range_check_finds_a_lookup_that_returns_too_large(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A lookup without the range rule, planted in the support module,
    # stands in for a regression in lookup_pitch.
    def lookup_without_range_rule(
        index: PitchIndex,
        the_entry: object,
        typed_form: str,
        the_reading: str,
        lookup_indexes: LookupIndexes,
    ) -> PitchMatch:
        return PitchMatch(3, typed_form, used_fallback=False)

    monkeypatch.setattr(checks, "lookup_pitch", lookup_without_range_rule)
    raw = entry("300", ["箸"], ["はし"], [sense(["chopsticks"])])
    dictionary = load(tmp_path, [raw])
    index = load_pitch_rows(tmp_path, [])
    assert find_out_of_range_downsteps(
        dictionary, index, indexes_of(dictionary)
    ) == [
        DownstepRangeOffender("300", "箸", "はし", "箸", 3, 2),
        DownstepRangeOffender("300", "はし", "はし", "はし", 3, 2),
    ]


def test_range_check_counts_morae_not_characters(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # きょう has two morae; a planted downstep of 3 is too large, and
    # 2 is not.
    def lookup_returning(downstep: int) -> object:
        def lookup(*arguments: object) -> PitchMatch:
            return PitchMatch(downstep, "今日", used_fallback=False)

        return lookup

    raw = entry("900", ["今日"], ["きょう"], [sense(["today"])])
    dictionary = load(tmp_path, [raw])
    index = load_pitch_rows(tmp_path, [])
    monkeypatch.setattr(checks, "lookup_pitch", lookup_returning(2))
    assert (
        find_out_of_range_downsteps(dictionary, index, indexes_of(dictionary))
        == []
    )
    monkeypatch.setattr(checks, "lookup_pitch", lookup_returning(3))
    offenders = find_out_of_range_downsteps(
        dictionary, index, indexes_of(dictionary)
    )
    assert [offender.mora_count for offender in offenders] == [2, 2]


def test_pitch_coverage_counts_a_skipped_reading_row_as_missing(
    tmp_path: Path,
) -> None:
    # ルート's row with the reading has 9, too large for three morae,
    # so the lookup uses its empty-reading row: step 3, not step 1.
    raw = entry("950", [], ["ルート"], [sense(["route"])])
    dictionary = load(tmp_path, [raw])
    index = load_pitch_rows(tmp_path, ["ルート\tルート\t9", "ルート\t\t1"])
    coverage = measure_pitch_coverage(
        dictionary, index, indexes_of(dictionary)
    )
    assert coverage.step_1_typed_reading_row == 0
    assert coverage.step_3_typed_empty_row == 1
