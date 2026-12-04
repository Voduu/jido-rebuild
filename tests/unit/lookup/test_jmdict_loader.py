"""Tests for the JMdict loader (design doc 4.2 and 4.5).

The facts of real entries come from the committed extract. The error
cases use small made-up files written to tmp_path.
"""

import dataclasses
import json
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
    load_jmdict,
)

EXTRACT_ENTRY_COUNT = 29
EXTRACT_FIRST_ID = "1005010"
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


def make_entry(entry_id: str = "100", **overrides: object) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "id": entry_id,
        "kanji": [{"common": True, "text": "物", "tags": []}],
        "kana": [
            {
                "common": True,
                "text": "もの",
                "tags": [],
                "appliesToKanji": ["*"],
            }
        ],
        "sense": [make_sense()],
    }
    entry.update(overrides)
    return entry


def make_file_data(
    words: list[dict[str, Any]] | None = None,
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


def test_extract_has_29_entries(jmdict_extract: Dictionary) -> None:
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


@pytest.mark.parametrize("key", ["words", "version", "dictDate", "tags"])
def test_missing_top_level_key_raises_format_error(
    tmp_path: Path, key: str
) -> None:
    data = make_file_data()
    del data[key]
    with pytest.raises(JmdictFormatError, match=f"'{key}' is missing"):
        load_jmdict(write_json(tmp_path, data))


@pytest.mark.parametrize("key", ["languages", "commonOnly", "dictRevisions"])
def test_unread_top_level_key_may_be_missing(tmp_path: Path, key: str) -> None:
    data = make_file_data()
    del data[key]
    assert load_jmdict(write_json(tmp_path, data)).version == "9.9.9"


def test_entry_without_id_raises_format_error(tmp_path: Path) -> None:
    entry = make_entry()
    del entry["id"]
    data = make_file_data([make_entry("100"), entry])
    with pytest.raises(JmdictFormatError, match="an entry has no 'id'"):
        load_jmdict(write_json(tmp_path, data))


@pytest.mark.parametrize("key", ["kanji", "kana", "sense"])
def test_entry_without_key_raises_format_error_naming_id(
    tmp_path: Path, key: str
) -> None:
    broken = make_entry("4242")
    del broken[key]
    data = make_file_data([make_entry("100"), broken])
    with pytest.raises(JmdictFormatError, match=f"entry 4242 has no '{key}'"):
        load_jmdict(write_json(tmp_path, data))


def test_format_error_names_the_file(tmp_path: Path) -> None:
    path = write_json(tmp_path, make_file_data())
    data = make_file_data()
    del data["tags"]
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(JmdictFormatError) as caught:
        load_jmdict(path)
    assert str(path) in str(caught.value)
