"""Checks on the committed JMdict test extract.

These tests read only the committed files. The full dictionary file
is absent in CI, so nothing here touches it.
"""

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
EXTRACT_PATH = PROJECT_ROOT / "tests" / "fixtures" / "jmdict-extract.json"
NOTICE_PATH = PROJECT_ROOT / "tests" / "fixtures" / "jmdict-extract.NOTICE.md"
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "cut_jmdict_extract.py"

PINNED_DICT_DATE = "2026-11-23"
EXPECTED_TOP_LEVEL_KEYS = {
    "version",
    "languages",
    "commonOnly",
    "dictDate",
    "dictRevisions",
    "tags",
    "words",
}
REQUIRED_ENTRY_KEYS = ("id", "kanji", "kana", "sense")

# どうし matches 12 entries in the full file (design doc 4.2).
DOUSHI_ENTRY_COUNT = 12

# The pin tests swap the real entry count for this small one, so the
# made-up source files stay tiny.
SMALL_PIN_COUNT = 3


def load_cut_script() -> ModuleType:
    # scripts/ is not a package, so the script is loaded from its path.
    spec = importlib.util.spec_from_file_location(
        "cut_jmdict_extract", SCRIPT_PATH
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CUT_SCRIPT = load_cut_script()


@pytest.fixture(scope="module")
def extract() -> dict:
    with EXTRACT_PATH.open(encoding="utf-8") as source:
        return json.load(source)


def forms_of(entry: dict) -> set[str]:
    # Every kanji text and kana text, as the lookup index sees them.
    kanji_texts = {kanji["text"] for kanji in entry["kanji"]}
    kana_texts = {kana["text"] for kana in entry["kana"]}
    return kanji_texts | kana_texts


def ids_matching(extract: dict, word: str) -> list[str]:
    return [
        entry["id"] for entry in extract["words"] if word in forms_of(entry)
    ]


# --- File and header -------------------------------------------------


def test_extract_loads_as_a_json_object(extract: dict) -> None:
    assert isinstance(extract, dict)


def test_extract_dict_date_is_pinned(extract: dict) -> None:
    assert extract["dictDate"] == PINNED_DICT_DATE


def test_script_pins_the_same_dict_date() -> None:
    assert CUT_SCRIPT.EXPECTED_DICT_DATE == PINNED_DICT_DATE


def test_extract_top_level_keys_match_the_list(extract: dict) -> None:
    assert set(extract) == EXPECTED_TOP_LEVEL_KEYS


def test_extract_keeps_the_tag_table(extract: dict) -> None:
    # The full tags table stays; the lookup reads "uk" from it (4.2).
    assert "uk" in extract["tags"]


def test_extract_ends_with_a_newline() -> None:
    assert EXTRACT_PATH.read_bytes().endswith(b"\n")


def test_extract_is_written_without_ascii_escapes() -> None:
    # ensure_ascii=False keeps Japanese text readable in the file.
    text = EXTRACT_PATH.read_text(encoding="utf-8")
    assert "\\u" not in text
    assert "登る" in text


# --- Entries ---------------------------------------------------------


def test_extract_has_entries(extract: dict) -> None:
    assert len(extract["words"]) > 0


@pytest.mark.parametrize("key", REQUIRED_ENTRY_KEYS)
def test_every_entry_has_required_key(extract: dict, key: str) -> None:
    missing = [
        entry.get("id", "<no id>")
        for entry in extract["words"]
        if key not in entry
    ]
    assert missing == []


def test_entry_ids_are_unique(extract: dict) -> None:
    entry_ids = [entry["id"] for entry in extract["words"]]
    assert len(entry_ids) == len(set(entry_ids))


def test_every_entry_matches_a_word_in_words(extract: dict) -> None:
    # The selection rule keeps only entries that contain a listed word.
    words = set(CUT_SCRIPT.WORDS)
    unselected = [
        entry["id"]
        for entry in extract["words"]
        if not forms_of(entry) & words
    ]
    assert unselected == []


# --- Words -----------------------------------------------------------


def test_words_constant_has_no_repeats() -> None:
    assert len(CUT_SCRIPT.WORDS) == len(set(CUT_SCRIPT.WORDS))


@pytest.mark.parametrize("word", CUT_SCRIPT.WORDS)
def test_word_matches_at_least_one_entry(extract: dict, word: str) -> None:
    assert ids_matching(extract, word) != []


def test_no_match_example_is_in_not_present() -> None:
    assert "世界文化遺産" in CUT_SCRIPT.NOT_PRESENT


@pytest.mark.parametrize("typed", ["友好的な", "勉強する", "学校する"])
def test_suffix_forms_are_in_not_present(typed: str) -> None:
    # A typed suffix form must miss the first lookup (4.2, step 1).
    assert typed in CUT_SCRIPT.NOT_PRESENT


def test_doushi_keeps_all_twelve_entries(extract: dict) -> None:
    # The kana fallback example needs every entry with this reading.
    assert len(ids_matching(extract, "どうし")) == DOUSHI_ENTRY_COUNT


def test_noboru_entry_follows_agaru_entry_in_source_order(
    extract: dict,
) -> None:
    # Kept entries stay in the source order; the あがる entry
    # (1352290) comes before the のぼる entry (1352570) there.
    assert ids_matching(extract, "上る") == ["1352290", "1352570"]


# --- Part-of-speech codes for the suffix fallback (4.2) --------------


def only_entry_with_form(extract: dict, word: str) -> dict:
    entries = [entry for entry in extract["words"] if word in forms_of(entry)]
    assert len(entries) == 1, f"{word} should match exactly one entry"
    return entries[0]


def part_of_speech_codes(entry: dict) -> set[str]:
    return {code for sense in entry["sense"] for code in sense["partOfSpeech"]}


def has_vs_code(entry: dict) -> bool:
    return any(code.startswith("vs") for code in part_of_speech_codes(entry))


def test_yuukouteki_entry_has_adj_na(extract: dict) -> None:
    # 友好的な is accepted because the stem's entry carries adj-na.
    entry = only_entry_with_form(extract, "友好的")
    assert "adj-na" in part_of_speech_codes(entry)


def test_benkyou_entry_has_a_vs_code(extract: dict) -> None:
    # 勉強する is accepted because the stem's entry carries a vs code.
    entry = only_entry_with_form(extract, "勉強")
    assert has_vs_code(entry)


def test_gakkou_entry_has_no_vs_code(extract: dict) -> None:
    # 学校する goes to the no-match list: 学校 has no vs code.
    entry = only_entry_with_form(extract, "学校")
    assert not has_vs_code(entry)


# --- Script logic on small made-up data ------------------------------


def make_entry(entry_id: str, kanji: list[str], kana: list[str]) -> dict:
    return {
        "id": entry_id,
        "kanji": [{"text": text} for text in kanji],
        "kana": [{"text": text} for text in kana],
        "sense": [],
    }


def make_source(dict_date: str, entry_count: int) -> dict:
    entries = [
        make_entry(str(number), [], []) for number in range(entry_count)
    ]
    return {"dictDate": dict_date, "words": entries}


def test_pin_check_accepts_the_pinned_file(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(CUT_SCRIPT, "EXPECTED_ENTRY_COUNT", SMALL_PIN_COUNT)
    source = make_source(PINNED_DICT_DATE, SMALL_PIN_COUNT)
    assert CUT_SCRIPT.find_source_mismatches(source) == []


def test_pin_check_rejects_another_dict_date(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Same release number, different file (4.5).
    monkeypatch.setattr(CUT_SCRIPT, "EXPECTED_ENTRY_COUNT", SMALL_PIN_COUNT)
    source = make_source("2026-10-26", SMALL_PIN_COUNT)
    mismatches = CUT_SCRIPT.find_source_mismatches(source)
    assert len(mismatches) == 1
    assert "2026-10-26" in mismatches[0]


def test_pin_check_rejects_another_entry_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(CUT_SCRIPT, "EXPECTED_ENTRY_COUNT", SMALL_PIN_COUNT)
    source = make_source(PINNED_DICT_DATE, SMALL_PIN_COUNT - 1)
    mismatches = CUT_SCRIPT.find_source_mismatches(source)
    assert len(mismatches) == 1
    assert f"entry count is {SMALL_PIN_COUNT - 1}" in mismatches[0]


def test_pin_check_reports_both_differences(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(CUT_SCRIPT, "EXPECTED_ENTRY_COUNT", SMALL_PIN_COUNT)
    source = make_source("2026-10-26", SMALL_PIN_COUNT - 1)
    assert len(CUT_SCRIPT.find_source_mismatches(source)) == 2


def test_pin_check_handles_missing_keys() -> None:
    assert len(CUT_SCRIPT.find_source_mismatches({})) == 2


def test_selection_matches_kanji_and_kana_and_keeps_order() -> None:
    entries = [
        make_entry("1", ["上がる", "上る"], ["あがる"]),
        make_entry("2", ["他"], ["ほか"]),
        make_entry("3", [], ["ルート"]),
        make_entry("4", ["上る", "登る"], ["のぼる"]),
    ]
    kept, matches = CUT_SCRIPT.select_entries(entries, ("上る", "ルート"))
    assert [entry["id"] for entry in kept] == ["1", "3", "4"]
    assert matches == {"上る": ["1", "4"], "ルート": ["3"]}


def test_selection_keeps_an_entry_once_when_two_words_match() -> None:
    entries = [make_entry("1", ["登る", "昇る"], ["のぼる"])]
    kept, matches = CUT_SCRIPT.select_entries(entries, ("登る", "昇る"))
    assert [entry["id"] for entry in kept] == ["1"]
    assert matches == {"登る": ["1"], "昇る": ["1"]}


def test_selection_reports_a_word_with_no_match() -> None:
    entries = [make_entry("1", ["今日"], ["きょう"])]
    kept, matches = CUT_SCRIPT.select_entries(entries, ("明日",))
    assert kept == []
    assert matches == {"明日": []}


def test_selection_does_not_match_part_of_a_form() -> None:
    # 勉強する is not a written form of 勉強; only exact text counts.
    entries = [make_entry("1", ["勉強"], ["べんきょう"])]
    kept, _ = CUT_SCRIPT.select_entries(entries, ("勉強する",))
    assert kept == []


def test_find_present_words_finds_a_forbidden_word() -> None:
    entries = [
        make_entry("1", ["世界"], ["せかい"]),
        make_entry("2", ["世界文化遺産"], ["せかいぶんかいさん"]),
    ]
    present = CUT_SCRIPT.find_present_words(entries, ("世界文化遺産",))
    assert present == {"世界文化遺産": ["2"]}


def test_find_present_words_is_empty_when_absent() -> None:
    entries = [make_entry("1", ["世界"], ["せかい"])]
    assert CUT_SCRIPT.find_present_words(entries, ("世界文化遺産",)) == {}


def test_build_extract_copies_keys_and_replaces_words() -> None:
    source = {
        key: f"value of {key}" for key in CUT_SCRIPT.COPIED_TOP_LEVEL_KEYS
    }
    source["words"] = ["all", "entries"]
    extract = CUT_SCRIPT.build_extract(source, ["kept"])
    assert set(extract) == EXPECTED_TOP_LEVEL_KEYS
    assert extract["words"] == ["kept"]
    assert extract["version"] == "value of version"


def test_write_extract_is_utf8_with_final_newline(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "extract.json"
    CUT_SCRIPT.write_extract({"word": "登る"}, path)
    data = path.read_bytes()
    assert data == '{\n "word": "登る"\n}\n'.encode()


# --- main() on small made-up source files ----------------------------

# The made-up source: four entries, in an order the success test
# checks. 上る and ルート are the words to keep; entry 2 is never kept.
MADE_UP_DICT_DATE = "2030-01-01"
MADE_UP_ENTRIES = (
    ("1", ["上がる", "上る"], ["あがる"]),
    ("2", ["他"], ["ほか"]),
    ("3", ["上る", "登る"], ["のぼる"]),
    ("4", [], ["ルート"]),
)
MADE_UP_WORDS = ("上る", "ルート")
MADE_UP_KEPT_IDS = ["1", "3", "4"]
MADE_UP_NOT_PRESENT = ("世界文化遺産",)


def made_up_source() -> dict:
    # Every copied top-level key is present, as in the real file.
    source = {
        key: f"value of {key}" for key in CUT_SCRIPT.COPIED_TOP_LEVEL_KEYS
    }
    source["dictDate"] = MADE_UP_DICT_DATE
    source["words"] = [
        make_entry(entry_id, kanji, kana)
        for entry_id, kanji, kana in MADE_UP_ENTRIES
    ]
    return source


def write_source(tmp_path: Path, source: dict) -> Path:
    path = tmp_path / "full.json"
    path.write_text(json.dumps(source, ensure_ascii=False), encoding="utf-8")
    return path


@pytest.fixture
def pin_made_up_source(monkeypatch: pytest.MonkeyPatch) -> None:
    # Point the script's constants at the made-up source.
    monkeypatch.setattr(CUT_SCRIPT, "EXPECTED_DICT_DATE", MADE_UP_DICT_DATE)
    monkeypatch.setattr(
        CUT_SCRIPT, "EXPECTED_ENTRY_COUNT", len(MADE_UP_ENTRIES)
    )
    monkeypatch.setattr(CUT_SCRIPT, "WORDS", MADE_UP_WORDS)
    monkeypatch.setattr(CUT_SCRIPT, "NOT_PRESENT", MADE_UP_NOT_PRESENT)


def run_main(tmp_path: Path, source: dict) -> tuple[int, Path]:
    source_path = write_source(tmp_path, source)
    output_path = tmp_path / "out" / "extract.json"
    exit_code = CUT_SCRIPT.main([str(source_path), str(output_path)])
    return exit_code, output_path


def test_exit_codes_have_the_documented_values() -> None:
    assert CUT_SCRIPT.EXIT_SUCCESS == 0
    assert CUT_SCRIPT.EXIT_SOURCE_MISMATCH == 1
    assert CUT_SCRIPT.EXIT_NOT_PRESENT_FOUND == 3
    assert CUT_SCRIPT.EXIT_WORD_MISSING == 4


def test_usage_error_exits_with_argparse_code_2() -> None:
    # 2 belongs to argparse, which is why no script code uses it.
    with pytest.raises(SystemExit) as raised:
        CUT_SCRIPT.main([])
    assert raised.value.code == 2


@pytest.mark.usefixtures("pin_made_up_source")
def test_main_success_writes_kept_entries_in_source_order(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    exit_code, output_path = run_main(tmp_path, made_up_source())
    assert exit_code == CUT_SCRIPT.EXIT_SUCCESS
    written = json.loads(output_path.read_text(encoding="utf-8"))
    assert [entry["id"] for entry in written["words"]] == MADE_UP_KEPT_IDS
    assert set(written) == EXPECTED_TOP_LEVEL_KEYS
    assert written["dictDate"] == MADE_UP_DICT_DATE
    assert written["version"] == "value of version"
    captured = capsys.readouterr()
    assert f"Wrote {len(MADE_UP_KEPT_IDS)} entries" in captured.out
    assert captured.err == ""


@pytest.mark.usefixtures("pin_made_up_source")
def test_main_success_is_byte_identical_on_a_second_run(
    tmp_path: Path,
) -> None:
    _, output_path = run_main(tmp_path, made_up_source())
    first_run = output_path.read_bytes()
    _, output_path = run_main(tmp_path, made_up_source())
    assert output_path.read_bytes() == first_run


@pytest.mark.usefixtures("pin_made_up_source")
def test_main_reads_the_command_line_when_argv_is_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source_path = write_source(tmp_path, made_up_source())
    output_path = tmp_path / "extract.json"
    command_line = [
        "cut_jmdict_extract.py",
        str(source_path),
        str(output_path),
    ]
    monkeypatch.setattr(CUT_SCRIPT.sys, "argv", command_line)
    assert CUT_SCRIPT.main() == CUT_SCRIPT.EXIT_SUCCESS
    assert output_path.is_file()


@pytest.mark.usefixtures("pin_made_up_source")
def test_main_stops_on_another_dict_date(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = made_up_source()
    source["dictDate"] = "2029-12-31"
    exit_code, output_path = run_main(tmp_path, source)
    assert exit_code == CUT_SCRIPT.EXIT_SOURCE_MISMATCH
    assert not output_path.exists()
    assert "2029-12-31" in capsys.readouterr().err


@pytest.mark.usefixtures("pin_made_up_source")
def test_main_stops_on_another_entry_count(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = made_up_source()
    source["words"].append(make_entry("5", ["余分"], ["よぶん"]))
    exit_code, output_path = run_main(tmp_path, source)
    assert exit_code == CUT_SCRIPT.EXIT_SOURCE_MISMATCH
    assert not output_path.exists()
    assert f"entry count is {len(MADE_UP_ENTRIES) + 1}" in (
        capsys.readouterr().err
    )


@pytest.mark.usefixtures("pin_made_up_source")
@pytest.mark.parametrize(
    ("kanji", "kana"),
    [
        (["世界文化遺産"], ["せかいぶんかいさん"]),
        ([], ["世界文化遺産"]),
    ],
    ids=["as-kanji-text", "as-kana-text"],
)
def test_main_stops_when_a_not_present_word_is_a_form(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    kanji: list[str],
    kana: list[str],
) -> None:
    # The entry replaces entry 2, so the entry count still fits.
    source = made_up_source()
    source["words"][1] = make_entry("2", kanji, kana)
    exit_code, output_path = run_main(tmp_path, source)
    assert exit_code == CUT_SCRIPT.EXIT_NOT_PRESENT_FOUND
    assert not output_path.exists()
    assert "世界文化遺産" in capsys.readouterr().err


@pytest.mark.usefixtures("pin_made_up_source")
def test_main_stops_when_a_word_has_no_entry(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Entry 4 loses ルート; the entry count stays the same.
    source = made_up_source()
    source["words"][3] = make_entry("4", [], ["ルーター"])
    exit_code, output_path = run_main(tmp_path, source)
    assert exit_code == CUT_SCRIPT.EXIT_WORD_MISSING
    assert not output_path.exists()
    error_text = capsys.readouterr().err
    assert "ルート matches no entry" in error_text
    assert "上る" not in error_text


@pytest.mark.usefixtures("pin_made_up_source")
def test_main_names_every_missing_word(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = made_up_source()
    source["words"] = [
        make_entry(str(number), ["他"], ["ほか"])
        for number in range(len(MADE_UP_ENTRIES))
    ]
    exit_code, _ = run_main(tmp_path, source)
    assert exit_code == CUT_SCRIPT.EXIT_WORD_MISSING
    error_text = capsys.readouterr().err
    assert "上る matches no entry" in error_text
    assert "ルート matches no entry" in error_text


@pytest.mark.usefixtures("pin_made_up_source")
def test_main_failure_leaves_an_existing_extract_unchanged(
    tmp_path: Path,
) -> None:
    # A failed re-pin must not replace the committed extract.
    output_path = tmp_path / "out" / "extract.json"
    output_path.parent.mkdir()
    output_path.write_text("good extract\n", encoding="utf-8")
    source = made_up_source()
    source["words"][3] = make_entry("4", [], ["ルーター"])
    exit_code, output_path = run_main(tmp_path, source)
    assert exit_code == CUT_SCRIPT.EXIT_WORD_MISSING
    assert output_path.read_text(encoding="utf-8") == "good extract\n"


def test_find_missing_words_keeps_words_order() -> None:
    matches = {"上る": [], "ルート": ["4"], "登る": []}
    assert CUT_SCRIPT.find_missing_words(matches) == ["上る", "登る"]


def test_find_missing_words_is_empty_when_all_match() -> None:
    assert CUT_SCRIPT.find_missing_words({"上る": ["1"]}) == []


# --- Notice ----------------------------------------------------------


def test_notice_file_exists() -> None:
    assert NOTICE_PATH.is_file()


def test_notice_mentions_edrdg() -> None:
    assert "EDRDG" in NOTICE_PATH.read_text(encoding="utf-8")
