"""Tests for jido.cards.kanji: the KANJIDIC2 loader, the override file
and the kanji info block.

The KANJIDIC2 data is made up here in the shape of the real file and
written to a temporary file. The meanings are invented ("alpha",
"beta") so no KANJIDIC2 text is committed. The golden tests on the
real file are in tests/integration/test_kanji_golden.py.
"""

import dataclasses
import json
from pathlib import Path

import pytest

from jido.cards.kanji import (
    OVERRIDES_FILE_NAME,
    Kanjidic,
    KanjidicFormatError,
    KanjidicMissingError,
    OverrideFormatError,
    block_line,
    kanji_block,
    kanji_lines,
    line_meanings,
    line_text,
    load_kanjidic,
    load_overrides,
)

BYTE_ORDER_MARK = "﻿"

# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------


def meaning(value: str, lang: str = "en") -> dict:
    return {"lang": lang, "value": value}


def group(*meanings: dict, readings: list | None = None) -> dict:
    # The real groups also hold readings; the loader ignores them.
    if readings is None:
        readings = [{"type": "ja_on", "value": "カ"}]
    return {"readings": readings, "meanings": list(meanings)}


def character(literal: str, *groups: dict, grade: int | None = None) -> dict:
    # The real entries carry codepoints, radicals, misc and more; the
    # loader reads only literal and readingMeaning.
    return {
        "literal": literal,
        "codepoints": [{"type": "ucs", "value": f"{ord(literal):x}"}],
        "misc": {"grade": grade, "strokeCounts": [1]},
        "readingMeaning": {"groups": list(groups), "nanori": []},
    }


def kanjidic_data(
    *characters: dict, dict_date: str | None = "2000-01-01"
) -> dict:
    data: dict = {
        "version": "9.9.9",
        "languages": ["en"],
        "fileVersion": 4,
        "databaseVersion": "2000-001",
        "characters": list(characters),
    }
    if dict_date is not None:
        data["dictDate"] = dict_date
    return data


def write_json(tmp_path: Path, data: object) -> Path:
    path = tmp_path / "kanjidic.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def load(tmp_path: Path, *characters: dict) -> Kanjidic:
    return load_kanjidic(write_json(tmp_path, kanjidic_data(*characters)))


def write_overrides(tmp_path: Path, text: str) -> Path:
    path = tmp_path / OVERRIDES_FILE_NAME
    path.write_text(text, encoding="utf-8")
    return path


def made_up_kanjidic(meanings: dict[str, tuple[str, ...]]) -> Kanjidic:
    # A Kanjidic built directly, for the block tests.
    return Kanjidic(
        meanings_by_character=meanings,
        version="9.9.9",
        dict_date=None,
        character_count=len(meanings),
    )


# Made-up meanings for the block tests. 山 has five, 川 has two, 木
# has one, 火 has none (as an entry without English meanings).
BLOCK_KANJIDIC = made_up_kanjidic(
    {
        "山": ("alpha", "beta", "gamma", "delta", "epsilon"),
        "川": ("zeta", "eta"),
        "木": ("theta",),
        "火": (),
    }
)
NO_OVERRIDES: dict[str, tuple[str, ...]] = {}


# ---------------------------------------------------------------------
# load_kanjidic: meanings
# ---------------------------------------------------------------------


def test_meanings_are_in_file_order(tmp_path: Path) -> None:
    kanjidic = load(
        tmp_path,
        character(
            "山", group(meaning("alpha"), meaning("beta"), meaning("gamma"))
        ),
    )
    assert kanjidic.meanings("山") == ("alpha", "beta", "gamma")


def test_meanings_run_across_groups_in_order(tmp_path: Path) -> None:
    kanjidic = load(
        tmp_path,
        character(
            "山",
            group(meaning("alpha"), meaning("beta")),
            group(meaning("gamma")),
            group(meaning("delta"), meaning("epsilon")),
        ),
    )
    assert kanjidic.meanings("山") == (
        "alpha",
        "beta",
        "gamma",
        "delta",
        "epsilon",
    )


def test_only_english_meanings_are_kept(tmp_path: Path) -> None:
    # The English release holds only "en", but the language is still
    # checked, so another release would not leak other languages.
    kanjidic = load(
        tmp_path,
        character(
            "山",
            group(
                meaning("alpha"),
                meaning("montagne", lang="fr"),
                meaning("beta"),
                meaning("montaña", lang="es"),
            ),
        ),
    )
    assert kanjidic.meanings("山") == ("alpha", "beta")


def test_main_meaning_stays_first_after_skipped_language(
    tmp_path: Path,
) -> None:
    kanjidic = load(
        tmp_path,
        character(
            "山", group(meaning("montagne", lang="fr"), meaning("alpha"))
        ),
    )
    assert kanjidic.meanings("山")[0] == "alpha"


def test_language_is_compared_exactly(tmp_path: Path) -> None:
    # "EN" and "eng" are not "en".
    kanjidic = load(
        tmp_path,
        character(
            "山",
            group(
                meaning("upper", lang="EN"),
                meaning("three", lang="eng"),
                meaning("alpha"),
            ),
        ),
    )
    assert kanjidic.meanings("山") == ("alpha",)


def test_no_english_meaning_gives_no_meanings(tmp_path: Path) -> None:
    kanjidic = load(
        tmp_path, character("山", group(meaning("montagne", lang="fr")))
    )
    assert kanjidic.meanings("山") == ()
    # The character is still counted and listed.
    assert "山" in kanjidic.meanings_by_character
    assert kanjidic.character_count == 1


def test_empty_meanings_list_gives_no_meanings(tmp_path: Path) -> None:
    assert load(tmp_path, character("山", group())).meanings("山") == ()


def test_empty_groups_list_gives_no_meanings(tmp_path: Path) -> None:
    assert load(tmp_path, character("山")).meanings("山") == ()


def test_missing_reading_meaning_gives_no_meanings(tmp_path: Path) -> None:
    entry = character("山", group(meaning("alpha")))
    del entry["readingMeaning"]
    assert load(tmp_path, entry).meanings("山") == ()


def test_null_reading_meaning_gives_no_meanings(tmp_path: Path) -> None:
    entry = character("山", group(meaning("alpha")))
    entry["readingMeaning"] = None
    assert load(tmp_path, entry).meanings("山") == ()


def test_character_missing_from_file_has_no_meanings(tmp_path: Path) -> None:
    kanjidic = load(tmp_path, character("山", group(meaning("alpha"))))
    assert kanjidic.meanings("川") == ()
    assert "川" not in kanjidic.meanings_by_character


def test_meaning_text_is_kept_as_written(tmp_path: Path) -> None:
    # Spaces, brackets and HTML characters are not changed on load;
    # escaping happens when the block is built.
    kanjidic = load(
        tmp_path,
        character("山", group(meaning("alpha (beta)"), meaning("a & <b>"))),
    )
    assert kanjidic.meanings("山") == ("alpha (beta)", "a & <b>")


def test_several_characters_each_get_their_meanings(tmp_path: Path) -> None:
    kanjidic = load(
        tmp_path,
        character("山", group(meaning("alpha"))),
        character("川", group(meaning("beta"), meaning("gamma"))),
    )
    assert kanjidic.meanings("山") == ("alpha",)
    assert kanjidic.meanings("川") == ("beta", "gamma")


def test_repeated_character_keeps_the_first_entry(tmp_path: Path) -> None:
    kanjidic = load(
        tmp_path,
        character("山", group(meaning("alpha"))),
        character("山", group(meaning("beta"))),
    )
    assert kanjidic.meanings("山") == ("alpha",)
    # character_count counts entries in the file.
    assert kanjidic.character_count == 2
    assert len(kanjidic.meanings_by_character) == 1


def test_meanings_are_tuples(tmp_path: Path) -> None:
    kanjidic = load(tmp_path, character("山", group(meaning("alpha"))))
    assert type(kanjidic.meanings("山")) is tuple


def test_mapping_is_read_only(tmp_path: Path) -> None:
    kanjidic = load(tmp_path, character("山", group(meaning("alpha"))))
    with pytest.raises(TypeError):
        kanjidic.meanings_by_character["川"] = ("beta",)  # type: ignore[index]


def test_kanjidic_is_frozen(tmp_path: Path) -> None:
    kanjidic = load(tmp_path, character("山", group(meaning("alpha"))))
    with pytest.raises(dataclasses.FrozenInstanceError):
        kanjidic.version = "1.0.0"  # type: ignore[misc]


# ---------------------------------------------------------------------
# load_kanjidic: version, dictDate and count
# ---------------------------------------------------------------------


def test_version_dict_date_and_count_are_exposed(tmp_path: Path) -> None:
    kanjidic = load(
        tmp_path,
        character("山", group(meaning("alpha"))),
        character("川", group(meaning("beta"))),
        character("木"),
    )
    assert kanjidic.version == "9.9.9"
    assert kanjidic.dict_date == "2000-01-01"
    assert kanjidic.character_count == 3


def test_missing_dict_date_gives_none(tmp_path: Path) -> None:
    data = kanjidic_data(character("山"), dict_date=None)
    assert load_kanjidic(write_json(tmp_path, data)).dict_date is None


def test_empty_characters_list_loads(tmp_path: Path) -> None:
    kanjidic = load(tmp_path)
    assert kanjidic.character_count == 0
    assert kanjidic.meanings("山") == ()


def test_extra_top_level_keys_are_ignored(tmp_path: Path) -> None:
    data = kanjidic_data(character("山", group(meaning("alpha"))))
    data["somethingNew"] = [1, 2, 3]
    assert load_kanjidic(write_json(tmp_path, data)).meanings("山") == (
        "alpha",
    )


def test_file_with_a_bom_loads(tmp_path: Path) -> None:
    path = tmp_path / "kanjidic.json"
    text = json.dumps(kanjidic_data(character("山", group(meaning("alpha")))))
    path.write_text(BYTE_ORDER_MARK + text, encoding="utf-8")
    assert load_kanjidic(path).meanings("山") == ("alpha",)


# ---------------------------------------------------------------------
# load_kanjidic: errors
# ---------------------------------------------------------------------


def test_missing_file_raises_a_clear_error(tmp_path: Path) -> None:
    path = tmp_path / "absent.json"
    with pytest.raises(KanjidicMissingError) as caught:
        load_kanjidic(path)
    assert str(caught.value) == f"the KANJIDIC2 file is not at {path}"


def test_missing_file_error_is_a_file_not_found_error(tmp_path: Path) -> None:
    # Callers that catch FileNotFoundError or OSError still catch it.
    with pytest.raises(FileNotFoundError):
        load_kanjidic(tmp_path / "absent.json")


def test_invalid_json_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "kanjidic.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(KanjidicFormatError, match="not valid UTF-8 JSON"):
        load_kanjidic(path)


def test_file_that_is_not_utf8_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "kanjidic.json"
    path.write_bytes(b'{"version": "\xff"}')
    with pytest.raises(KanjidicFormatError, match="not valid UTF-8 JSON"):
        load_kanjidic(path)


def test_format_error_is_a_value_error(tmp_path: Path) -> None:
    path = write_json(tmp_path, [])
    with pytest.raises(ValueError):
        load_kanjidic(path)


def test_top_level_list_is_rejected(tmp_path: Path) -> None:
    path = write_json(tmp_path, [])
    with pytest.raises(KanjidicFormatError) as caught:
        load_kanjidic(path)
    assert str(caught.value) == f"{path}: expected a JSON object, found list"


@pytest.mark.parametrize("key", ["version", "characters"])
def test_missing_top_level_key_is_named(tmp_path: Path, key: str) -> None:
    data = kanjidic_data(character("山"))
    del data[key]
    path = write_json(tmp_path, data)
    with pytest.raises(KanjidicFormatError) as caught:
        load_kanjidic(path)
    assert str(caught.value) == f"{path}: missing field {key!r}"


@pytest.mark.parametrize(
    ("key", "value", "expected", "found"),
    [
        ("version", 3.6, "a string", "float"),
        ("dictDate", 20001231, "a string", "int"),
        ("characters", {"山": {}}, "a list", "dict"),
        ("characters", None, "a list", "NoneType"),
    ],
)
def test_top_level_value_of_wrong_type_is_named(
    tmp_path: Path, key: str, value: object, expected: str, found: str
) -> None:
    data = kanjidic_data()
    data[key] = value
    path = write_json(tmp_path, data)
    with pytest.raises(KanjidicFormatError) as caught:
        load_kanjidic(path)
    assert str(caught.value) == (
        f"{path}: field {key!r} must be {expected}, found {found}"
    )


def test_entry_that_is_not_an_object_names_its_number(tmp_path: Path) -> None:
    path = write_json(tmp_path, kanjidic_data(character("山"), "川"))
    with pytest.raises(KanjidicFormatError) as caught:
        load_kanjidic(path)
    assert (
        str(caught.value) == f"{path}: entry 2: expected an object, found str"
    )


def test_entry_without_literal_is_named(tmp_path: Path) -> None:
    entry = character("山")
    del entry["literal"]
    path = write_json(tmp_path, kanjidic_data(entry))
    with pytest.raises(KanjidicFormatError) as caught:
        load_kanjidic(path)
    assert str(caught.value) == f"{path}: entry 1: missing field 'literal'"


def test_literal_of_wrong_type_is_named(tmp_path: Path) -> None:
    entry = character("山")
    entry["literal"] = 23665
    path = write_json(tmp_path, kanjidic_data(entry))
    with pytest.raises(KanjidicFormatError) as caught:
        load_kanjidic(path)
    assert str(caught.value) == (
        f"{path}: entry 1: field 'literal' must be a string, found int"
    )


@pytest.mark.parametrize("literal", ["", "山川"])
def test_literal_that_is_not_one_character_is_rejected(
    tmp_path: Path, literal: str
) -> None:
    entry = character("山")
    entry["literal"] = literal
    path = write_json(tmp_path, kanjidic_data(entry))
    with pytest.raises(KanjidicFormatError) as caught:
        load_kanjidic(path)
    assert str(caught.value) == (
        f"{path}: entry 1: field 'literal' must be one character, "
        f"found {literal!r}"
    )


def test_reading_meaning_of_wrong_type_is_named(tmp_path: Path) -> None:
    entry = character("山")
    entry["readingMeaning"] = ["alpha"]
    path = write_json(tmp_path, kanjidic_data(entry))
    with pytest.raises(KanjidicFormatError) as caught:
        load_kanjidic(path)
    assert str(caught.value) == (
        f"{path}: entry 1 (山), field 'readingMeaning': "
        "expected an object, found list"
    )


def test_reading_meaning_without_groups_is_named(tmp_path: Path) -> None:
    entry = character("山")
    entry["readingMeaning"] = {"nanori": []}
    path = write_json(tmp_path, kanjidic_data(entry))
    with pytest.raises(KanjidicFormatError) as caught:
        load_kanjidic(path)
    assert str(caught.value) == f"{path}: entry 1 (山): missing field 'groups'"


def test_groups_of_wrong_type_is_named(tmp_path: Path) -> None:
    entry = character("山")
    entry["readingMeaning"] = {"groups": {"meanings": []}}
    path = write_json(tmp_path, kanjidic_data(entry))
    with pytest.raises(KanjidicFormatError) as caught:
        load_kanjidic(path)
    assert str(caught.value) == (
        f"{path}: entry 1 (山): field 'groups' must be a list, found dict"
    )


def test_group_that_is_not_an_object_names_its_number(tmp_path: Path) -> None:
    entry = character("山", group(meaning("alpha")))
    entry["readingMeaning"]["groups"].append("beta")
    path = write_json(tmp_path, kanjidic_data(entry))
    with pytest.raises(KanjidicFormatError) as caught:
        load_kanjidic(path)
    assert str(caught.value) == (
        f"{path}: entry 1 (山), group 2: expected an object, found str"
    )


def test_group_without_meanings_is_named(tmp_path: Path) -> None:
    entry = character("山", {"readings": []})
    path = write_json(tmp_path, kanjidic_data(entry))
    with pytest.raises(KanjidicFormatError) as caught:
        load_kanjidic(path)
    assert str(caught.value) == (
        f"{path}: entry 1 (山), group 1: missing field 'meanings'"
    )


def test_meaning_that_is_not_an_object_names_its_number(
    tmp_path: Path,
) -> None:
    entry = character("山", group(meaning("alpha")))
    entry["readingMeaning"]["groups"][0]["meanings"].append("beta")
    path = write_json(tmp_path, kanjidic_data(entry))
    with pytest.raises(KanjidicFormatError) as caught:
        load_kanjidic(path)
    assert str(caught.value) == (
        f"{path}: entry 1 (山), group 1, meaning 2: "
        "expected an object, found str"
    )


@pytest.mark.parametrize("key", ["lang", "value"])
def test_meaning_without_lang_or_value_is_named(
    tmp_path: Path, key: str
) -> None:
    broken = meaning("alpha")
    del broken[key]
    path = write_json(tmp_path, kanjidic_data(character("山", group(broken))))
    with pytest.raises(KanjidicFormatError) as caught:
        load_kanjidic(path)
    assert str(caught.value) == (
        f"{path}: entry 1 (山), group 1, meaning 1: missing field {key!r}"
    )


def test_meaning_value_of_wrong_type_is_named(tmp_path: Path) -> None:
    broken = {"lang": "en", "value": ["alpha"]}
    path = write_json(tmp_path, kanjidic_data(character("山", group(broken))))
    with pytest.raises(KanjidicFormatError) as caught:
        load_kanjidic(path)
    assert str(caught.value) == (
        f"{path}: entry 1 (山), group 1, meaning 1: "
        "field 'value' must be a string, found list"
    )


def test_non_english_meaning_is_still_checked(tmp_path: Path) -> None:
    # A broken meaning is reported whatever its language.
    broken = {"lang": "fr", "value": None}
    path = write_json(tmp_path, kanjidic_data(character("山", group(broken))))
    with pytest.raises(KanjidicFormatError, match="field 'value'"):
        load_kanjidic(path)


def test_error_in_a_later_entry_names_that_entry(tmp_path: Path) -> None:
    good = character("山", group(meaning("alpha")))
    broken = character("川")
    del broken["readingMeaning"]["groups"]
    path = write_json(tmp_path, kanjidic_data(good, good, broken))
    with pytest.raises(KanjidicFormatError, match=r"entry 3 \(川\)"):
        load_kanjidic(path)


# ---------------------------------------------------------------------
# load_overrides
# ---------------------------------------------------------------------


def test_missing_override_file_gives_empty_mapping(tmp_path: Path) -> None:
    assert load_overrides(tmp_path / OVERRIDES_FILE_NAME) == {}


def test_empty_override_file_gives_empty_mapping(tmp_path: Path) -> None:
    assert load_overrides(write_overrides(tmp_path, "")) == {}


def test_override_line_is_read(tmp_path: Path) -> None:
    path = write_overrides(tmp_path, "山: alpha, beta\n")
    assert load_overrides(path) == {"山": ("alpha", "beta")}


def test_override_with_one_meaning(tmp_path: Path) -> None:
    path = write_overrides(tmp_path, "山: alpha\n")
    assert load_overrides(path) == {"山": ("alpha",)}


def test_override_meanings_are_trimmed(tmp_path: Path) -> None:
    path = write_overrides(tmp_path, "山:alpha ,   beta,gamma  \n")
    assert load_overrides(path) == {"山": ("alpha", "beta", "gamma")}


def test_override_key_is_trimmed(tmp_path: Path) -> None:
    path = write_overrides(tmp_path, "  山 : alpha\n")
    assert load_overrides(path) == {"山": ("alpha",)}


def test_spaces_inside_a_meaning_are_kept(tmp_path: Path) -> None:
    path = write_overrides(tmp_path, "山: alpha beta (gamma)\n")
    assert load_overrides(path) == {"山": ("alpha beta (gamma)",)}


def test_colon_inside_the_meanings_is_kept(tmp_path: Path) -> None:
    # Only the first colon separates the kanji from the meanings.
    path = write_overrides(tmp_path, "山: ratio 1:2, beta\n")
    assert load_overrides(path) == {"山": ("ratio 1:2", "beta")}


def test_override_meanings_keep_their_order(tmp_path: Path) -> None:
    path = write_overrides(tmp_path, "山: gamma, alpha, beta\n")
    assert load_overrides(path)["山"] == ("gamma", "alpha", "beta")


def test_several_override_lines(tmp_path: Path) -> None:
    path = write_overrides(tmp_path, "山: alpha\n川: beta, gamma\n木: delta\n")
    assert load_overrides(path) == {
        "山": ("alpha",),
        "川": ("beta", "gamma"),
        "木": ("delta",),
    }


def test_blank_lines_are_ignored(tmp_path: Path) -> None:
    path = write_overrides(tmp_path, "\n山: alpha\n\n   \n\t\n川: beta\n\n")
    assert load_overrides(path) == {"山": ("alpha",), "川": ("beta",)}


def test_last_line_without_line_end(tmp_path: Path) -> None:
    path = write_overrides(tmp_path, "山: alpha\n川: beta")
    assert load_overrides(path) == {"山": ("alpha",), "川": ("beta",)}


def test_windows_line_ends(tmp_path: Path) -> None:
    path = tmp_path / OVERRIDES_FILE_NAME
    path.write_bytes("山: alpha\r\n\r\n川: beta\r\n".encode())
    assert load_overrides(path) == {"山": ("alpha",), "川": ("beta",)}


def test_override_file_with_a_bom(tmp_path: Path) -> None:
    path = write_overrides(tmp_path, BYTE_ORDER_MARK + "山: alpha\n")
    assert load_overrides(path) == {"山": ("alpha",)}


def test_override_meaning_with_html_characters_is_kept(tmp_path: Path) -> None:
    # Escaping happens when the block is built, not on load.
    path = write_overrides(tmp_path, "山: a & b, <c>\n")
    assert load_overrides(path) == {"山": ("a & b", "<c>")}


def test_overrides_are_read_only(tmp_path: Path) -> None:
    overrides = load_overrides(write_overrides(tmp_path, "山: alpha\n"))
    with pytest.raises(TypeError):
        overrides["川"] = ("beta",)  # type: ignore[index]


def test_missing_override_mapping_is_read_only(tmp_path: Path) -> None:
    overrides = load_overrides(tmp_path / OVERRIDES_FILE_NAME)
    with pytest.raises(TypeError):
        overrides["川"] = ("beta",)  # type: ignore[index]


# ---------------------------------------------------------------------
# load_overrides: errors
# ---------------------------------------------------------------------


def override_error(tmp_path: Path, text: str) -> str:
    path = write_overrides(tmp_path, text)
    with pytest.raises(OverrideFormatError) as caught:
        load_overrides(path)
    return str(caught.value)


def test_line_without_a_colon_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / OVERRIDES_FILE_NAME
    message = override_error(tmp_path, "山 alpha, beta\n")
    assert message == (
        f"{path}: line 1: no colon; expected 'KANJI: meaning, meaning'"
    )


def test_full_width_colon_is_not_a_colon(tmp_path: Path) -> None:
    # 山：alpha (U+FF1A) has no ASCII colon.
    message = override_error(tmp_path, "山：alpha\n")
    assert "line 1: no colon" in message


def test_comment_line_is_rejected(tmp_path: Path) -> None:
    # The file has no comment syntax, so "#" is not special.
    message = override_error(tmp_path, "# my overrides\n")
    assert "line 1: no colon" in message


def test_line_number_counts_blank_lines(tmp_path: Path) -> None:
    message = override_error(tmp_path, "山: alpha\n\n\nbroken\n")
    assert "line 4: no colon" in message


def test_two_character_key_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / OVERRIDES_FILE_NAME
    message = override_error(tmp_path, "山川: alpha\n")
    assert message == (
        f"{path}: line 1: the part before the colon must be one "
        "character, found '山川'"
    )


def test_empty_key_is_rejected(tmp_path: Path) -> None:
    message = override_error(tmp_path, ": alpha\n")
    assert "line 1: the part before the colon must be one character" in message
    assert "found ''" in message


def test_key_with_a_space_inside_is_rejected(tmp_path: Path) -> None:
    message = override_error(tmp_path, "山 川: alpha\n")
    assert "found '山 川'" in message


def test_line_with_no_meanings_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / OVERRIDES_FILE_NAME
    message = override_error(tmp_path, "山:\n")
    assert message == f"{path}: line 1: no meanings after the colon"


def test_line_with_only_spaces_after_the_colon_is_rejected(
    tmp_path: Path,
) -> None:
    message = override_error(tmp_path, "山:    \n")
    assert "line 1: no meanings after the colon" in message


@pytest.mark.parametrize(
    "text",
    ["山: alpha,, beta\n", "山: alpha,\n", "山: , alpha\n", "山: ,\n"],
)
def test_empty_meaning_is_rejected(tmp_path: Path, text: str) -> None:
    path = tmp_path / OVERRIDES_FILE_NAME
    message = override_error(tmp_path, text)
    assert message == f"{path}: line 1: empty meaning between commas"


def test_kanji_listed_twice_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / OVERRIDES_FILE_NAME
    message = override_error(tmp_path, "山: alpha\n川: beta\n\n山: gamma\n")
    assert message == f"{path}: line 4: 山 is listed twice (first on line 1)"


def test_kanji_listed_twice_with_same_meanings_is_rejected(
    tmp_path: Path,
) -> None:
    message = override_error(tmp_path, "山: alpha\n山: alpha\n")
    assert "line 2: 山 is listed twice" in message


def test_kanji_listed_twice_after_trimming_is_rejected(
    tmp_path: Path,
) -> None:
    message = override_error(tmp_path, "山: alpha\n  山 : beta\n")
    assert "line 2: 山 is listed twice" in message


def test_first_bad_line_is_reported(tmp_path: Path) -> None:
    message = override_error(tmp_path, "山: alpha\nbroken\n川川: beta\n")
    assert "line 2:" in message


def test_override_error_is_a_value_error(tmp_path: Path) -> None:
    path = write_overrides(tmp_path, "broken\n")
    with pytest.raises(ValueError):
        load_overrides(path)


def test_override_file_that_is_not_utf8_raises(tmp_path: Path) -> None:
    path = tmp_path / OVERRIDES_FILE_NAME
    path.write_bytes(b"\xff: alpha\n")
    with pytest.raises(UnicodeDecodeError):
        load_overrides(path)


# ---------------------------------------------------------------------
# kanji_block
# ---------------------------------------------------------------------


def block(
    word: str, overrides: dict | None = None, cap: int = 3
) -> str | None:
    if overrides is None:
        overrides = NO_OVERRIDES
    return kanji_block(word, BLOCK_KANJIDIC, overrides, cap)


def test_single_kanji_block() -> None:
    assert block("木") == '<div class="jido-kanji"><b>木</b>: theta</div>'


def test_two_kanji_are_joined_by_a_line_break() -> None:
    assert block("川木") == (
        '<div class="jido-kanji"><b>川</b>: zeta, eta<br>'
        "<b>木</b>: theta</div>"
    )


def test_lines_follow_the_order_of_the_word() -> None:
    assert block("木川") == (
        '<div class="jido-kanji"><b>木</b>: theta<br>'
        "<b>川</b>: zeta, eta</div>"
    )


def test_block_has_no_newlines() -> None:
    result = block("山川木")
    assert result is not None
    assert "\n" not in result


def test_cap_keeps_the_first_meanings() -> None:
    assert block("山") == (
        '<div class="jido-kanji"><b>山</b>: alpha, beta, gamma</div>'
    )


@pytest.mark.parametrize(
    ("cap", "expected"),
    [
        (1, "alpha"),
        (2, "alpha, beta"),
        (4, "alpha, beta, gamma, delta"),
        (5, "alpha, beta, gamma, delta, epsilon"),
        (6, "alpha, beta, gamma, delta, epsilon"),
        (50, "alpha, beta, gamma, delta, epsilon"),
    ],
)
def test_cap_sets_the_number_of_meanings(cap: int, expected: str) -> None:
    assert block("山", cap=cap) == (
        f'<div class="jido-kanji"><b>山</b>: {expected}</div>'
    )


def test_kanji_with_fewer_meanings_than_the_cap_shows_all() -> None:
    assert block("川") == '<div class="jido-kanji"><b>川</b>: zeta, eta</div>'


def test_cap_applies_to_each_kanji_separately() -> None:
    assert block("山川", cap=2) == (
        '<div class="jido-kanji"><b>山</b>: alpha, beta<br>'
        "<b>川</b>: zeta, eta</div>"
    )


def test_kanji_with_no_english_meaning_gets_no_line() -> None:
    assert block("火木") == '<div class="jido-kanji"><b>木</b>: theta</div>'


def test_kanji_missing_from_the_file_gets_no_line() -> None:
    assert block("水木") == '<div class="jido-kanji"><b>木</b>: theta</div>'


def test_word_of_only_unknown_kanji_gives_none() -> None:
    assert block("水火") is None


def test_kana_is_skipped() -> None:
    assert block("お山さま") == (
        '<div class="jido-kanji"><b>山</b>: alpha, beta, gamma</div>'
    )


def test_katakana_and_long_vowel_mark_are_skipped() -> None:
    assert block("木ー") == '<div class="jido-kanji"><b>木</b>: theta</div>'
    assert block("ゴミ木") == '<div class="jido-kanji"><b>木</b>: theta</div>'


def test_other_characters_are_skipped() -> None:
    # Latin letters, digits and punctuation are not kanji.
    assert block("T木1、") == '<div class="jido-kanji"><b>木</b>: theta</div>'


def test_non_kanji_with_an_override_is_still_skipped() -> None:
    # Only kanji get lines, even when the override file lists another
    # character.
    assert block("ゴ", overrides={"ゴ": ("alpha",)}) is None


@pytest.mark.parametrize("word", ["ルート", "おいしい", "ABC", "", "123"])
def test_word_with_no_kanji_gives_none(word: str) -> None:
    assert block(word) is None


def test_repeated_kanji_gets_one_line() -> None:
    assert block("木木") == '<div class="jido-kanji"><b>木</b>: theta</div>'


def test_repeated_kanji_keeps_its_first_position() -> None:
    assert block("川木川") == (
        '<div class="jido-kanji"><b>川</b>: zeta, eta<br>'
        "<b>木</b>: theta</div>"
    )


def test_iteration_mark_counts_as_kanji_but_has_no_entry() -> None:
    # 々 counts as a kanji (jido.kana.is_kanji) and is not in the
    # made-up file, so it gets no line, as in the real file.
    assert block("木々") == '<div class="jido-kanji"><b>木</b>: theta</div>'


def test_iteration_mark_with_an_override_gets_a_line() -> None:
    assert block("木々", overrides={"々": ("repeat",)}) == (
        '<div class="jido-kanji"><b>木</b>: theta<br><b>々</b>: repeat</div>'
    )


def test_override_replaces_the_file_meanings() -> None:
    assert block("山", overrides={"山": ("omega",)}) == (
        '<div class="jido-kanji"><b>山</b>: omega</div>'
    )


def test_override_longer_than_the_cap_is_shown_whole() -> None:
    overrides = {"川": ("one", "two", "three", "four", "five")}
    assert block("川", overrides=overrides, cap=2) == (
        '<div class="jido-kanji"><b>川</b>: one, two, three, four, five</div>'
    )


def test_override_gives_a_line_to_a_kanji_without_meanings() -> None:
    assert block("火", overrides={"火": ("fire",)}) == (
        '<div class="jido-kanji"><b>火</b>: fire</div>'
    )


def test_override_gives_a_line_to_a_kanji_missing_from_the_file() -> None:
    assert block("水", overrides={"水": ("water",)}) == (
        '<div class="jido-kanji"><b>水</b>: water</div>'
    )


def test_override_changes_only_its_own_kanji() -> None:
    assert block("山川", overrides={"川": ("omega",)}) == (
        '<div class="jido-kanji"><b>山</b>: alpha, beta, gamma<br>'
        "<b>川</b>: omega</div>"
    )


def test_unused_override_changes_nothing() -> None:
    assert block("木", overrides={"山": ("omega",)}) == block("木")


def test_override_from_the_file_loader_is_used(tmp_path: Path) -> None:
    overrides = load_overrides(write_overrides(tmp_path, "山: one, two\n"))
    assert kanji_block("山", BLOCK_KANJIDIC, overrides, 3) == (
        '<div class="jido-kanji"><b>山</b>: one, two</div>'
    )


def test_ampersand_and_angle_brackets_are_escaped() -> None:
    kanjidic = made_up_kanjidic({"山": ("a & b", "<c>", "d > e")})
    assert kanji_block("山", kanjidic, NO_OVERRIDES, 3) == (
        '<div class="jido-kanji"><b>山</b>: '
        "a &amp; b, &lt;c&gt;, d &gt; e</div>"
    )


def test_override_meanings_are_escaped() -> None:
    assert block("山", overrides={"山": ("R&D", "<i>x</i>")}) == (
        '<div class="jido-kanji"><b>山</b>: '
        "R&amp;D, &lt;i&gt;x&lt;/i&gt;</div>"
    )


def test_quote_marks_are_not_escaped() -> None:
    # Quote marks need no escaping between tags; left as they are,
    # they stay readable in Anki's editor.
    kanjidic = made_up_kanjidic({"山": ("one's", 'the "a"')})
    assert kanji_block("山", kanjidic, NO_OVERRIDES, 3) == (
        '<div class="jido-kanji"><b>山</b>: one\'s, the "a"</div>'
    )


def test_already_escaped_text_is_escaped_again() -> None:
    # The data is plain text, so "&amp;" means those five characters.
    kanjidic = made_up_kanjidic({"山": ("&amp;",)})
    assert kanji_block("山", kanjidic, NO_OVERRIDES, 3) == (
        '<div class="jido-kanji"><b>山</b>: &amp;amp;</div>'
    )


@pytest.mark.parametrize("cap", [0, -1])
def test_cap_below_one_is_rejected(cap: int) -> None:
    with pytest.raises(ValueError, match="max_meanings must be 1 or more"):
        block("山", cap=cap)


def test_cap_below_one_is_rejected_for_a_word_without_kanji() -> None:
    # The check runs before the word is read.
    with pytest.raises(ValueError):
        block("ルート", cap=0)


# ---------------------------------------------------------------------
# The helpers behind kanji_block
# ---------------------------------------------------------------------


def test_kanji_lines_gives_plain_meanings() -> None:
    kanjidic = made_up_kanjidic({"山": ("a & b",), "川": ("zeta",)})
    assert kanji_lines("山川山", kanjidic, NO_OVERRIDES, 3) == [
        ("山", ("a & b",)),
        ("川", ("zeta",)),
    ]


def test_kanji_lines_of_a_word_without_kanji_is_empty() -> None:
    assert kanji_lines("ルート", BLOCK_KANJIDIC, NO_OVERRIDES, 3) == []


def test_line_meanings_uses_the_override_first() -> None:
    assert line_meanings("山", BLOCK_KANJIDIC, {"山": ("omega",)}, 3) == (
        "omega",
    )


def test_line_meanings_caps_the_file_meanings() -> None:
    assert line_meanings("山", BLOCK_KANJIDIC, NO_OVERRIDES, 2) == (
        "alpha",
        "beta",
    )


def test_line_meanings_of_an_unknown_kanji_is_empty() -> None:
    assert line_meanings("水", BLOCK_KANJIDIC, NO_OVERRIDES, 3) == ()


def test_line_text_is_plain() -> None:
    assert line_text("山", ("a & b", "beta")) == "山: a & b, beta"


def test_block_line_is_bold_and_escaped() -> None:
    assert block_line("山", ("a & b", "beta")) == "<b>山</b>: a &amp; b, beta"
