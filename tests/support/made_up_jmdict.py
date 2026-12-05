"""Small made-up JMdict files for cases the pinned extract lacks.

The shapes follow the real file (design doc 4.5), so the loader and
the indexes treat them like the real entries.
"""

import json
from pathlib import Path
from typing import Any

from jido.lookup.index import LookupIndexes, build_indexes
from jido.lookup.jmdict import load_jmdict

ALL = ["*"]


def sense(
    glosses: list[str],
    codes: list[str] | None = None,
    kanji: list[str] | None = None,
    kana: list[str] | None = None,
    misc: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "partOfSpeech": codes or ["n"],
        "appliesToKanji": ALL if kanji is None else kanji,
        "appliesToKana": ALL if kana is None else kana,
        "misc": misc or [],
        "gloss": [{"lang": "eng", "text": text} for text in glosses],
    }


def reading(
    text: str, applies_to_kanji: list[str] | None = None
) -> dict[str, Any]:
    return {
        "common": False,
        "text": text,
        "tags": [],
        "appliesToKanji": ALL
        if applies_to_kanji is None
        else applies_to_kanji,
    }


def entry(
    entry_id: str,
    kanji: list[str],
    readings: list[dict[str, Any] | str],
    senses: list[dict[str, Any]],
    common: bool = False,
) -> dict[str, Any]:
    kana = [
        reading(item) if isinstance(item, str) else item for item in readings
    ]
    for form in kana:
        form["common"] = common
    return {
        "id": entry_id,
        "kanji": [
            {"common": common, "text": text, "tags": []} for text in kanji
        ],
        "kana": kana,
        "sense": senses,
    }


def build(tmp_path: Path, entries: list[dict[str, Any]]) -> LookupIndexes:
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
    return build_indexes(load_jmdict(path))
