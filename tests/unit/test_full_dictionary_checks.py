"""Tests for the full-dictionary checks, on made-up entries only."""

import json
from pathlib import Path

from support.full_dictionary_checks import (
    HiddenSenseOffender,
    SeparatorOffender,
    find_hidden_sense_offenders,
    find_separator_offenders,
)
from support.made_up_jmdict import entry, reading, sense

from jido.lookup.jmdict import Dictionary, load_jmdict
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
    # reaches sense 2; only the kanji input hides it.
    planted = entry(
        "930",
        ["開く"],
        ["ひらく", "ヒラく"],
        [
            sense(["to open"], ["v5k"], kana=["ひらく"]),
            sense(["to bloom"], ["v5k"], kana=["ヒラく"]),
        ],
    )
    offenders = find_hidden_sense_offenders(load(tmp_path, [planted]))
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
