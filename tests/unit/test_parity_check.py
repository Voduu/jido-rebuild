"""Tests for the parity check script (design doc 14.4).

Every dictionary entry and every export here is made up. The real
deck and the full dictionary never appear in tests.
"""

import importlib.util
import json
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
    # The summary counts the meaning list by note.
    assert "Meaning differences (Jido-made): 1 notes" in printed
