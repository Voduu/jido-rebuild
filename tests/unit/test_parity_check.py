"""Tests for the parity check script (design doc 14.4).

Every dictionary entry and every export here is made up. The real
deck and the full dictionary never appear in tests.
"""

import importlib.util
import json
import os
from pathlib import Path
from types import ModuleType

import pytest
from support.made_up_jmdict import build, entry, reading, sense

from jido.lookup.index import LookupIndexes
from jido.lookup.matching import Match

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "parity_check.py"


def load_parity_script() -> ModuleType:
    # scripts/ is not a package, so the script is loaded from its path.
    spec = importlib.util.spec_from_file_location("parity_check", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PARITY = load_parity_script()

TAB_HEADER = (
    "#separator:tab\n"
    "#html:true\n"
    "#notetype column:1\n"
    "#deck column:2\n"
    "#tags column:14\n"
)

JIDO_AUDIO = "[sound:jido-0123abcd.mp3]"
OTHER_AUDIO = "[sound:hypertts-0123abcd.mp3]"


# ---------------------------------------------------------------------
# The made-up dictionary
# ---------------------------------------------------------------------


def made_up_entries() -> list[dict]:
    return [
        # One reading, one sense: the exact case.
        entry("100", ["食べる"], ["たべる"], [sense(["to eat"], ["v1"])]),
        # Two senses, so a meaning can join two sense texts.
        entry(
            "200",
            ["発見"],
            ["はっけん"],
            [
                sense(["discovery", "detection"], ["n", "vs"]),
                sense(["finding"], ["n"]),
            ],
        ),
        # A katakana-and-kanji spelling with a hiragana reading.
        entry("300", ["ゴミ箱"], ["ごみばこ"], [sense(["trash can"])]),
        # あがる applies to 上る only, so typing 登る drops it.
        entry(
            "400",
            ["上る", "登る"],
            ["のぼる", reading("あがる", ["上る"])],
            [sense(["to ascend"], ["v5r"])],
        ),
        # A kanji entry with no `uk` sense: kana input reaches it only
        # through the kana fallback.
        entry(
            "500", ["勉強"], ["べんきょう"], [sense(["study"], ["n", "vs"])]
        ),
        # A kana-only entry with a katakana reading.
        entry("600", [], ["コーヒー"], [sense(["coffee"])]),
        # Two entries share 人, with different readings.
        entry("700", ["人"], ["ひと"], [sense(["person"])]),
        entry("710", ["人"], ["じん"], [sense(["-ian; -ite"], ["suf"])]),
        # あく applies to 開く but no sense lists it, so the chain
        # drops it (a raw reading that is not offered).
        entry(
            "800",
            ["開く"],
            ["ひらく", "あく"],
            [sense(["to open"], ["v5k"], kana=["ひらく"])],
        ),
        # A kana-only entry with two readings: typing one gives that
        # reading only.
        entry(
            "900",
            [],
            ["ちょっと", "ちっと"],
            [sense(["a little"], ["adv"])],
        ),
    ]


@pytest.fixture(scope="module")
def indexes(tmp_path_factory: pytest.TempPathFactory) -> LookupIndexes:
    return build(tmp_path_factory.mktemp("jmdict"), made_up_entries())


@pytest.fixture(scope="module")
def dictionary_path(tmp_path_factory: pytest.TempPathFactory) -> Path:
    # The same entries as a file, for the end-to-end run of main().
    data = {
        "version": "9.9.9",
        "languages": ["eng"],
        "commonOnly": False,
        "dictDate": "2000-01-01",
        "tags": {},
        "words": made_up_entries(),
    }
    path = tmp_path_factory.mktemp("dictionary") / "jmdict.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def export_row(*columns: str) -> str:
    # Joins columns with tabs, quoting a column the way Anki does when
    # it holds a quote, a tab or a newline.
    quoted = []
    for column in columns:
        if any(mark in column for mark in ('"', "\t", "\n")):
            column = '"' + column.replace('"', '""') + '"'
        quoted.append(column)
    return "\t".join(quoted) + "\n"


def vocab_row(
    note_type: str,
    expression: str,
    meaning: str,
    reading_field: str,
    audio: str,
) -> str:
    # 14 columns, as in the confirmed mapping: 3 Expression, 4 Meaning,
    # 5 Reading, 10 Audio, 14 tags.
    columns = [note_type, "Deck", expression, meaning, reading_field]
    columns += ["sentence", "sentence meaning", "<svg></svg>", "1"]
    columns += [audio, "[sound:sentence.mp3]", "notes", "", ""]
    return export_row(*columns)


def old_row(front: str, back: str) -> str:
    return export_row(
        "Japanese (and reversed card)", "Deck", front, back, *[""] * 10
    )


def one_note(text: str) -> object:
    notes = PARITY.parse_export(text)
    assert len(notes) == 1
    return notes[0]


def matches_for(typed: str, indexes: LookupIndexes) -> tuple[Match, ...]:
    return PARITY.find_word_matches(typed, indexes)


# ---------------------------------------------------------------------
# The header
# ---------------------------------------------------------------------


def test_header_reads_separator_html_and_columns() -> None:
    header = PARITY.parse_header(TAB_HEADER.splitlines())
    assert header.separator == "\t"
    assert header.html is True
    assert header.notetype_column == 1
    assert header.deck_column == 2
    assert header.tags_column == 14
    assert header.guid_column is None


def test_header_reads_guid_column() -> None:
    lines = ["#separator:tab", "#guid column:1", "#notetype column:2"]
    header = PARITY.parse_header(lines)
    assert header.guid_column == 1
    assert header.notetype_column == 2
    assert header.deck_column is None
    assert header.metadata_columns() == {1, 2}


def test_header_html_false_and_missing() -> None:
    false_header = PARITY.parse_header(
        ["#separator:tab", "#html:false", "#notetype column:1"]
    )
    missing_header = PARITY.parse_header(
        ["#separator:tab", "#notetype column:1"]
    )
    assert false_header.html is False
    assert missing_header.html is False


@pytest.mark.parametrize(
    ("value", "character"),
    [
        ("tab", "\t"),
        ("comma", ","),
        ("Comma", ","),
        ("semicolon", ";"),
        ("space", " "),
        ("pipe", "|"),
        ("colon", ":"),
        ("|", "|"),
    ],
)
def test_header_separator_names(value: str, character: str) -> None:
    header = PARITY.parse_header([f"#separator:{value}", "#notetype column:1"])
    assert header.separator == character


def test_header_without_notetype_column_is_an_error() -> None:
    lines = ["#separator:tab", "#html:true", "#deck column:1"]
    with pytest.raises(PARITY.ExportFormatError, match="notetype column"):
        PARITY.parse_header(lines)


def test_export_without_notetype_column_is_an_error() -> None:
    text = "#separator:tab\n#html:true\nword\tmeaning\n"
    with pytest.raises(PARITY.ExportFormatError, match="notetype column"):
        PARITY.parse_export(text)


def test_header_without_separator_is_an_error() -> None:
    with pytest.raises(PARITY.ExportFormatError, match="separator"):
        PARITY.parse_header(["#notetype column:1"])


def test_header_unknown_separator_name_is_an_error() -> None:
    with pytest.raises(PARITY.ExportFormatError, match="unknown separator"):
        PARITY.parse_header(["#separator:tilde", "#notetype column:1"])


@pytest.mark.parametrize("value", ["one", "0", "-1", ""])
def test_header_bad_column_number_is_an_error(value: str) -> None:
    lines = ["#separator:tab", f"#notetype column:{value}"]
    with pytest.raises(PARITY.ExportFormatError, match="column number"):
        PARITY.parse_header(lines)


# ---------------------------------------------------------------------
# The body
# ---------------------------------------------------------------------


def test_tab_export_reads_columns_by_number() -> None:
    text = TAB_HEADER + vocab_row(
        "Jido Model", "食べる", "to eat", "食[た]べる", JIDO_AUDIO
    )
    note = one_note(text)
    assert note.note_type == "Jido Model"
    assert note.deck == "Deck"
    assert note.column(3) == "食べる"
    assert note.column(10) == JIDO_AUDIO
    assert note.field_columns() == list(range(3, 14))


def test_quoted_multi_line_field_stays_one_field() -> None:
    text = TAB_HEADER + vocab_row(
        "Jido Model", "食べる", "to eat\nto consume", "たべる", JIDO_AUDIO
    )
    note = one_note(text)
    assert note.column(4) == "to eat\nto consume"
    assert note.column(5) == "たべる"


def test_quoted_field_with_doubled_quotes() -> None:
    text = TAB_HEADER + vocab_row(
        "Jido Model", "食べる", 'say "hi"', "たべる", JIDO_AUDIO
    )
    assert one_note(text).column(4) == 'say "hi"'


def test_line_starting_with_hash_inside_quoted_field_is_data() -> None:
    text = TAB_HEADER + vocab_row(
        "Jido Model", "食べる", "line one\n#not a header", "たべる", JIDO_AUDIO
    )
    assert one_note(text).column(4) == "line one\n#not a header"


def test_comma_export() -> None:
    text = (
        "#separator:comma\n"
        "#html:true\n"
        "#notetype column:1\n"
        'Basic,食べる,"to eat, to consume"\n'
    )
    note = one_note(text)
    assert note.note_type == "Basic"
    assert note.column(2) == "食べる"
    assert note.column(3) == "to eat, to consume"
    assert note.deck == ""
    assert note.field_columns() == [2, 3]


def test_empty_rows_are_skipped() -> None:
    text = TAB_HEADER + "\n" + old_row("猫", "cat") + "\n"
    notes = PARITY.parse_export(text)
    assert [note.column(3) for note in notes] == ["猫"]


def test_short_row_gives_empty_columns() -> None:
    note = one_note("#separator:tab\n#notetype column:1\nBasic\tword\n")
    assert note.column(2) == "word"
    assert note.column(10) == ""


def test_windows_line_endings() -> None:
    text = "#separator:tab\r\n#notetype column:1\r\nBasic\tword\r\n"
    note = one_note(text)
    assert note.note_type == "Basic"
    assert note.column(2) == "word"


# ---------------------------------------------------------------------
# Finding the export
# ---------------------------------------------------------------------


def test_find_export_file_takes_the_one_export(tmp_path: Path) -> None:
    export = tmp_path / "Selected Notes.txt"
    export.write_text(TAB_HEADER, encoding="utf-8")
    (tmp_path / "other.txt").write_text("not an export", encoding="utf-8")
    (tmp_path / "folder").mkdir()
    assert PARITY.find_export_file(tmp_path) == export


def test_find_export_file_with_none_is_an_error(tmp_path: Path) -> None:
    (tmp_path / "other.txt").write_text("hello", encoding="utf-8")
    with pytest.raises(PARITY.ExportFormatError, match="found 0"):
        PARITY.find_export_file(tmp_path)


def test_find_export_file_with_two_is_an_error(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text(TAB_HEADER, encoding="utf-8")
    (tmp_path / "b.txt").write_text(TAB_HEADER, encoding="utf-8")
    with pytest.raises(PARITY.ExportFormatError, match="found 2"):
        PARITY.find_export_file(tmp_path)


@pytest.mark.skipif(
    hasattr(os, "geteuid") and os.geteuid() == 0,
    reason="root can read a file with mode 000",
)
def test_find_export_file_skips_an_unreadable_file(tmp_path: Path) -> None:
    # A root-owned backup with mode 600 is unreadable for the script;
    # mode 000 makes the same case without root.
    export = tmp_path / "Selected Notes.txt"
    export.write_text(TAB_HEADER, encoding="utf-8")
    unreadable = tmp_path / "backup.sqlite"
    unreadable.write_bytes(b"secret")
    unreadable.chmod(0o000)
    try:
        assert PARITY.find_export_file(tmp_path) == export
    finally:
        unreadable.chmod(0o600)


@pytest.mark.skipif(
    hasattr(os, "geteuid") and os.geteuid() == 0,
    reason="root can read a file with mode 000",
)
def test_find_export_file_unreadable_file_is_not_an_export(
    tmp_path: Path,
) -> None:
    # With only an unreadable file, the result is "found 0".
    unreadable = tmp_path / "backup.sqlite"
    unreadable.write_text(TAB_HEADER, encoding="utf-8")
    unreadable.chmod(0o000)
    try:
        with pytest.raises(PARITY.ExportFormatError, match="found 0"):
            PARITY.find_export_file(tmp_path)
    finally:
        unreadable.chmod(0o600)


def test_find_export_file_skips_a_binary_file(tmp_path: Path) -> None:
    # Audio bytes that are not UTF-8, such as an MP3 frame header.
    export = tmp_path / "Selected Notes.txt"
    export.write_text(TAB_HEADER, encoding="utf-8")
    (tmp_path / "jido-0123abcd.mp3").write_bytes(b"\xff\xfb\x90\x64\x00\xfe")
    assert PARITY.find_export_file(tmp_path) == export


def test_find_export_file_skips_a_short_file(tmp_path: Path) -> None:
    # A file shorter than the prefix is read without an error.
    export = tmp_path / "Selected Notes.txt"
    export.write_text(TAB_HEADER, encoding="utf-8")
    (tmp_path / "empty.txt").write_bytes(b"")
    (tmp_path / "short.txt").write_bytes(b"#sep")
    assert PARITY.find_export_file(tmp_path) == export


# ---------------------------------------------------------------------
# Plain text
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "plain"),
    [
        ("食べる", "食べる"),
        ("<b>食べる</b>", "食べる"),
        ('<span style="color: rgb(1, 2, 3);">熱が</span>ある', "熱がある"),
        ("<spanstyle=x>連れて</spanstyle=x>帰る", "連れて帰る"),
        ("R&amp;D", "R&D"),
        ("のどが&nbsp;渇く", "のどが 渇く"),
        ("のどが 渇く", "のどが 渇く"),
        ("  食べる&nbsp;", "食べる"),
        ("a<br>b", "ab"),
        ("&lt;b&gt;", "<b>"),
        ("", ""),
    ],
)
def test_plain_text(raw: str, plain: str) -> None:
    assert PARITY.plain_text(raw) == plain


def test_plain_text_of_a_non_html_export_keeps_tags() -> None:
    assert PARITY.plain_text(" <b>x</b>&amp; ", is_html=False) == (
        "<b>x</b>&amp;"
    )


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("<b>食べる</b>", True),
        ("食べる<br>", True),
        ("R&amp;D", True),
        ("&#12354;", True),
        ("&#x3042;", True),
        ("食べる", False),
        ("R&D", False),
        ("食[た]べる", False),
    ],
)
def test_has_markup(raw: str, expected: bool) -> None:
    assert PARITY.has_markup(raw) is expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("食[た]べる", True),
        ("雑[ざっ] 誌[し]", True),
        ("[]", True),
        ("食べる", False),
        ("食[た", False),
    ],
)
def test_has_furigana_brackets(raw: str, expected: bool) -> None:
    assert PARITY.has_furigana_brackets(raw) is expected


@pytest.mark.parametrize(
    ("plain", "expected"),
    [
        ("食[た]べる", True),
        ("食[た", True),
        ("た]", True),
        ("食べる", False),
    ],
)
def test_needs_cleanup(plain: str, expected: bool) -> None:
    assert PARITY.needs_cleanup(plain) is expected


# ---------------------------------------------------------------------
# The reading helper
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("reading_field", "kana"),
    [
        ("食[た]べる", "たべる"),
        ("漢[かん]字[じ]", "かんじ"),
        ("晩[ばん]ご 飯[はん]", "ばんごはん"),
        ("今[こん]晩[ばん]", "こんばん"),
        ("コーヒー", "コーヒー"),
        ("たべる", "たべる"),
    ],
)
def test_furigana_to_kana(reading_field: str, kana: str) -> None:
    assert PARITY.furigana_to_kana(reading_field) == kana


def test_furigana_to_kana_reads_a_multi_kanji_run_as_one() -> None:
    assert PARITY.furigana_to_kana("母親[ははおや]") == "ははおや"


def test_furigana_to_kana_keeps_katakana_before_a_kanji() -> None:
    assert PARITY.furigana_to_kana("ゴミ 箱[ばこ]") == "ゴミばこ"


def test_furigana_to_kana_keeps_kanji_without_a_bracket() -> None:
    assert PARITY.furigana_to_kana("一 人[にん]") == "一にん"


def test_furigana_to_kana_strips_html_and_spaces() -> None:
    assert PARITY.furigana_to_kana("<b>食[た]</b>&nbsp;べる ") == "たべる"


def test_furigana_to_kana_of_empty_field() -> None:
    assert PARITY.furigana_to_kana("") == ""


# ---------------------------------------------------------------------
# Jido-made notes
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("audio", "expected"),
    [
        (JIDO_AUDIO, True),
        ("  " + JIDO_AUDIO, True),
        (OTHER_AUDIO, False),
        ("", False),
        ("[sound:Jido-0123.mp3]", False),
        ("x[sound:jido-0123.mp3]", False),
    ],
)
def test_is_jido_made(audio: str, expected: bool) -> None:
    assert PARITY.is_jido_made(audio) is expected


# ---------------------------------------------------------------------
# Lookup steps
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("typed", "step"),
    [
        ("食べる", "AS_TYPED"),
        ("コーヒー", "AS_TYPED"),
        ("勉強する", "SUFFIX"),
        ("べんきょう", "KANA_FALLBACK"),
        ("べんきょうする", "SUFFIX_KANA_FALLBACK"),
    ],
)
def test_lookup_step(indexes: LookupIndexes, typed: str, step: str) -> None:
    matches = matches_for(typed, indexes)
    assert PARITY.lookup_step(typed, matches) is PARITY.LookupStep[step]


# ---------------------------------------------------------------------
# The reading check
# ---------------------------------------------------------------------


def test_reading_exact(indexes: LookupIndexes) -> None:
    matches = matches_for("食べる", indexes)
    result = PARITY.classify_reading("たべる", matches)
    assert result is PARITY.ReadingClass.EXACT


def test_reading_exact_with_any_of_several_matches(
    indexes: LookupIndexes,
) -> None:
    matches = matches_for("人", indexes)
    assert len(matches) == 2
    for card_reading in ("ひと", "じん"):
        result = PARITY.classify_reading(card_reading, matches)
        assert result is PARITY.ReadingClass.EXACT


def test_reading_exact_with_katakana_reading(indexes: LookupIndexes) -> None:
    matches = matches_for("コーヒー", indexes)
    result = PARITY.classify_reading("コーヒー", matches)
    assert result is PARITY.ReadingClass.EXACT


def test_reading_katakana_only(indexes: LookupIndexes) -> None:
    # The card's furigana keeps ゴミ in katakana; the entry reads ごみ.
    matches = matches_for("ゴミ箱", indexes)
    result = PARITY.classify_reading("ゴミばこ", matches)
    assert result is PARITY.ReadingClass.KATAKANA_ONLY


def test_reading_katakana_only_the_other_way(indexes: LookupIndexes) -> None:
    matches = matches_for("コーヒー", indexes)
    result = PARITY.classify_reading("こーひー", matches)
    assert result is PARITY.ReadingClass.KATAKANA_ONLY


def test_reading_hidden_raw(indexes: LookupIndexes) -> None:
    # あく applies to 開く, but no sense lists it, so the chain drops
    # it. It is a raw reading of the typed form that is not offered.
    matches = matches_for("開く", indexes)
    assert PARITY.offered_texts(matches[0]) == ["ひらく"]
    result = PARITY.classify_reading("あく", matches)
    assert result is PARITY.ReadingClass.HIDDEN_RAW


def test_reading_restricted_to_another_spelling_is_no_match(
    indexes: LookupIndexes,
) -> None:
    # あがる is a reading of the entry, but restr limits it to 上る.
    # It does not apply to 登る at all, so it is no match, not a
    # hidden reading.
    matches = matches_for("登る", indexes)
    assert PARITY.offered_texts(matches[0]) == ["のぼる"]
    result = PARITY.classify_reading("あがる", matches)
    assert result is PARITY.ReadingClass.NO_MATCH


def test_reading_of_kana_input_other_reading_is_no_match(
    indexes: LookupIndexes,
) -> None:
    # Kana input applies only the typed kana. The entry's other
    # reading ちっと is not a hidden reading of ちょっと.
    matches = matches_for("ちょっと", indexes)
    assert PARITY.offered_texts(matches[0]) == ["ちょっと"]
    result = PARITY.classify_reading("ちっと", matches)
    assert result is PARITY.ReadingClass.NO_MATCH


def test_reading_hidden_raw_compares_exactly(
    indexes: LookupIndexes,
) -> None:
    # The hidden-raw check is exact: アく is not the raw reading あく,
    # and after katakana to hiragana it is still not offered.
    matches = matches_for("開く", indexes)
    result = PARITY.classify_reading("アく", matches)
    assert result is PARITY.ReadingClass.NO_MATCH


def test_reading_offered_wins_over_hidden(indexes: LookupIndexes) -> None:
    matches = matches_for("上る", indexes)
    result = PARITY.classify_reading("あがる", matches)
    assert result is PARITY.ReadingClass.EXACT


def test_reading_no_match(indexes: LookupIndexes) -> None:
    matches = matches_for("食べる", indexes)
    result = PARITY.classify_reading("くう", matches)
    assert result is PARITY.ReadingClass.NO_MATCH


def test_reading_with_suffix_on_the_card_is_no_match(
    indexes: LookupIndexes,
) -> None:
    # The chain strips する; the helper keeps it from the card.
    matches = matches_for("勉強する", indexes)
    result = PARITY.classify_reading("べんきょうする", matches)
    assert result is PARITY.ReadingClass.NO_MATCH


def test_reading_empty(indexes: LookupIndexes) -> None:
    matches = matches_for("食べる", indexes)
    result = PARITY.classify_reading("", matches)
    assert result is PARITY.ReadingClass.EMPTY


def test_reading_empty_wins_over_no_lookup() -> None:
    result = PARITY.classify_reading("", ())
    assert result is PARITY.ReadingClass.EMPTY


def test_reading_without_matches_is_not_checked() -> None:
    result = PARITY.classify_reading("たべる", ())
    assert result is PARITY.ReadingClass.NOT_CHECKED


# ---------------------------------------------------------------------
# The meaning check
# ---------------------------------------------------------------------


def test_meaning_match_one_sense(indexes: LookupIndexes) -> None:
    matches = matches_for("食べる", indexes)
    result = PARITY.classify_meaning("to eat", matches)
    assert result is PARITY.MeaningClass.MATCH


def test_meaning_match_two_senses(indexes: LookupIndexes) -> None:
    matches = matches_for("発見", indexes)
    meaning = "discovery; detection / finding"
    result = PARITY.classify_meaning(meaning, matches)
    assert result is PARITY.MeaningClass.MATCH


def test_meaning_match_on_second_of_several_matches(
    indexes: LookupIndexes,
) -> None:
    matches = matches_for("人", indexes)
    result = PARITY.classify_meaning("-ian; -ite", matches)
    assert result is PARITY.MeaningClass.MATCH


def test_meaning_free_text(indexes: LookupIndexes) -> None:
    matches = matches_for("発見", indexes)
    result = PARITY.classify_meaning("discovery", matches)
    assert result is PARITY.MeaningClass.FREE_TEXT


def test_meaning_with_old_separator_is_free_text(
    indexes: LookupIndexes,
) -> None:
    # Senses joined by "; " instead of " / " are not sense texts.
    matches = matches_for("発見", indexes)
    meaning = "discovery; detection; finding"
    result = PARITY.classify_meaning(meaning, matches)
    assert result is PARITY.MeaningClass.FREE_TEXT


def test_meaning_of_any_returned_match_is_a_match(
    indexes: LookupIndexes,
) -> None:
    # "person" is the sense of the ひと entry. The meaning check does
    # not look at the card's reading, so it matches whichever 人
    # entry the card was made from.
    matches = matches_for("人", indexes)
    result = PARITY.classify_meaning("person", matches)
    assert result is PARITY.MeaningClass.MATCH


def test_meaning_mixing_senses_of_two_matches_is_free_text(
    indexes: LookupIndexes,
) -> None:
    # Each match is parsed on its own, so senses taken from two
    # entries resolve for neither.
    matches = matches_for("人", indexes)
    result = PARITY.classify_meaning("person / -ian; -ite", matches)
    assert result is PARITY.MeaningClass.FREE_TEXT


def test_meaning_without_matches_is_not_checked() -> None:
    # No entry (or an expression that needs cleanup) gives no
    # matches: the meaning was never compared, so it is not a
    # difference and not free text.
    result = PARITY.classify_meaning("to eat", ())
    assert result is PARITY.MeaningClass.NOT_CHECKED


def test_empty_meaning_without_matches_is_not_checked() -> None:
    result = PARITY.classify_meaning("", ())
    assert result is PARITY.MeaningClass.NOT_CHECKED


def test_meaning_as_stored_unescapes_and_trims() -> None:
    stored = PARITY.meaning_as_stored(" R&amp;D ", "研究開発", "けんきゅう")
    assert stored == "R&D"


def test_meaning_as_stored_calls_the_duplicate_checks_function(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The script must measure what the duplicate check really does,
    # so it calls stored_meaning instead of copying its body.
    received = []

    def recording_stored_meaning(note: object) -> str:
        received.append(note)
        return "from stored_meaning"

    monkeypatch.setattr(PARITY, "stored_meaning", recording_stored_meaning)
    stored = PARITY.meaning_as_stored(" R&amp;D ", "研究開発", "けんきゅう")
    assert stored == "from stored_meaning"
    assert len(received) == 1
    note = received[0]
    assert isinstance(note, PARITY.ExistingNote)
    assert note.meaning == " R&amp;D "
    assert note.expression == "研究開発"
    assert note.reading == "けんきゅう"
    # A deck note: it has a note id and is not from this run.
    assert note.this_run is False
    assert note.note_id is not None


# ---------------------------------------------------------------------
# Whole notes
# ---------------------------------------------------------------------


def checked(text: str, indexes: LookupIndexes) -> object:
    return PARITY.check_note(one_note(TAB_HEADER + text), indexes)


def test_jido_made_note_gets_every_check(indexes: LookupIndexes) -> None:
    result = checked(
        vocab_row("Jido Model", "食べる", "to eat", "食[た]べる", JIDO_AUDIO),
        indexes,
    )
    assert result.lookup is PARITY.LookupStatus.FOUND
    assert result.step is PARITY.LookupStep.AS_TYPED
    assert result.card_reading == "たべる"
    assert result.reading is PARITY.ReadingClass.EXACT
    assert result.jido_made is True
    assert result.meaning_class is PARITY.MeaningClass.MATCH


def test_japanese_vocab_note_uses_the_same_columns(
    indexes: LookupIndexes,
) -> None:
    result = checked(
        vocab_row(
            "Japanese Vocab", "発見", "finding", "発[はっ]見[けん]", JIDO_AUDIO
        ),
        indexes,
    )
    assert result.reading is PARITY.ReadingClass.EXACT
    assert result.meaning_class is PARITY.MeaningClass.MATCH


def test_meaning_entities_are_unescaped(indexes: LookupIndexes) -> None:
    row = vocab_row(
        "Jido Model", "食べる", "to&nbsp;eat", "たべる", JIDO_AUDIO
    )
    result = checked(row, indexes)
    # plain_meaning unescapes &nbsp; to a non-breaking space, which no
    # sense text holds, so the meaning is free text.
    assert result.meaning == "to eat"
    assert result.meaning_class is PARITY.MeaningClass.FREE_TEXT


def test_other_audio_skips_the_meaning_check(indexes: LookupIndexes) -> None:
    result = checked(
        vocab_row("Jido Model", "食べる", "eat!", "たべる", OTHER_AUDIO),
        indexes,
    )
    assert result.jido_made is False
    assert result.reading is PARITY.ReadingClass.EXACT
    assert result.meaning_class is None


def test_old_type_gets_the_lookup_check_only(indexes: LookupIndexes) -> None:
    result = checked(old_row("食べる", "to eat"), indexes)
    assert result.lookup is PARITY.LookupStatus.FOUND
    assert result.reading is None
    assert result.meaning_class is None
    assert result.jido_made is False


def test_old_type_with_jido_audio_column_still_lookup_only(
    indexes: LookupIndexes,
) -> None:
    # Column 10 is not Audio in an old-type note.
    row = export_row(
        "Basic", "Deck", "食べる", "to eat", *[""] * 5, JIDO_AUDIO, "", "", ""
    )
    result = checked(row, indexes)
    assert result.jido_made is False
    assert result.reading is None


def test_old_type_uses_the_first_field_column(indexes: LookupIndexes) -> None:
    text = (
        "#separator:tab\n#guid column:1\n#notetype column:2\n"
        "abc\tBasic\t食べる\tto eat\n"
    )
    result = PARITY.check_note(one_note(text), indexes)
    assert result.expression == "食べる"
    assert result.lookup is PARITY.LookupStatus.FOUND


def test_old_type_without_fields_is_an_error(indexes: LookupIndexes) -> None:
    note = one_note("#separator:tab\n#notetype column:1\nBasic\n")
    with pytest.raises(PARITY.ExportFormatError, match="no field"):
        PARITY.check_note(note, indexes)


def test_note_type_names_are_exact(indexes: LookupIndexes) -> None:
    # "Japanese vocab" (lower-case v) is not a vocab note type.
    result = checked(
        vocab_row("Japanese vocab", "食べる", "to eat", "たべる", JIDO_AUDIO),
        indexes,
    )
    assert result.reading is None


def test_expression_with_markup_is_cleaned_before_lookup(
    indexes: LookupIndexes,
) -> None:
    result = checked(old_row("<b>食べる</b>&nbsp;", "to eat"), indexes)
    assert result.expression == "食べる"
    assert result.lookup is PARITY.LookupStatus.FOUND


def test_expression_with_furigana_needs_cleanup(
    indexes: LookupIndexes,
) -> None:
    result = checked(old_row("食[た]べる", "to eat"), indexes)
    assert result.lookup is PARITY.LookupStatus.NEEDS_CLEANUP
    assert result.matches == ()


def test_vocab_note_needing_cleanup_is_not_reading_checked(
    indexes: LookupIndexes,
) -> None:
    result = checked(
        vocab_row("Jido Model", "食[た]べる", "to eat", "たべる", JIDO_AUDIO),
        indexes,
    )
    assert result.lookup is PARITY.LookupStatus.NEEDS_CLEANUP
    assert result.reading is PARITY.ReadingClass.NOT_CHECKED
    assert result.meaning_class is PARITY.MeaningClass.NOT_CHECKED


def test_expression_with_no_entry(indexes: LookupIndexes) -> None:
    result = checked(old_row("存在しない", "nothing"), indexes)
    assert result.lookup is PARITY.LookupStatus.NO_ENTRY
    assert result.step is None


def test_empty_expression(indexes: LookupIndexes) -> None:
    result = checked(old_row("<br>", "nothing"), indexes)
    assert result.lookup is PARITY.LookupStatus.EMPTY


def test_vocab_note_without_reading(indexes: LookupIndexes) -> None:
    result = checked(
        vocab_row("Japanese Vocab", "食べる", "to eat", "", OTHER_AUDIO),
        indexes,
    )
    assert result.reading is PARITY.ReadingClass.EMPTY


def test_jido_made_note_with_no_entry_is_not_meaning_checked(
    indexes: LookupIndexes,
) -> None:
    result = checked(
        vocab_row(
            "Jido Model", "存在しない", "nothing", "そんざい", JIDO_AUDIO
        ),
        indexes,
    )
    assert result.lookup is PARITY.LookupStatus.NO_ENTRY
    assert result.jido_made is True
    assert result.meaning_class is PARITY.MeaningClass.NOT_CHECKED


def test_meaning_match_with_katakana_only_reading(
    indexes: LookupIndexes,
) -> None:
    # The reading problem stays in the reading check; the meaning is
    # the entry's sense, so it matches.
    result = checked(
        vocab_row(
            "Jido Model", "ゴミ箱", "trash can", "ゴミ 箱[ばこ]", JIDO_AUDIO
        ),
        indexes,
    )
    assert result.reading is PARITY.ReadingClass.KATAKANA_ONLY
    assert result.meaning_class is PARITY.MeaningClass.MATCH


def test_meaning_match_with_reading_that_keeps_the_suffix(
    indexes: LookupIndexes,
) -> None:
    result = checked(
        vocab_row(
            "Japanese Vocab",
            "勉強する",
            "study",
            "勉[べん]強[きょう]する",
            JIDO_AUDIO,
        ),
        indexes,
    )
    assert result.reading is PARITY.ReadingClass.NO_MATCH
    assert result.meaning_class is PARITY.MeaningClass.MATCH


def test_meaning_match_with_hidden_raw_reading(
    indexes: LookupIndexes,
) -> None:
    result = checked(
        vocab_row("Jido Model", "開く", "to open", "あく", JIDO_AUDIO),
        indexes,
    )
    assert result.reading is PARITY.ReadingClass.HIDDEN_RAW
    assert result.meaning_class is PARITY.MeaningClass.MATCH


# ---------------------------------------------------------------------
# The whole run
# ---------------------------------------------------------------------


def write_export(folder: Path) -> None:
    rows = [
        vocab_row("Jido Model", "食べる", "to eat", "食[た]べる", JIDO_AUDIO),
        vocab_row("Jido Model", "発見", "discovery", "はっけん", JIDO_AUDIO),
        vocab_row(
            "Japanese Vocab", "ゴミ箱", "bin", "ゴミ 箱[ばこ]", OTHER_AUDIO
        ),
        old_row("猫[ねこ]", "cat"),
        old_row("存在しない", "nothing"),
    ]
    text = TAB_HEADER + "".join(rows)
    (folder / "Selected Notes.txt").write_text(text, encoding="utf-8")


def test_main_writes_the_report_and_prints_the_summary(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    dictionary_path: Path,
) -> None:
    write_export(tmp_path)
    monkeypatch.setenv("JIDO_DATA_DIR", str(tmp_path))
    export = tmp_path / "Selected Notes.txt"

    assert PARITY.main([str(export), str(dictionary_path)]) == 0

    printed = capsys.readouterr().out
    report = (tmp_path / "parity_report.txt").read_text(encoding="utf-8")
    assert "load and index" in printed
    assert "peak memory" in printed
    assert "slice 2 replaces it" in printed
    for text in (printed, report):
        assert "     3  found" in text
        assert "     1  no entry" in text
        assert "     1  needs cleanup" in text
        assert "     1  meaning matches" in text
        assert "     1  meaning difference: free text" in text
        assert "'存在しない'" in text
        assert "'猫[ねこ]'" in text
        assert "match only after katakana to hiragana" in text
        assert "card:  'discovery'" in text
        assert "200: discovery; detection | finding" in text


def test_main_finds_the_export_in_the_data_folder(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    dictionary_path: Path,
) -> None:
    # With no arguments, both files come from the data folder.
    write_export(tmp_path)
    default_dictionary = tmp_path / "jmdict-eng-3.6.2.json"
    default_dictionary.write_bytes(dictionary_path.read_bytes())
    monkeypatch.setenv("JIDO_DATA_DIR", str(tmp_path))

    assert PARITY.main([]) == 0
    assert "     3  found" in capsys.readouterr().out
    assert (tmp_path / "parity_report.txt").exists()


def test_main_without_export_reports_an_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("JIDO_DATA_DIR", str(tmp_path))
    assert PARITY.main([]) == 1
    assert "found 0" in capsys.readouterr().err
    assert not (tmp_path / "parity_report.txt").exists()


def test_main_with_export_lacking_notetype_column(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (tmp_path / "Selected Notes.txt").write_text(
        "#separator:tab\n#html:true\nword\tmeaning\n", encoding="utf-8"
    )
    monkeypatch.setenv("JIDO_DATA_DIR", str(tmp_path))
    assert PARITY.main([]) == 1
    assert "notetype column" in capsys.readouterr().err


def test_main_counts_not_checked_meanings_apart(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    dictionary_path: Path,
) -> None:
    rows = [
        # No entry: the meaning is not checked.
        vocab_row(
            "Jido Model", "存在しない", "nothing", "そんざい", JIDO_AUDIO
        ),
        # Needs cleanup: the meaning is not checked.
        vocab_row("Jido Model", "食[た]べる", "to eat", "たべる", JIDO_AUDIO),
        # A reading problem with a matching meaning.
        vocab_row(
            "Jido Model", "ゴミ箱", "trash can", "ゴミ 箱[ばこ]", JIDO_AUDIO
        ),
        # Free text.
        vocab_row("Jido Model", "発見", "discovery", "はっけん", JIDO_AUDIO),
    ]
    export = tmp_path / "Selected Notes.txt"
    export.write_text(TAB_HEADER + "".join(rows), encoding="utf-8")
    monkeypatch.setenv("JIDO_DATA_DIR", str(tmp_path))

    assert PARITY.main([str(export), str(dictionary_path)]) == 0

    printed = capsys.readouterr().out
    report = (tmp_path / "parity_report.txt").read_text(encoding="utf-8")
    for text in (printed, report):
        assert "     2  not checked (no entry or needs cleanup)" in text
        assert "     1  meaning matches" in text
        assert "     1  meaning difference: free text" in text
        assert "card:  'discovery'" in text
        assert "card:  'nothing'" not in text
        assert "card:  'trash can'" not in text
        assert "match only after katakana to hiragana" in text
    # Both outputs count the meaning list by note.
    assert "Meaning differences (Jido-made): 1\n" in printed
    assert "Meaning differences (Jido-made): 1\n" in report


# ---------------------------------------------------------------------
# The export layout check
# ---------------------------------------------------------------------

GUID_HEADER = (
    "#separator:tab\n"
    "#html:true\n"
    "#guid column:1\n"
    "#notetype column:2\n"
    "#deck column:3\n"
    "#tags column:15\n"
)


def layout_error(text: str) -> str:
    notes = PARITY.parse_export(text)
    with pytest.raises(PARITY.ExportFormatError) as raised:
        PARITY.check_layout(notes)
    return str(raised.value)


def test_layout_check_accepts_the_expected_layout() -> None:
    rows = vocab_row("Jido Model", "食べる", "to eat", "たべる", JIDO_AUDIO)
    rows += old_row("猫", "cat")
    PARITY.check_layout(PARITY.parse_export(TAB_HEADER + rows))


def test_layout_check_accepts_an_export_with_no_rows() -> None:
    PARITY.check_layout(PARITY.parse_export(TAB_HEADER))


def test_layout_check_rejects_a_guid_column() -> None:
    # "Include unique identifier" ticked: every column moves right.
    row = export_row(
        "abc123",
        *vocab_row("Jido Model", "食べる", "to eat", "たべる", JIDO_AUDIO)
        .rstrip("\n")
        .split("\t"),
    )
    message = layout_error(GUID_HEADER + row)
    assert "expected notetype column 1, deck column 2, no guid column" in (
        message
    )
    assert "tags column 14, 14 columns per row" in message
    assert "notetype column 2, deck column 3, guid column 1" in message
    assert "tags column 15" in message


def test_layout_check_rejects_a_missing_deck_column() -> None:
    header = "#separator:tab\n#notetype column:1\n#tags column:14\n"
    message = layout_error(header + old_row("猫", "cat"))
    assert "no deck column" in message


def test_layout_check_rejects_a_missing_tags_column() -> None:
    header = "#separator:tab\n#notetype column:1\n#deck column:2\n"
    message = layout_error(header + old_row("猫", "cat"))
    assert "no tags column" in message


def test_layout_check_rejects_swapped_columns() -> None:
    header = (
        "#separator:tab\n#notetype column:2\n#deck column:1\n#tags column:14\n"
    )
    message = layout_error(header + old_row("猫", "cat"))
    assert "the file has notetype column 2, deck column 1" in message


def test_layout_check_rejects_tags_before_the_last_column() -> None:
    header = (
        "#separator:tab\n#notetype column:1\n#deck column:2\n#tags column:13\n"
    )
    message = layout_error(header + old_row("猫", "cat"))
    assert "tags column 13" in message


@pytest.mark.parametrize("width", [13, 15])
def test_layout_check_rejects_a_row_of_another_width(width: int) -> None:
    good = old_row("猫", "cat")
    bad = export_row(*["x"] * width)
    message = layout_error(TAB_HEADER + good + bad)
    assert "14 columns per row" in message
    # TAB_HEADER is lines 1 to 5, the good row line 6.
    assert f"the row on line 7 of the file has {width} columns" in message
    assert "1 row has another number of columns" in message


def test_layout_check_counts_every_row_of_another_width() -> None:
    rows = old_row("猫", "cat") + export_row("a", "b") + export_row("c")
    message = layout_error(TAB_HEADER + rows)
    assert "2 rows have another number of columns" in message
    assert "the row on line 7 of the file has 2 columns" in message


def test_layout_check_names_the_file_line_after_a_multi_line_field() -> None:
    # The quoted Meaning spans lines 6 and 7, so the bad row is on
    # line 8 of the file although it is the second note.
    good = vocab_row(
        "Jido Model", "食べる", "to eat\nto consume", "たべる", JIDO_AUDIO
    )
    bad = export_row(*["x"] * 13)
    message = layout_error(TAB_HEADER + good + bad)
    assert "the row on line 8 of the file has 13 columns" in message


def test_layout_check_counts_blank_lines_in_the_file_line() -> None:
    # Blank rows are skipped as notes but are still file lines.
    good = old_row("猫", "cat")
    bad = export_row(*["x"] * 13)
    message = layout_error(TAB_HEADER + "\n" + good + "\n" + bad)
    assert "the row on line 9 of the file has 13 columns" in message


def test_layout_check_names_the_first_line_of_a_multi_line_bad_row() -> None:
    # A bad row that spans several lines is named by its first line.
    good = old_row("猫", "cat")
    bad = export_row("Basic", "Deck", "two\nlines")
    message = layout_error(TAB_HEADER + good + bad)
    assert "the row on line 7 of the file has 3 columns" in message


def test_layout_check_file_line_with_windows_line_endings() -> None:
    good = old_row("猫", "cat").replace("\n", "\r\n")
    bad = export_row(*["x"] * 13).replace("\n", "\r\n")
    header = TAB_HEADER.replace("\n", "\r\n")
    message = layout_error(header + good + bad)
    assert "the row on line 7 of the file has 13 columns" in message


def test_notes_know_their_first_file_line() -> None:
    rows = vocab_row(
        "Jido Model", "食べる", "to eat\nto consume", "たべる", JIDO_AUDIO
    )
    rows += "\n" + old_row("猫", "cat")
    notes = PARITY.parse_export(TAB_HEADER + rows)
    assert [note.line_number for note in notes] == [6, 9]


# The header of the expected layout without its "#html:true" line.
TAB_HEADER_WITHOUT_HTML = TAB_HEADER.replace("#html:true\n", "")


@pytest.mark.parametrize(
    "header",
    [
        TAB_HEADER.replace("#html:true", "#html:false"),
        TAB_HEADER_WITHOUT_HTML,
    ],
    ids=["html false", "no html line"],
)
def test_layout_check_rejects_an_export_without_html(header: str) -> None:
    message = layout_error(header + old_row("猫", "cat"))
    assert "#html:true" in message


def test_layout_check_html_error_is_not_a_width_error() -> None:
    # Right columns and widths: the html setting alone is reported.
    header = TAB_HEADER.replace("#html:true", "#html:false")
    message = layout_error(header + old_row("猫", "cat"))
    assert "columns per row" not in message


# ---------------------------------------------------------------------
# Setup mistakes end in a clean error, before the dictionary load
# ---------------------------------------------------------------------


@pytest.fixture
def no_dictionary_load(monkeypatch: pytest.MonkeyPatch) -> None:
    # A setup mistake must stop the run before the slow load starts.
    def fail(path: Path) -> object:
        raise AssertionError(f"the dictionary load started: {path}")

    monkeypatch.setattr(PARITY, "load_indexes", fail)


def run_main_expecting_error(
    argv: list[str],
    data_folder: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> str:
    monkeypatch.setenv("JIDO_DATA_DIR", str(data_folder))
    assert PARITY.main(argv) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("error: ")
    return captured.err


def test_main_with_missing_data_folder(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    no_dictionary_load: None,
) -> None:
    missing = tmp_path / "missing"
    error = run_main_expecting_error([], missing, monkeypatch, capsys)
    assert "data folder" in error
    assert str(missing) in error


def test_main_with_files_given_but_missing_data_folder(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    dictionary_path: Path,
    no_dictionary_load: None,
) -> None:
    # The report goes to the data folder, so it must exist even when
    # both input files are given.
    write_export(tmp_path)
    export = tmp_path / "Selected Notes.txt"
    missing = tmp_path / "missing"
    argv = [str(export), str(dictionary_path)]
    error = run_main_expecting_error(argv, missing, monkeypatch, capsys)
    assert str(missing) in error


def test_main_with_data_folder_that_is_a_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    no_dictionary_load: None,
) -> None:
    not_a_folder = tmp_path / "data"
    not_a_folder.write_text("", encoding="utf-8")
    error = run_main_expecting_error([], not_a_folder, monkeypatch, capsys)
    assert "data folder" in error


def test_main_with_empty_data_dir_variable_uses_data(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    no_dictionary_load: None,
) -> None:
    # The script takes its folder from jido.settings.resolve_data_dir,
    # so an empty JIDO_DATA_DIR means ./data, not the current folder.
    # tmp_path is the current folder and has no data/, so the run
    # stops at the data-folder check instead of looking for an export
    # in tmp_path.
    # The variable is set directly: run_main_expecting_error would
    # pass str(Path("")), which is "." and not empty.
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("JIDO_DATA_DIR", "")
    assert PARITY.main([]) == 1
    error = capsys.readouterr().err
    assert error == (
        "error: the data folder data does not exist "
        "(set JIDO_DATA_DIR or create it)\n"
    )


def test_main_with_data_folder_stat_permission_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    no_dictionary_load: None,
) -> None:
    # Path.is_dir lets a PermissionError escape, which gave a
    # traceback. chmod would not block a test run as root, so stat is
    # replaced with one that fails for the data folder only; every
    # other path goes to the real stat.
    data_folder = tmp_path / "data"
    data_folder.mkdir()
    original_stat = Path.stat

    def refuse_data_folder(
        self: Path, *, follow_symlinks: bool = True
    ) -> os.stat_result:
        if self == data_folder:
            raise PermissionError(13, "Permission denied", str(self))
        return original_stat(self, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(Path, "stat", refuse_data_folder)
    # run_main_expecting_error checks the exit code 1, the empty
    # standard output and the "error: " start.
    error = run_main_expecting_error([], data_folder, monkeypatch, capsys)
    assert error == f"error: cannot read {data_folder}: Permission denied\n"
    assert "Traceback" not in error


@pytest.mark.skipif(
    hasattr(os, "geteuid") and os.geteuid() == 0,
    reason="root can write to a read-only folder",
)
def test_main_with_read_only_data_folder(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    no_dictionary_load: None,
) -> None:
    write_export(tmp_path)
    tmp_path.chmod(0o500)
    try:
        error = run_main_expecting_error([], tmp_path, monkeypatch, capsys)
    finally:
        tmp_path.chmod(0o700)
    assert "cannot write the report" in error


def test_main_with_missing_export_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    dictionary_path: Path,
    no_dictionary_load: None,
) -> None:
    missing = tmp_path / "no export.txt"
    argv = [str(missing), str(dictionary_path)]
    error = run_main_expecting_error(argv, tmp_path, monkeypatch, capsys)
    assert str(missing) in error


def test_main_with_missing_dictionary_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    no_dictionary_load: None,
) -> None:
    # No arguments: the dictionary is looked for in the data folder.
    write_export(tmp_path)
    error = run_main_expecting_error([], tmp_path, monkeypatch, capsys)
    assert "jmdict-eng-3.6.2.json" in error
    assert not (tmp_path / "parity_report.txt").exists()


def test_main_with_dictionary_path_that_is_a_folder(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    no_dictionary_load: None,
) -> None:
    write_export(tmp_path)
    export = tmp_path / "Selected Notes.txt"
    argv = [str(export), str(tmp_path)]
    error = run_main_expecting_error(argv, tmp_path, monkeypatch, capsys)
    assert "dictionary" in error


def test_main_with_export_that_is_not_utf8(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    dictionary_path: Path,
    no_dictionary_load: None,
) -> None:
    export = tmp_path / "Selected Notes.txt"
    text = TAB_HEADER + old_row("猫", "cat")
    export.write_bytes(text.encode("shift_jis"))
    argv = [str(export), str(dictionary_path)]
    error = run_main_expecting_error(argv, tmp_path, monkeypatch, capsys)
    assert "UTF-8" in error
    assert str(export) in error


def test_main_with_export_of_another_layout(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    dictionary_path: Path,
    no_dictionary_load: None,
) -> None:
    export = tmp_path / "Selected Notes.txt"
    row = export_row("abc123", *["x"] * 14)
    export.write_text(GUID_HEADER + row, encoding="utf-8")
    argv = [str(export), str(dictionary_path)]
    error = run_main_expecting_error(argv, tmp_path, monkeypatch, capsys)
    assert "guid column 1" in error


@pytest.mark.parametrize(
    "header",
    [
        TAB_HEADER.replace("#html:true", "#html:false"),
        TAB_HEADER_WITHOUT_HTML,
    ],
    ids=["html false", "no html line"],
)
def test_main_with_export_without_html(
    header: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    dictionary_path: Path,
    no_dictionary_load: None,
) -> None:
    export = tmp_path / "Selected Notes.txt"
    export.write_text(header + old_row("猫", "cat"), encoding="utf-8")
    argv = [str(export), str(dictionary_path)]
    error = run_main_expecting_error(argv, tmp_path, monkeypatch, capsys)
    assert "#html:true" in error
    assert not (tmp_path / "parity_report.txt").exists()


@pytest.mark.skipif(
    hasattr(os, "geteuid") and os.geteuid() == 0,
    reason="root can read a file with mode 000",
)
def test_main_finds_the_export_beside_an_unreadable_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    no_dictionary_load: None,
) -> None:
    # The run gets past the export search to the dictionary check,
    # which fails cleanly because the folder holds no dictionary.
    write_export(tmp_path)
    unreadable = tmp_path / "backup.sqlite"
    unreadable.write_bytes(b"secret")
    unreadable.chmod(0o000)
    try:
        error = run_main_expecting_error([], tmp_path, monkeypatch, capsys)
    finally:
        unreadable.chmod(0o600)
    assert "jmdict-eng-3.6.2.json" in error


def test_main_with_format_error_while_checking(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    dictionary_path: Path,
) -> None:
    # check_note raises ExportFormatError for a row it cannot read.
    # The layout check makes that unreachable today, so the error is
    # forced here; the run must still end in a clean error.
    def broken_check(note: object, indexes: LookupIndexes) -> object:
        raise PARITY.ExportFormatError("a row has no field columns")

    monkeypatch.setattr(PARITY, "check_note", broken_check)
    write_export(tmp_path)
    export = tmp_path / "Selected Notes.txt"
    argv = [str(export), str(dictionary_path)]
    error = run_main_expecting_error(argv, tmp_path, monkeypatch, capsys)
    assert "no field columns" in error
    assert not (tmp_path / "parity_report.txt").exists()


def test_main_with_report_path_that_cannot_be_written(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    dictionary_path: Path,
) -> None:
    # A folder in the report's place passes the folder check, so the
    # write itself fails; it must still be a clean error.
    write_export(tmp_path)
    (tmp_path / "parity_report.txt").mkdir()
    export = tmp_path / "Selected Notes.txt"
    argv = [str(export), str(dictionary_path)]
    error = run_main_expecting_error(argv, tmp_path, monkeypatch, capsys)
    assert "parity_report.txt" in error


# ---------------------------------------------------------------------
# List headers count notes, and the summary says what it cut
# ---------------------------------------------------------------------


def free_text_rows(count: int) -> str:
    return "".join(
        vocab_row(
            "Jido Model", "発見", f"note {number}", "はっけん", JIDO_AUDIO
        )
        for number in range(count)
    )


def run_main_on_rows(
    rows: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    dictionary_path: Path,
) -> tuple[str, str]:
    export = tmp_path / "Selected Notes.txt"
    export.write_text(TAB_HEADER + rows, encoding="utf-8")
    monkeypatch.setenv("JIDO_DATA_DIR", str(tmp_path))
    assert PARITY.main([str(export), str(dictionary_path)]) == 0
    printed = capsys.readouterr().out
    report = (tmp_path / "parity_report.txt").read_text(encoding="utf-8")
    return printed, report


def test_summary_meaning_section_says_how_many_were_cut(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    dictionary_path: Path,
) -> None:
    printed, report = run_main_on_rows(
        free_text_rows(12), tmp_path, monkeypatch, capsys, dictionary_path
    )
    meaning_part = printed.split("Meaning differences (Jido-made)")[1]
    assert "card:  'note 9'" in meaning_part
    assert "card:  'note 10'" not in meaning_part
    assert "  ... 2 more in the report" in meaning_part
    # The report lists every note and cuts nothing.
    assert "card:  'note 11'" in report
    assert "more in the report" not in report.split("Meaning")[-1]


def test_summary_meaning_section_at_the_limit_cuts_nothing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    dictionary_path: Path,
) -> None:
    printed, _ = run_main_on_rows(
        free_text_rows(10), tmp_path, monkeypatch, capsys, dictionary_path
    )
    meaning_part = printed.split("Meaning differences (Jido-made)")[1]
    assert "card:  'note 9'" in meaning_part
    assert "more in the report" not in meaning_part.split("\n\n")[0]


def section_headers(text: str) -> dict[str, int]:
    # Every list section starts with an unindented "Title: count".
    titles = [title for title, _ in PARITY.list_sections([])]
    headers = {}
    for line in text.splitlines():
        for title in titles:
            if line.startswith(f"{title}: "):
                headers[title] = int(line.removeprefix(f"{title}: "))
    assert set(headers) == set(titles)
    return headers


def test_report_meaning_header_counts_notes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    dictionary_path: Path,
) -> None:
    # Each free-text note is a block of three lines (the note, the
    # card's meaning, one match), but the header counts notes.
    _, report = run_main_on_rows(
        free_text_rows(2), tmp_path, monkeypatch, capsys, dictionary_path
    )
    assert section_headers(report)["Meaning differences (Jido-made)"] == 2


def test_report_headers_equal_the_summary_headers(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    dictionary_path: Path,
) -> None:
    rows = free_text_rows(12)
    rows += vocab_row(
        "Japanese Vocab", "ゴミ箱", "bin", "ゴミ 箱[ばこ]", OTHER_AUDIO
    )
    rows += old_row("猫[ねこ]", "cat") + old_row("<b>存在しない</b>", "x")
    printed, report = run_main_on_rows(
        rows, tmp_path, monkeypatch, capsys, dictionary_path
    )
    expected = {
        "No entry": 1,
        "Needs cleanup (bracket left after cleanup)": 1,
        "Reading mismatches": 1,
        "Meaning differences (Jido-made)": 12,
        "Expression fields with tags or entities": 1,
        "Expression fields with furigana brackets": 1,
    }
    assert section_headers(printed) == expected
    assert section_headers(report) == expected
