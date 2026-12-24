"""Tests for the JMdict loader (design doc 4.2 and 4.5).

The facts of real entries come from the committed extract. The error
cases use small made-up files written to tmp_path.
"""

import dataclasses
import json
import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from jido.lookup.jmdict import (
    Dictionary,
    Entry,
    JmdictFormatError,
    KanaForm,
    KanjiForm,
    Sense,
    format_jmdict_version,
    load_jmdict,
)

EXTRACT_ENTRY_COUNT = 50
EXTRACT_FIRST_ID = "1000300"
EXTRACT_LAST_ID = "2846006"

NOBORU_ID = "1352570"  # 上る, 登る, 昇る / のぼる
HIRAKU_ID = "1202440"  # 開く / ひらく
OISHII_ID = "1486650"  # 美味しい / おいしい
KYOU_ID = "1579110"  # 今日
ASHITA_ID = "1584660"  # 明日
RUUTO_ID = "1143680"  # ルート, no kanji forms


# ---------------------------------------------------------------------
# Helpers for made-up files
# ---------------------------------------------------------------------


def make_sense(**overrides: object) -> dict[str, Any]:
    sense: dict[str, Any] = {
        "partOfSpeech": ["n"],
        "appliesToKanji": ["*"],
        "appliesToKana": ["*"],
        "related": [],
        "antonym": [],
        "field": [],
        "dialect": [],
        "misc": [],
        "info": [],
        "languageSource": [],
        "gloss": [
            {"lang": "eng", "gender": None, "type": None, "text": "thing"}
        ],
    }
    sense.update(overrides)
    return sense


def make_kanji_form(**overrides: object) -> dict[str, Any]:
    form: dict[str, Any] = {"common": True, "text": "物", "tags": []}
    form.update(overrides)
    return form


def make_kana_form(**overrides: object) -> dict[str, Any]:
    form: dict[str, Any] = {
        "common": True,
        "text": "もの",
        "tags": [],
        "appliesToKanji": ["*"],
    }
    form.update(overrides)
    return form


def make_entry(entry_id: str = "100", **overrides: object) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "id": entry_id,
        "kanji": [make_kanji_form()],
        "kana": [make_kana_form()],
        "sense": [make_sense()],
    }
    entry.update(overrides)
    return entry


def make_file_data(
    words: list[Any] | None = None,
) -> dict[str, Any]:
    return {
        "version": "9.9.9",
        "languages": ["eng"],
        "commonOnly": False,
        "dictDate": "2000-01-01",
        "dictRevisions": ["1.00"],
        "tags": {"n": "noun (common) (futsuumeishi)"},
        "words": [make_entry()] if words is None else words,
    }


def write_json(tmp_path: Path, data: object) -> Path:
    path = tmp_path / "jmdict.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def write_text(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "jmdict.json"
    path.write_text(text, encoding="utf-8")
    return path


# ---------------------------------------------------------------------
# The extract: top level
# ---------------------------------------------------------------------


def test_extract_version_and_dict_date(jmdict_extract: Dictionary) -> None:
    assert jmdict_extract.version == "3.6.2"
    assert jmdict_extract.dict_date == "2026-11-23"


def test_version_is_formatted_with_its_dict_date() -> None:
    text = format_jmdict_version("3.6.2", "2026-11-23")
    assert text == "3.6.2 (2026-11-23)"


def test_extract_has_50_entries(jmdict_extract: Dictionary) -> None:
    assert len(jmdict_extract.entries) == EXTRACT_ENTRY_COUNT


def test_extract_entries_keep_file_order(
    jmdict_extract: Dictionary, jmdict_extract_path: Path
) -> None:
    raw = json.loads(jmdict_extract_path.read_text(encoding="utf-8"))
    file_ids = [word["id"] for word in raw["words"]]
    assert [entry.id for entry in jmdict_extract.entries] == file_ids
    assert jmdict_extract.entries[0].id == EXTRACT_FIRST_ID
    assert jmdict_extract.entries[-1].id == EXTRACT_LAST_ID


def test_extract_tags_table_has_vs(jmdict_extract: Dictionary) -> None:
    assert "vs" in jmdict_extract.tags
    assert "suru" in jmdict_extract.tags["vs"]


def test_extract_tags_table_describes_uk(
    jmdict_extract: Dictionary,
) -> None:
    assert jmdict_extract.tags["uk"] == (
        "word usually written using kana alone"
    )


def test_entry_ids_are_strings(jmdict_extract: Dictionary) -> None:
    assert all(isinstance(entry.id, str) for entry in jmdict_extract.entries)


# ---------------------------------------------------------------------
# The extract: entries by id
# ---------------------------------------------------------------------


def test_entry_by_id_returns_that_entry(
    jmdict_extract: Dictionary,
) -> None:
    entry = jmdict_extract.entry(NOBORU_ID)
    assert entry.id == NOBORU_ID


def test_every_entry_is_found_by_its_id(
    jmdict_extract: Dictionary,
) -> None:
    for entry in jmdict_extract.entries:
        assert jmdict_extract.entry(entry.id) is entry


def test_unknown_id_raises_key_error_naming_the_id(
    jmdict_extract: Dictionary,
) -> None:
    with pytest.raises(KeyError, match="9999999"):
        jmdict_extract.entry("9999999")


def test_id_as_int_is_not_found(jmdict_extract: Dictionary) -> None:
    # The file stores ids as strings, so an int never matches.
    with pytest.raises(KeyError):
        jmdict_extract.entry(int(NOBORU_ID))  # type: ignore[arg-type]


# ---------------------------------------------------------------------
# The extract: forms
# ---------------------------------------------------------------------


def test_noboru_kanji_and_kana_texts(jmdict_extract: Dictionary) -> None:
    entry = jmdict_extract.entry(NOBORU_ID)
    assert [form.text for form in entry.kanji] == ["上る", "登る", "昇る"]
    assert [form.text for form in entry.kana] == ["のぼる"]


def test_kanji_form_fields(jmdict_extract: Dictionary) -> None:
    gomibako = jmdict_extract.entry("1005010")
    assert gomibako.kanji[0] == KanjiForm(text="ゴミ箱", common=True, tags=())
    assert gomibako.kanji[2] == KanjiForm(
        text="護美箱", common=False, tags=("ateji", "rK")
    )


def test_hiraku_readings_and_their_kanji(
    jmdict_extract: Dictionary,
) -> None:
    entry = jmdict_extract.entry(HIRAKU_ID)
    hiraku, katakana_variant = entry.kana
    assert hiraku.text == "ひらく"
    assert hiraku.applies_to_kanji == ("*",)
    assert katakana_variant.text == "ヒラく"
    assert katakana_variant.applies_to_kanji == ()


def test_kana_form_fields(jmdict_extract: Dictionary) -> None:
    entry = jmdict_extract.entry(NOBORU_ID)
    assert entry.kana[0] == KanaForm(
        text="のぼる", common=True, tags=(), applies_to_kanji=("*",)
    )


def test_kana_only_entry_has_no_kanji(jmdict_extract: Dictionary) -> None:
    entry = jmdict_extract.entry(RUUTO_ID)
    assert entry.kanji == ()
    assert [form.text for form in entry.kana] == ["ルート"]


# ---------------------------------------------------------------------
# The extract: senses
# ---------------------------------------------------------------------


def test_senses_are_numbered_from_one(jmdict_extract: Dictionary) -> None:
    for entry in jmdict_extract.entries:
        numbers = [sense.number for sense in entry.senses]
        assert numbers == list(range(1, len(entry.senses) + 1))


def test_noboru_has_eight_senses(jmdict_extract: Dictionary) -> None:
    assert len(jmdict_extract.entry(NOBORU_ID).senses) == 8


def test_sense_fields(jmdict_extract: Dictionary) -> None:
    first = jmdict_extract.entry(NOBORU_ID).senses[0]
    assert first.number == 1
    assert first.part_of_speech == ("v5r", "vi")
    assert first.applies_to_kanji == ("上る", "登る")
    assert first.applies_to_kana == ("*",)
    assert first.misc == ()
    assert first.glosses[:2] == ("to ascend", "to go up")


def test_glosses_are_plain_texts(jmdict_extract: Dictionary) -> None:
    gomibako = jmdict_extract.entry("1005010")
    assert gomibako.senses[0].glosses == (
        "trash can",
        "garbage can",
        "rubbish bin",
        "dustbin",
    )


def test_kyou_sense_2_applies_to_konnichi_only(
    jmdict_extract: Dictionary,
) -> None:
    senses = jmdict_extract.entry(KYOU_ID).senses
    assert senses[0].applies_to_kana == ("*",)
    assert senses[1].number == 2
    assert senses[1].applies_to_kana == ("こんにち",)


def test_ashita_sense_2_applies_to_asu_only(
    jmdict_extract: Dictionary,
) -> None:
    senses = jmdict_extract.entry(ASHITA_ID).senses
    assert senses[0].applies_to_kana == ("*",)
    assert senses[1].number == 2
    assert senses[1].applies_to_kana == ("あす",)


def test_oishii_has_a_uk_sense(jmdict_extract: Dictionary) -> None:
    senses = jmdict_extract.entry(OISHII_ID).senses
    assert any("uk" in sense.misc for sense in senses)


def test_noboru_has_no_uk_sense(jmdict_extract: Dictionary) -> None:
    senses = jmdict_extract.entry(NOBORU_ID).senses
    assert not any("uk" in sense.misc for sense in senses)


def test_noboru_senses_listing_noboru_kanji(
    jmdict_extract: Dictionary,
) -> None:
    senses = jmdict_extract.entry(NOBORU_ID).senses
    numbers = [
        sense.number for sense in senses if "昇る" in sense.applies_to_kanji
    ]
    assert numbers == [2, 4]


# ---------------------------------------------------------------------
# Frozen data
# ---------------------------------------------------------------------


def test_entry_is_frozen(jmdict_extract: Dictionary) -> None:
    entry = jmdict_extract.entry(NOBORU_ID)
    with pytest.raises(dataclasses.FrozenInstanceError):
        entry.id = "1"  # type: ignore[misc]


@pytest.mark.parametrize(
    "data_class", [Entry, KanjiForm, KanaForm, Sense, Dictionary]
)
def test_data_classes_use_slots(data_class: type) -> None:
    assert hasattr(data_class, "__slots__")


def test_sequences_are_tuples(jmdict_extract: Dictionary) -> None:
    entry = jmdict_extract.entry(HIRAKU_ID)
    assert isinstance(jmdict_extract.entries, tuple)
    assert isinstance(entry.kanji, tuple)
    assert isinstance(entry.kana, tuple)
    assert isinstance(entry.senses, tuple)
    assert isinstance(entry.kanji[0].tags, tuple)
    assert isinstance(entry.kana[0].applies_to_kanji, tuple)
    sense = entry.senses[0]
    for field in (
        sense.part_of_speech,
        sense.applies_to_kanji,
        sense.applies_to_kana,
        sense.misc,
        sense.glosses,
    ):
        assert isinstance(field, tuple)


# ---------------------------------------------------------------------
# Made-up files: valid shapes
# ---------------------------------------------------------------------


def test_minimal_valid_file_loads(tmp_path: Path) -> None:
    dictionary = load_jmdict(write_json(tmp_path, make_file_data()))
    assert dictionary.version == "9.9.9"
    assert dictionary.dict_date == "2000-01-01"
    assert dictionary.tags == {"n": "noun (common) (futsuumeishi)"}
    assert [entry.id for entry in dictionary.entries] == ["100"]


def test_empty_words_list_loads(tmp_path: Path) -> None:
    dictionary = load_jmdict(write_json(tmp_path, make_file_data([])))
    assert dictionary.entries == ()


def test_entry_with_empty_kanji_list_loads(tmp_path: Path) -> None:
    data = make_file_data([make_entry("200", kanji=[])])
    dictionary = load_jmdict(write_json(tmp_path, data))
    assert dictionary.entry("200").kanji == ()


def test_unread_fields_are_ignored(tmp_path: Path) -> None:
    entry = make_entry(extra="ignored")
    entry["sense"][0]["field"] = ["comp"]
    data = make_file_data([entry])
    data["somethingNew"] = 1
    dictionary = load_jmdict(write_json(tmp_path, data))
    assert dictionary.entry("100").senses[0].glosses == ("thing",)


def test_sense_numbers_follow_position(tmp_path: Path) -> None:
    senses = [make_sense(gloss=[{"text": t}]) for t in ("a", "b", "c")]
    data = make_file_data([make_entry(sense=senses)])
    dictionary = load_jmdict(write_json(tmp_path, data))
    loaded = dictionary.entry("100").senses
    assert [(s.number, s.glosses) for s in loaded] == [
        (1, ("a",)),
        (2, ("b",)),
        (3, ("c",)),
    ]


# ---------------------------------------------------------------------
# Made-up files: errors
# ---------------------------------------------------------------------


def test_missing_file_raises_file_not_found(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_jmdict(tmp_path / "absent.json")


def test_format_error_is_a_value_error() -> None:
    assert issubclass(JmdictFormatError, ValueError)


@pytest.mark.parametrize(
    "text", ["", "{", "not json", '{"version": "1",}', "[1, 2"]
)
def test_invalid_json_raises_format_error(tmp_path: Path, text: str) -> None:
    with pytest.raises(JmdictFormatError, match="not valid JSON"):
        load_jmdict(write_text(tmp_path, text))


@pytest.mark.parametrize("top_level", [[], [make_file_data()], "words", 3])
def test_top_level_not_object_raises_format_error(
    tmp_path: Path, top_level: object
) -> None:
    with pytest.raises(JmdictFormatError, match="not a JSON object"):
        load_jmdict(write_json(tmp_path, top_level))


@pytest.mark.parametrize(
    "key",
    ["words", "version", "dictDate", "tags", "languages", "commonOnly"],
)
def test_missing_top_level_key_raises_format_error(
    tmp_path: Path, key: str
) -> None:
    data = make_file_data()
    del data[key]
    with pytest.raises(JmdictFormatError, match=f"'{key}' is missing"):
        load_jmdict(write_json(tmp_path, data))


@pytest.mark.parametrize("key", ["dictRevisions"])
def test_unread_top_level_key_may_be_missing(tmp_path: Path, key: str) -> None:
    data = make_file_data()
    del data[key]
    assert load_jmdict(write_json(tmp_path, data)).version == "9.9.9"


def test_entry_without_id_raises_format_error(tmp_path: Path) -> None:
    entry = make_entry()
    del entry["id"]
    data = make_file_data([make_entry("100"), entry])
    with pytest.raises(
        JmdictFormatError, match="entry at position 2 has no 'id'"
    ):
        load_jmdict(write_json(tmp_path, data))


@pytest.mark.parametrize("key", ["kanji", "kana", "sense"])
def test_entry_without_key_raises_format_error_naming_id(
    tmp_path: Path, key: str
) -> None:
    broken = make_entry("4242")
    del broken[key]
    data = make_file_data([make_entry("100"), broken])
    with pytest.raises(
        JmdictFormatError,
        match=re.escape(f"entry 4242 (position 2) has no '{key}'"),
    ):
        load_jmdict(write_json(tmp_path, data))


def test_format_error_names_the_file(tmp_path: Path) -> None:
    path = write_json(tmp_path, make_file_data())
    data = make_file_data()
    del data["tags"]
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(JmdictFormatError) as caught:
        load_jmdict(path)
    assert str(path) in str(caught.value)


# ---------------------------------------------------------------------
# Shape checks: helpers and wrong values
# ---------------------------------------------------------------------

# The broken entry sits second in the file, after a valid entry 100.
BROKEN_ID = "4242"
BROKEN_ENTRY = f"entry {BROKEN_ID} (position 2)"

# Values of the wrong type, each with the JSON name the message uses.
NOT_A_LIST = [
    ("上る", "a string"),
    ({"上る": "上る"}, "an object"),
    (None, "null"),
    (True, "a boolean"),
    (3, "a number"),
]
NOT_A_STRING = [
    (1352570, "a number"),
    (1.5, "a number"),
    (True, "a boolean"),
    (False, "a boolean"),
    (None, "null"),
    (["物"], "a list"),
    ({"text": "物"}, "an object"),
]
NOT_A_BOOLEAN = [
    (1, "a number"),
    (0, "a number"),
    ("true", "a string"),
    (None, "null"),
    ([], "a list"),
]
NOT_AN_OBJECT = [
    ([], "a list"),
    ("物", "a string"),
    (None, "null"),
    (True, "a boolean"),
    (7, "a number"),
]
NOT_A_STRING_ITEM = [
    (1, "a number"),
    (True, "a boolean"),
    (None, "null"),
    (["uk"], "a list"),
    ({}, "an object"),
]

SENSE_STRING_LIST_KEYS = [
    "partOfSpeech",
    "appliesToKanji",
    "appliesToKana",
    "misc",
]


def without(mapping: dict[str, Any], key: str) -> dict[str, Any]:
    copy = dict(mapping)
    del copy[key]
    return copy


def file_with_broken_entry(broken: object) -> dict[str, Any]:
    return make_file_data([make_entry("100"), broken])


def format_error_message(tmp_path: Path, data: object) -> tuple[Path, str]:
    """Write the data, load it and return the path and the message."""
    path = write_json(tmp_path, data)
    with pytest.raises(JmdictFormatError) as caught:
        load_jmdict(path)
    return path, str(caught.value)


def assert_message(tmp_path: Path, data: object, after_path: str) -> None:
    path, message = format_error_message(tmp_path, data)
    assert message == f"{path}: {after_path}"


# ---------------------------------------------------------------------
# Case a: the file cannot be read as UTF-8, or not opened at all
# ---------------------------------------------------------------------

NOT_UTF8_CONTENTS = [
    pytest.param(b"\xff\xfe{}", id="invalid-start-bytes"),
    pytest.param('{"version": "é"}'.encode("latin-1"), id="latin-1-encoded"),
    pytest.param("{}".encode("utf-16"), id="utf-16-encoded"),
    pytest.param(
        b'{"version": "' + "上".encode()[:2] + b'"}',
        id="cut-multibyte-character",
    ),
    pytest.param(
        b"PK\x03\x04\x14\x00\x00\x00\x08\x00\xa1\xb2\xc3",
        id="zip-archive-renamed",
    ),
]


@pytest.mark.parametrize("content", NOT_UTF8_CONTENTS)
def test_not_utf8_raises_format_error(tmp_path: Path, content: bytes) -> None:
    path = tmp_path / "jmdict.json"
    path.write_bytes(content)
    with pytest.raises(JmdictFormatError) as caught:
        load_jmdict(path)
    assert str(caught.value).startswith(f"{path} is not valid UTF-8: ")


def test_not_utf8_error_keeps_the_decode_error(tmp_path: Path) -> None:
    path = tmp_path / "jmdict.json"
    path.write_bytes(b"\xff\xfe{}")
    with pytest.raises(JmdictFormatError) as caught:
        load_jmdict(path)
    assert isinstance(caught.value.__cause__, UnicodeDecodeError)


def test_utf8_with_japanese_text_loads(tmp_path: Path) -> None:
    # The made-up entry holds 物 and もの, which are multibyte in UTF-8.
    dictionary = load_jmdict(write_json(tmp_path, make_file_data()))
    assert dictionary.entry("100").kana[0].text == "もの"


def test_folder_raises_os_error_not_format_error(tmp_path: Path) -> None:
    with pytest.raises(IsADirectoryError):
        load_jmdict(tmp_path)


@pytest.mark.skipif(
    os.name != "posix" or os.geteuid() == 0,
    reason="file permissions are not enforced here",
)
def test_unreadable_file_raises_permission_error(tmp_path: Path) -> None:
    path = write_json(tmp_path, make_file_data())
    path.chmod(0)
    try:
        with pytest.raises(PermissionError):
            load_jmdict(path)
    finally:
        path.chmod(0o600)


# ---------------------------------------------------------------------
# Case b: the top level
# ---------------------------------------------------------------------


@pytest.mark.parametrize(("value", "type_name"), NOT_A_LIST)
def test_words_not_a_list_raises_format_error(
    tmp_path: Path, value: object, type_name: str
) -> None:
    data = make_file_data()
    data["words"] = value
    assert_message(tmp_path, data, f"'words' must be a list, not {type_name}")


def test_words_keyed_by_id_raises_format_error(tmp_path: Path) -> None:
    # An object of entries keyed by id is not read as a list of keys.
    data = make_file_data()
    data["words"] = {"1005010": make_entry("1005010")}
    assert_message(tmp_path, data, "'words' must be a list, not an object")


@pytest.mark.parametrize("key", ["version", "dictDate"])
@pytest.mark.parametrize(("value", "type_name"), NOT_A_STRING)
def test_top_level_string_of_wrong_type_raises_format_error(
    tmp_path: Path, key: str, value: object, type_name: str
) -> None:
    data = make_file_data()
    data[key] = value
    assert_message(
        tmp_path, data, f"'{key}' must be a string, not {type_name}"
    )


@pytest.mark.parametrize(
    ("value", "type_name"),
    [
        (["uk"], "a list"),
        ([["uk", "usually kana"]], "a list"),
        ("uk", "a string"),
        (None, "null"),
        (True, "a boolean"),
        (3, "a number"),
    ],
)
def test_tags_not_an_object_raises_format_error(
    tmp_path: Path, value: object, type_name: str
) -> None:
    data = make_file_data()
    data["tags"] = value
    assert_message(
        tmp_path, data, f"'tags' must be an object, not {type_name}"
    )


@pytest.mark.parametrize(("value", "type_name"), NOT_A_STRING)
def test_tag_description_not_a_string_raises_format_error(
    tmp_path: Path, value: object, type_name: str
) -> None:
    data = make_file_data()
    data["tags"] = {"n": "noun", "uk": value}
    assert_message(
        tmp_path,
        data,
        f"'tags' value for 'uk' must be a string, not {type_name}",
    )


def test_empty_tags_object_loads(tmp_path: Path) -> None:
    data = make_file_data()
    data["tags"] = {}
    assert load_jmdict(write_json(tmp_path, data)).tags == {}


# ---------------------------------------------------------------------
# Case c: an entry
# ---------------------------------------------------------------------


@pytest.mark.parametrize(("value", "type_name"), NOT_AN_OBJECT)
def test_entry_not_an_object_raises_format_error(
    tmp_path: Path, value: object, type_name: str
) -> None:
    assert_message(
        tmp_path,
        file_with_broken_entry(value),
        f"entry at position 2 must be an object, not {type_name}",
    )


@pytest.mark.parametrize(("value", "type_name"), NOT_A_STRING)
def test_entry_id_not_a_string_raises_format_error(
    tmp_path: Path, value: object, type_name: str
) -> None:
    broken = make_entry()
    broken["id"] = value
    assert_message(
        tmp_path,
        file_with_broken_entry(broken),
        f"entry at position 2: 'id' must be a string, not {type_name}",
    )


def test_entry_id_as_number_is_refused(tmp_path: Path) -> None:
    # Loaded, it could never be found with entry("1352570").
    broken = make_entry()
    broken["id"] = int(NOBORU_ID)
    with pytest.raises(JmdictFormatError, match="'id' must be a string"):
        load_jmdict(write_json(tmp_path, make_file_data([broken])))


@pytest.mark.parametrize("key", ["kanji", "kana", "sense"])
@pytest.mark.parametrize(("value", "type_name"), NOT_A_LIST)
def test_entry_list_of_wrong_type_raises_format_error(
    tmp_path: Path, key: str, value: object, type_name: str
) -> None:
    broken = make_entry(BROKEN_ID, **{key: value})
    assert_message(
        tmp_path,
        file_with_broken_entry(broken),
        f"{BROKEN_ENTRY}: '{key}' must be a list, not {type_name}",
    )


def test_entry_message_counts_the_position_from_one(tmp_path: Path) -> None:
    data = make_file_data([without(make_entry(BROKEN_ID), "kana")])
    assert_message(
        tmp_path, data, f"entry {BROKEN_ID} (position 1) has no 'kana'"
    )


def test_entry_message_counts_every_earlier_entry(tmp_path: Path) -> None:
    words = [make_entry(str(number)) for number in range(1, 5)]
    words.append(without(make_entry(BROKEN_ID), "sense"))
    assert_message(
        tmp_path,
        make_file_data(words),
        f"entry {BROKEN_ID} (position 5) has no 'sense'",
    )


# ---------------------------------------------------------------------
# Case d: a kanji form
# ---------------------------------------------------------------------


def entry_with_kanji_form(form: object) -> dict[str, Any]:
    """Return a broken entry whose second kanji form is `form`."""
    return make_entry(BROKEN_ID, kanji=[make_kanji_form(), form])


@pytest.mark.parametrize(("value", "type_name"), NOT_AN_OBJECT)
def test_kanji_form_not_an_object_raises_format_error(
    tmp_path: Path, value: object, type_name: str
) -> None:
    assert_message(
        tmp_path,
        file_with_broken_entry(entry_with_kanji_form(value)),
        f"{BROKEN_ENTRY}: kanji form 2 must be an object, not {type_name}",
    )


@pytest.mark.parametrize("key", ["text", "common", "tags"])
def test_kanji_form_missing_key_raises_format_error(
    tmp_path: Path, key: str
) -> None:
    broken = entry_with_kanji_form(without(make_kanji_form(), key))
    assert_message(
        tmp_path,
        file_with_broken_entry(broken),
        f"{BROKEN_ENTRY}: kanji form 2 has no '{key}'",
    )


@pytest.mark.parametrize(("value", "type_name"), NOT_A_STRING)
def test_kanji_form_text_not_a_string_raises_format_error(
    tmp_path: Path, value: object, type_name: str
) -> None:
    broken = entry_with_kanji_form(make_kanji_form(text=value))
    assert_message(
        tmp_path,
        file_with_broken_entry(broken),
        f"{BROKEN_ENTRY}: kanji form 2: 'text' must be a string, "
        f"not {type_name}",
    )


@pytest.mark.parametrize(("value", "type_name"), NOT_A_BOOLEAN)
def test_kanji_form_common_not_a_boolean_raises_format_error(
    tmp_path: Path, value: object, type_name: str
) -> None:
    broken = entry_with_kanji_form(make_kanji_form(common=value))
    assert_message(
        tmp_path,
        file_with_broken_entry(broken),
        f"{BROKEN_ENTRY}: kanji form 2: 'common' must be a boolean, "
        f"not {type_name}",
    )


@pytest.mark.parametrize(("value", "type_name"), NOT_A_LIST)
def test_kanji_form_tags_not_a_list_raises_format_error(
    tmp_path: Path, value: object, type_name: str
) -> None:
    broken = entry_with_kanji_form(make_kanji_form(tags=value))
    assert_message(
        tmp_path,
        file_with_broken_entry(broken),
        f"{BROKEN_ENTRY}: kanji form 2: 'tags' must be a list, "
        f"not {type_name}",
    )


@pytest.mark.parametrize(("value", "type_name"), NOT_A_STRING_ITEM)
def test_kanji_form_tag_not_a_string_raises_format_error(
    tmp_path: Path, value: object, type_name: str
) -> None:
    broken = entry_with_kanji_form(make_kanji_form(tags=["ateji", value]))
    assert_message(
        tmp_path,
        file_with_broken_entry(broken),
        f"{BROKEN_ENTRY}: kanji form 2: 'tags' item 2 must be a string, "
        f"not {type_name}",
    )


def test_kanji_form_needs_no_applies_to_kanji(tmp_path: Path) -> None:
    # Only kana forms carry appliesToKanji.
    data = make_file_data([make_entry(kanji=[make_kanji_form()])])
    assert load_jmdict(write_json(tmp_path, data)).entry("100").kanji


# ---------------------------------------------------------------------
# Case e: a kana form
# ---------------------------------------------------------------------


def entry_with_kana_form(form: object) -> dict[str, Any]:
    """Return a broken entry whose second kana form is `form`."""
    return make_entry(BROKEN_ID, kana=[make_kana_form(), form])


@pytest.mark.parametrize(("value", "type_name"), NOT_AN_OBJECT)
def test_kana_form_not_an_object_raises_format_error(
    tmp_path: Path, value: object, type_name: str
) -> None:
    assert_message(
        tmp_path,
        file_with_broken_entry(entry_with_kana_form(value)),
        f"{BROKEN_ENTRY}: kana form 2 must be an object, not {type_name}",
    )


@pytest.mark.parametrize("key", ["text", "common", "tags", "appliesToKanji"])
def test_kana_form_missing_key_raises_format_error(
    tmp_path: Path, key: str
) -> None:
    broken = entry_with_kana_form(without(make_kana_form(), key))
    assert_message(
        tmp_path,
        file_with_broken_entry(broken),
        f"{BROKEN_ENTRY}: kana form 2 has no '{key}'",
    )


@pytest.mark.parametrize(("value", "type_name"), NOT_A_STRING)
def test_kana_form_text_not_a_string_raises_format_error(
    tmp_path: Path, value: object, type_name: str
) -> None:
    broken = entry_with_kana_form(make_kana_form(text=value))
    assert_message(
        tmp_path,
        file_with_broken_entry(broken),
        f"{BROKEN_ENTRY}: kana form 2: 'text' must be a string, "
        f"not {type_name}",
    )


@pytest.mark.parametrize(("value", "type_name"), NOT_A_BOOLEAN)
def test_kana_form_common_not_a_boolean_raises_format_error(
    tmp_path: Path, value: object, type_name: str
) -> None:
    broken = entry_with_kana_form(make_kana_form(common=value))
    assert_message(
        tmp_path,
        file_with_broken_entry(broken),
        f"{BROKEN_ENTRY}: kana form 2: 'common' must be a boolean, "
        f"not {type_name}",
    )


@pytest.mark.parametrize("key", ["tags", "appliesToKanji"])
@pytest.mark.parametrize(("value", "type_name"), NOT_A_LIST)
def test_kana_form_list_not_a_list_raises_format_error(
    tmp_path: Path, key: str, value: object, type_name: str
) -> None:
    broken = entry_with_kana_form(make_kana_form(**{key: value}))
    assert_message(
        tmp_path,
        file_with_broken_entry(broken),
        f"{BROKEN_ENTRY}: kana form 2: '{key}' must be a list, "
        f"not {type_name}",
    )


@pytest.mark.parametrize("key", ["tags", "appliesToKanji"])
@pytest.mark.parametrize(("value", "type_name"), NOT_A_STRING_ITEM)
def test_kana_form_list_item_not_a_string_raises_format_error(
    tmp_path: Path, key: str, value: object, type_name: str
) -> None:
    broken = entry_with_kana_form(make_kana_form(**{key: [value]}))
    assert_message(
        tmp_path,
        file_with_broken_entry(broken),
        f"{BROKEN_ENTRY}: kana form 2: '{key}' item 1 must be a string, "
        f"not {type_name}",
    )


def test_kana_form_with_empty_applies_to_kanji_loads(tmp_path: Path) -> None:
    data = make_file_data(
        [make_entry(kana=[make_kana_form(appliesToKanji=[])])]
    )
    entry = load_jmdict(write_json(tmp_path, data)).entry("100")
    assert entry.kana[0].applies_to_kanji == ()


# ---------------------------------------------------------------------
# Case f: a sense
# ---------------------------------------------------------------------


def entry_with_sense(sense: object) -> dict[str, Any]:
    """Return a broken entry whose third sense is `sense`."""
    return make_entry(BROKEN_ID, sense=[make_sense(), make_sense(), sense])


BROKEN_SENSE = f"{BROKEN_ENTRY}: sense 3"


@pytest.mark.parametrize(("value", "type_name"), NOT_AN_OBJECT)
def test_sense_not_an_object_raises_format_error(
    tmp_path: Path, value: object, type_name: str
) -> None:
    assert_message(
        tmp_path,
        file_with_broken_entry(entry_with_sense(value)),
        f"{BROKEN_SENSE} must be an object, not {type_name}",
    )


@pytest.mark.parametrize("key", [*SENSE_STRING_LIST_KEYS, "gloss"])
def test_sense_missing_key_raises_format_error(
    tmp_path: Path, key: str
) -> None:
    broken = entry_with_sense(without(make_sense(), key))
    assert_message(
        tmp_path,
        file_with_broken_entry(broken),
        f"{BROKEN_SENSE} has no '{key}'",
    )


@pytest.mark.parametrize("key", [*SENSE_STRING_LIST_KEYS, "gloss"])
@pytest.mark.parametrize(("value", "type_name"), NOT_A_LIST)
def test_sense_list_not_a_list_raises_format_error(
    tmp_path: Path, key: str, value: object, type_name: str
) -> None:
    broken = entry_with_sense(make_sense(**{key: value}))
    assert_message(
        tmp_path,
        file_with_broken_entry(broken),
        f"{BROKEN_SENSE}: '{key}' must be a list, not {type_name}",
    )


@pytest.mark.parametrize("key", SENSE_STRING_LIST_KEYS)
@pytest.mark.parametrize(("value", "type_name"), NOT_A_STRING_ITEM)
def test_sense_list_item_not_a_string_raises_format_error(
    tmp_path: Path, key: str, value: object, type_name: str
) -> None:
    broken = entry_with_sense(make_sense(**{key: ["*", "uk", value]}))
    assert_message(
        tmp_path,
        file_with_broken_entry(broken),
        f"{BROKEN_SENSE}: '{key}' item 3 must be a string, not {type_name}",
    )


@pytest.mark.parametrize(("value", "type_name"), NOT_AN_OBJECT)
def test_gloss_not_an_object_raises_format_error(
    tmp_path: Path, value: object, type_name: str
) -> None:
    broken = entry_with_sense(make_sense(gloss=[{"text": "thing"}, value]))
    assert_message(
        tmp_path,
        file_with_broken_entry(broken),
        f"{BROKEN_SENSE}: gloss 2 must be an object, not {type_name}",
    )


def test_gloss_without_text_raises_format_error(tmp_path: Path) -> None:
    gloss = {"lang": "eng", "gender": None, "type": None}
    broken = entry_with_sense(make_sense(gloss=[gloss]))
    assert_message(
        tmp_path,
        file_with_broken_entry(broken),
        f"{BROKEN_SENSE}: gloss 1 has no 'text'",
    )


@pytest.mark.parametrize(("value", "type_name"), NOT_A_STRING)
def test_gloss_text_not_a_string_raises_format_error(
    tmp_path: Path, value: object, type_name: str
) -> None:
    broken = entry_with_sense(make_sense(gloss=[{"text": value}]))
    assert_message(
        tmp_path,
        file_with_broken_entry(broken),
        f"{BROKEN_SENSE}: gloss 1: 'text' must be a string, not {type_name}",
    )


def test_sense_with_empty_lists_loads(tmp_path: Path) -> None:
    # Every list of a sense may be empty except `partOfSpeech` (see
    # the empty-value cases below).
    sense = make_sense(appliesToKanji=[], appliesToKana=[], misc=[], gloss=[])
    data = make_file_data([make_entry(sense=[sense])])
    loaded = load_jmdict(write_json(tmp_path, data)).entry("100").senses[0]
    assert loaded.applies_to_kanji == ()
    assert loaded.applies_to_kana == ()
    assert loaded.misc == ()
    assert loaded.glosses == ()


# ---------------------------------------------------------------------
# Case g: repeated ids
# ---------------------------------------------------------------------


def test_adjacent_repeated_id_raises_format_error(tmp_path: Path) -> None:
    data = make_file_data([make_entry("100"), make_entry("100")])
    assert_message(
        tmp_path,
        data,
        "entry 100 (position 2) has the same id as the entry at position 1",
    )


def test_distant_repeated_id_raises_format_error(tmp_path: Path) -> None:
    words = [make_entry("100"), make_entry("200"), make_entry("100")]
    assert_message(
        tmp_path,
        make_file_data(words),
        "entry 100 (position 3) has the same id as the entry at position 1",
    )


def test_repeated_id_with_other_content_raises_format_error(
    tmp_path: Path,
) -> None:
    # 物/もの and 者/もの under one id: entry(id) could return either.
    first = make_entry("100")
    second = make_entry("100", kanji=[make_kanji_form(text="者")])
    with pytest.raises(JmdictFormatError, match="entry 100 "):
        load_jmdict(write_json(tmp_path, make_file_data([first, second])))


def test_first_repeat_is_reported(tmp_path: Path) -> None:
    words = [make_entry("7"), make_entry("8"), make_entry("8")]
    words.append(make_entry("7"))
    assert_message(
        tmp_path,
        make_file_data(words),
        "entry 8 (position 3) has the same id as the entry at position 2",
    )


def test_ids_that_differ_only_in_leading_zero_load(tmp_path: Path) -> None:
    data = make_file_data([make_entry("100"), make_entry("0100")])
    dictionary = load_jmdict(write_json(tmp_path, data))
    assert [entry.id for entry in dictionary.entries] == ["100", "0100"]


# ---------------------------------------------------------------------
# Case h: the edition (languages and commonOnly)
# ---------------------------------------------------------------------

EDITION_NEEDED = (
    "the loader needs the full English file "
    """('languages' ["eng"], 'commonOnly' false)"""
)


def edition_message(key: str, found: str) -> str:
    return f"{EDITION_NEEDED}, but '{key}' is {found}"


def test_full_english_edition_loads(tmp_path: Path) -> None:
    data = make_file_data()
    assert data["languages"] == ["eng"]
    assert data["commonOnly"] is False
    assert len(load_jmdict(write_json(tmp_path, data)).entries) == 1


def test_extract_is_the_full_english_edition(
    jmdict_extract_path: Path,
) -> None:
    # The committed extract carries the edition of the full file it
    # was cut from, so it passes the check.
    raw = json.loads(jmdict_extract_path.read_text(encoding="utf-8"))
    assert raw["languages"] == ["eng"]
    assert raw["commonOnly"] is False


@pytest.mark.parametrize(
    ("languages", "found"),
    [
        (["eng", "ger"], '["eng", "ger"]'),  # an extra language
        (["ger", "eng"], '["ger", "eng"]'),  # extra language first
        (["ger"], '["ger"]'),  # another language only
        (["eng", "eng"], '["eng", "eng"]'),  # an extra entry
        ([], "[]"),
        (["ENG"], '["ENG"]'),  # case matters
        (["en"], '["en"]'),  # a two-letter code
        ([" eng"], '[" eng"]'),
        (["all"], '["all"]'),
    ],
)
def test_languages_other_than_english_only_raises_format_error(
    tmp_path: Path, languages: list[str], found: str
) -> None:
    data = make_file_data()
    data["languages"] = languages
    assert_message(tmp_path, data, edition_message("languages", found))


@pytest.mark.parametrize(
    ("languages", "found"),
    [
        ("eng", '"eng"'),  # a string, not a list
        (None, "null"),
        ({"eng": True}, '{"eng": true}'),
        ([["eng"]], '[["eng"]]'),
        (True, "true"),
    ],
)
def test_languages_not_a_list_raises_format_error(
    tmp_path: Path, languages: object, found: str
) -> None:
    data = make_file_data()
    data["languages"] = languages
    assert_message(tmp_path, data, edition_message("languages", found))


@pytest.mark.parametrize(
    ("common_only", "found"),
    [
        (True, "true"),  # a common-only file drops entries
        (0, "0"),  # equals False in Python, still refused
        (1, "1"),
        ("false", '"false"'),
        (None, "null"),
        ([], "[]"),
    ],
)
def test_common_only_other_than_false_raises_format_error(
    tmp_path: Path, common_only: object, found: str
) -> None:
    data = make_file_data()
    data["commonOnly"] = common_only
    assert_message(tmp_path, data, edition_message("commonOnly", found))


def test_languages_is_reported_before_common_only(tmp_path: Path) -> None:
    data = make_file_data()
    data["languages"] = ["ger"]
    data["commonOnly"] = True
    assert_message(tmp_path, data, edition_message("languages", '["ger"]'))


def test_edition_is_checked_before_the_entries(tmp_path: Path) -> None:
    # A wrong edition is reported even when the entries are broken
    # too, so the message names the real cause.
    data = make_file_data([None])
    data["commonOnly"] = True
    assert_message(tmp_path, data, edition_message("commonOnly", "true"))


def test_edition_message_names_non_ascii_values_as_written(
    tmp_path: Path,
) -> None:
    data = make_file_data()
    data["languages"] = ["日本語"]
    assert_message(tmp_path, data, edition_message("languages", '["日本語"]'))


# ---------------------------------------------------------------------
# Case i: empty values
# ---------------------------------------------------------------------


def test_empty_id_raises_format_error(tmp_path: Path) -> None:
    # The message names the position only, because the id is not
    # usable.
    assert_message(
        tmp_path,
        file_with_broken_entry(make_entry("")),
        "entry at position 2: 'id' must not be empty",
    )


def test_empty_id_in_first_entry_raises_format_error(tmp_path: Path) -> None:
    assert_message(
        tmp_path,
        make_file_data([make_entry("")]),
        "entry at position 1: 'id' must not be empty",
    )


def test_empty_kanji_text_raises_format_error(tmp_path: Path) -> None:
    broken = entry_with_kanji_form(make_kanji_form(text=""))
    assert_message(
        tmp_path,
        file_with_broken_entry(broken),
        f"{BROKEN_ENTRY}: kanji form 2: 'text' must not be empty",
    )


def test_empty_kana_text_raises_format_error(tmp_path: Path) -> None:
    broken = entry_with_kana_form(make_kana_form(text=""))
    assert_message(
        tmp_path,
        file_with_broken_entry(broken),
        f"{BROKEN_ENTRY}: kana form 2: 'text' must not be empty",
    )


def test_empty_kana_text_of_kana_only_entry_raises_format_error(
    tmp_path: Path,
) -> None:
    # Without the check, this entry would be indexed under '' and an
    # empty line in the word list would match it.
    broken = make_entry(BROKEN_ID, kanji=[], kana=[make_kana_form(text="")])
    assert_message(
        tmp_path,
        file_with_broken_entry(broken),
        f"{BROKEN_ENTRY}: kana form 1: 'text' must not be empty",
    )


def test_empty_part_of_speech_raises_format_error(tmp_path: Path) -> None:
    broken = entry_with_sense(make_sense(partOfSpeech=[]))
    assert_message(
        tmp_path,
        file_with_broken_entry(broken),
        f"{BROKEN_SENSE}: 'partOfSpeech' must not be empty",
    )


def test_empty_part_of_speech_in_first_sense_raises_format_error(
    tmp_path: Path,
) -> None:
    broken = make_entry(BROKEN_ID, sense=[make_sense(partOfSpeech=[])])
    assert_message(
        tmp_path,
        file_with_broken_entry(broken),
        f"{BROKEN_ENTRY}: sense 1: 'partOfSpeech' must not be empty",
    )


def test_wrong_type_is_reported_before_emptiness(tmp_path: Path) -> None:
    # A value of the wrong type keeps its type message, even when it
    # is "empty" in Python terms.
    broken = entry_with_sense(make_sense(partOfSpeech=None))
    assert_message(
        tmp_path,
        file_with_broken_entry(broken),
        f"{BROKEN_SENSE}: 'partOfSpeech' must be a list, not null",
    )


@pytest.mark.parametrize("key", ["appliesToKanji", "appliesToKana", "misc"])
def test_other_empty_sense_lists_load(tmp_path: Path, key: str) -> None:
    sense = make_sense(**{key: []})
    data = make_file_data([make_entry(sense=[sense])])
    assert load_jmdict(write_json(tmp_path, data)).entry("100")


def test_one_character_values_load(tmp_path: Path) -> None:
    # The shortest non-empty values are accepted.
    entry = make_entry(
        "1",
        kanji=[make_kanji_form(text="木")],
        kana=[make_kana_form(text="き")],
        sense=[make_sense(partOfSpeech=["n"])],
    )
    loaded = load_jmdict(write_json(tmp_path, make_file_data([entry])))
    word = loaded.entry("1")
    assert word.kanji[0].text == "木"
    assert word.kana[0].text == "き"
    assert word.senses[0].part_of_speech == ("n",)


def test_blank_text_is_not_treated_as_empty(tmp_path: Path) -> None:
    # Only the empty string is refused. A text of spaces is not empty,
    # and the loader keeps it as stored.
    entry = make_entry(kana=[make_kana_form(text=" ")])
    loaded = load_jmdict(write_json(tmp_path, make_file_data([entry])))
    assert loaded.entry("100").kana[0].text == " "


# ---------------------------------------------------------------------
# Booleans, numbers and strings are never taken for one another
# ---------------------------------------------------------------------


def test_boolean_is_not_accepted_as_a_string(tmp_path: Path) -> None:
    broken = entry_with_kana_form(make_kana_form(text=True))
    with pytest.raises(JmdictFormatError, match="must be a string"):
        load_jmdict(write_json(tmp_path, file_with_broken_entry(broken)))


def test_boolean_is_not_accepted_as_a_list(tmp_path: Path) -> None:
    broken = entry_with_sense(make_sense(misc=False))
    with pytest.raises(JmdictFormatError, match="must be a list"):
        load_jmdict(write_json(tmp_path, file_with_broken_entry(broken)))


@pytest.mark.parametrize("number", [0, 1])
def test_number_is_not_accepted_as_a_boolean(
    tmp_path: Path, number: int
) -> None:
    broken = entry_with_kanji_form(make_kanji_form(common=number))
    with pytest.raises(JmdictFormatError, match="must be a boolean"):
        load_jmdict(write_json(tmp_path, file_with_broken_entry(broken)))


def test_kana_applies_to_kanji_string_is_not_split(tmp_path: Path) -> None:
    broken = entry_with_kana_form(make_kana_form(appliesToKanji="上る"))
    assert_message(
        tmp_path,
        file_with_broken_entry(broken),
        f"{BROKEN_ENTRY}: kana form 2: 'appliesToKanji' must be a list, "
        "not a string",
    )


def test_sense_applies_to_kanji_string_is_not_split(tmp_path: Path) -> None:
    broken = entry_with_sense(make_sense(appliesToKanji="上る"))
    assert_message(
        tmp_path,
        file_with_broken_entry(broken),
        f"{BROKEN_SENSE}: 'appliesToKanji' must be a list, not a string",
    )


# ---------------------------------------------------------------------
# Every message starts with the path, in the agreed format
# ---------------------------------------------------------------------


def break_utf8(path: Path) -> None:
    path.write_bytes(b"\xff\xfe{}")


def break_json(path: Path) -> None:
    path.write_text("{", encoding="utf-8")


def write_data(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def broken_data_cases() -> list[object]:
    """Return one made-up file per kind of shape problem."""
    no_words = without(make_file_data(), "words")
    words_object = make_file_data()
    words_object["words"] = {}
    tags_list = make_file_data()
    tags_list["tags"] = []
    id_number = make_entry()
    id_number["id"] = 100
    other_language = make_file_data()
    other_language["languages"] = ["eng", "ger"]
    common_only = make_file_data()
    common_only["commonOnly"] = True
    return [
        [],
        no_words,
        words_object,
        tags_list,
        make_file_data([None]),
        make_file_data([without(make_entry(), "id")]),
        make_file_data([id_number]),
        make_file_data([make_entry(kana="もの")]),
        make_file_data([entry_with_kanji_form(make_kanji_form(common=1))]),
        make_file_data([entry_with_kana_form(make_kana_form(tags="uk"))]),
        make_file_data([entry_with_sense(without(make_sense(), "misc"))]),
        make_file_data([entry_with_sense(make_sense(gloss=["thing"]))]),
        make_file_data([make_entry("100"), make_entry("100")]),
        without(make_file_data(), "languages"),
        other_language,
        common_only,
        make_file_data([make_entry("")]),
        make_file_data([entry_with_kanji_form(make_kanji_form(text=""))]),
        make_file_data([entry_with_kana_form(make_kana_form(text=""))]),
        make_file_data([entry_with_sense(make_sense(partOfSpeech=[]))]),
    ]


@pytest.mark.parametrize(
    "write_broken_file",
    [
        pytest.param(break_utf8, id="not-utf8"),
        pytest.param(break_json, id="not-json"),
        *[
            pytest.param(
                lambda path, data=data: write_data(path, data),
                id=f"shape-{number}",
            )
            for number, data in enumerate(broken_data_cases(), start=1)
        ],
    ],
)
def test_every_format_error_starts_with_the_path(
    tmp_path: Path, write_broken_file: Callable[[Path], None]
) -> None:
    # A folder name with a space and Japanese text, as a real path
    # may have.
    folder = tmp_path / "辞書 data"
    folder.mkdir()
    path = folder / "jmdict-eng.json"
    write_broken_file(path)
    with pytest.raises(JmdictFormatError) as caught:
        load_jmdict(path)
    assert str(caught.value).startswith(str(path))


def test_message_format_of_a_nested_problem(tmp_path: Path) -> None:
    words = [make_entry(str(1000 + number)) for number in range(1, 12)]
    senses = [make_sense(), make_sense(), without(make_sense(), "misc")]
    words.append(make_entry(NOBORU_ID, sense=senses))
    path, message = format_error_message(tmp_path, make_file_data(words))
    assert message == (
        f"{path}: entry 1352570 (position 12): sense 3 has no 'misc'"
    )


def test_message_format_without_usable_id(tmp_path: Path) -> None:
    words = [make_entry("100"), make_entry("200"), {"kanji": []}]
    path, message = format_error_message(tmp_path, make_file_data(words))
    assert message == f"{path}: entry at position 3 has no 'id'"


# ---------------------------------------------------------------------
# The extract still loads unchanged
# ---------------------------------------------------------------------


def expected_entry(word: dict[str, Any]) -> Entry:
    """Convert one raw word by hand, without the loader's code."""
    return Entry(
        id=word["id"],
        kanji=tuple(
            KanjiForm(
                text=form["text"],
                common=form["common"],
                tags=tuple(form["tags"]),
            )
            for form in word["kanji"]
        ),
        kana=tuple(
            KanaForm(
                text=form["text"],
                common=form["common"],
                tags=tuple(form["tags"]),
                applies_to_kanji=tuple(form["appliesToKanji"]),
            )
            for form in word["kana"]
        ),
        senses=tuple(
            Sense(
                number=number,
                part_of_speech=tuple(sense["partOfSpeech"]),
                applies_to_kanji=tuple(sense["appliesToKanji"]),
                applies_to_kana=tuple(sense["appliesToKana"]),
                misc=tuple(sense["misc"]),
                glosses=tuple(gloss["text"] for gloss in sense["gloss"]),
            )
            for number, sense in enumerate(word["sense"], start=1)
        ),
    )


def test_extract_loads_unchanged(
    jmdict_extract: Dictionary, jmdict_extract_path: Path
) -> None:
    raw = json.loads(jmdict_extract_path.read_text(encoding="utf-8"))
    assert jmdict_extract.version == raw["version"]
    assert jmdict_extract.dict_date == raw["dictDate"]
    assert jmdict_extract.tags == raw["tags"]
    expected = tuple(expected_entry(word) for word in raw["words"])
    assert jmdict_extract.entries == expected
    assert len(jmdict_extract.entries_by_id) == EXTRACT_ENTRY_COUNT
