"""Tests for the system prompt and user message builders (6.13).

The packaged prompt file is read through load_system_prompt, never
from data/temp/, which is not in CI. Grammar points and known words
are made up.
"""

import re

import pytest

from jido.sentences.prompt import (
    GRAMMAR_HEADER,
    KNOWN_WORD_SEPARATOR,
    KNOWN_WORDS_HEADER,
    PROMPT_VERSION,
    build_system_prompt,
    build_user_message,
    grammar_section,
    known_words_section,
    load_system_prompt,
)

PROMPT = load_system_prompt()

TYPE_0_COLOR = "rgb(177, 156, 217)"

# The v4 Meaning line (design doc 6.13, prompt v4 change 1).
MEANING_LINE = (
    "The Meaning lists the English glosses of one dictionary sense, "
    "separated by semicolons. They are alternative wordings of the "
    "same sense. Use that sense. Write the English as a natural "
    "translation of the sentence in context, not as the gloss text."
)

# The katakana loanword line (design doc 6.5 and 6.10, prompt v5).
KATAKANA_LINE = (
    "- Katakana loanwords are also allowed, even when they are not on "
    "the Known words list, if an English speaker would understand them "
    "by ear (for example チーズ, タクシー, エレベーター). Do not use a "
    "katakana word whose meaning differs from its English source."
)

GRAMMAR = ["～てから (after doing)", "Particles: を、で、に、へ", "Nによると"]
KNOWN = ["勉強", "食べる", "ゲーム"]


def section_text(header: str) -> str:
    # The text of one "=== NAME ===" section, up to the next header.
    start = PROMPT.index(f"=== {header} ===")
    following = PROMPT.find("\n=== ", start + 1)
    end = len(PROMPT) if following == -1 else following
    return PROMPT[start:end]


# ---------------------------------------------------------------------
# The packaged prompt file
# ---------------------------------------------------------------------


def test_prompt_version_is_v5() -> None:
    assert PROMPT_VERSION == "v5"


def test_prompt_file_is_not_empty() -> None:
    assert PROMPT.strip()


def test_prompt_starts_with_the_role_line() -> None:
    assert PROMPT.startswith(
        "You are a Japanese sentence generation assistant"
    )


def test_prompt_ends_with_one_newline() -> None:
    # The builder keeps this newline, which puts a blank line before
    # the grammar section.
    assert PROMPT.endswith("\n")
    assert not PROMPT.endswith("\n\n")


def test_prompt_has_no_byte_order_mark() -> None:
    assert not PROMPT.startswith("\ufeff")


@pytest.mark.parametrize(
    "header",
    [
        "VOCABULARY AND GRAMMAR SCOPE — READ THIS FIRST",
        "TARGET EXPRESSION",
        "OUTPUT FORMAT",
        "SENTENCE REQUIREMENTS",
        "LANGUAGE",
        "HIGHLIGHT FORMAT",
    ],
)
def test_prompt_has_each_section(header: str) -> None:
    assert f"=== {header} ===" in PROMPT


def test_sections_come_in_order() -> None:
    headers = re.findall(r"^=== (.+) ===$", PROMPT, flags=re.MULTILINE)
    assert headers == [
        "VOCABULARY AND GRAMMAR SCOPE — READ THIS FIRST",
        "TARGET EXPRESSION",
        "OUTPUT FORMAT",
        "SENTENCE REQUIREMENTS",
        "LANGUAGE",
        "HIGHLIGHT FORMAT",
    ]


def test_scope_section_names_both_lists() -> None:
    scope = section_text("VOCABULARY AND GRAMMAR SCOPE — READ THIS FIRST")
    assert '"Known words" (words separated by 、)' in scope
    assert '"Grammar list (closed)" (one grammar point per line)' in scope


def test_katakana_line_is_in_the_scope_section_before_grammar() -> None:
    # The line is the second bullet of the scope section, right after
    # the Known words bullet, and the built prompt has it before the
    # appended grammar section.
    built = build_system_prompt(GRAMMAR, KNOWN)
    scope_start = built.index(
        "=== VOCABULARY AND GRAMMAR SCOPE — READ THIS FIRST ==="
    )
    scope_end = built.index("=== TARGET EXPRESSION ===")
    line_start = built.index(KATAKANA_LINE)
    assert scope_start < line_start < scope_end
    assert line_start < built.index(GRAMMAR_HEADER)
    assert built.count(KATAKANA_LINE) == 1
    bullets = [
        line
        for line in section_text(
            "VOCABULARY AND GRAMMAR SCOPE — READ THIS FIRST"
        ).splitlines()
        if line.startswith("- ")
    ]
    assert bullets[0].startswith("- Use only words from the Known words")
    assert bullets[1] == KATAKANA_LINE


def test_list_names_in_the_prompt_match_the_built_headers() -> None:
    # The prompt names the sections the builder appends.
    assert GRAMMAR_HEADER.removesuffix(":") in PROMPT
    assert KNOWN_WORDS_HEADER.removesuffix(":") in PROMPT


def test_target_section_has_the_one_sense_meaning_line() -> None:
    assert MEANING_LINE in section_text("TARGET EXPRESSION")


def test_prompt_has_no_several_senses_line() -> None:
    # The v3 line described input the app never sends (6.13).
    assert "first listed sense" not in PROMPT
    assert "most common first" not in PROMPT


def test_target_section_has_the_attaching_word_rule() -> None:
    assert "同士, 的, 側" in section_text("TARGET EXPRESSION")


def test_output_format_asks_for_strict_json() -> None:
    output = section_text("OUTPUT FORMAT")
    assert "Strict JSON only" in output
    assert '{"japanese": "...", "english": "..."}' in output


def test_highlight_format_uses_the_type_0_color() -> None:
    highlight = section_text("HIGHLIGHT FORMAT")
    expected = f'<span style="color: {TYPE_0_COLOR};"><b>expr</b></span>'
    assert expected in highlight


def test_type_0_color_is_the_only_color() -> None:
    colors = re.findall(r"rgb\([^)]*\)", PROMPT)
    assert colors
    assert set(colors) == {TYPE_0_COLOR}


def test_no_other_color_notation() -> None:
    assert not re.search(r"#[0-9A-Fa-f]{6}\b", PROMPT)
    assert "hsl(" not in PROMPT


def test_no_pitch_formatting_number() -> None:
    assert "Pitch Formatting Number" not in PROMPT
    assert "pitch formatting" not in PROMPT.lower()


def test_no_jlpt_line() -> None:
    assert "JLPT" not in PROMPT.upper()


# ---------------------------------------------------------------------
# build_system_prompt
# ---------------------------------------------------------------------


def test_built_prompt_is_the_exact_assembly() -> None:
    built = build_system_prompt(GRAMMAR, KNOWN)
    expected = (
        PROMPT
        + "\n"
        + "Grammar list (closed):\n"
        + "～てから (after doing)\nParticles: を、で、に、へ\nNによると"
        + "\n"
        + "Known words:\n"
        + "勉強、食べる、ゲーム"
    )
    assert built == expected


def test_built_prompt_starts_with_the_file_text() -> None:
    assert build_system_prompt(GRAMMAR, KNOWN).startswith(PROMPT)


def test_blank_line_before_the_grammar_section() -> None:
    # The file's own newline plus the joining newline.
    built = build_system_prompt(GRAMMAR, KNOWN)
    assert "</span>.\n\nGrammar list (closed):\n～てから" in built


def test_grammar_section_comes_before_known_words() -> None:
    built = build_system_prompt(GRAMMAR, KNOWN)
    tail = built[len(PROMPT) :]
    assert tail.index("Grammar list (closed):") < tail.index("Known words:")


def test_known_words_section_ends_the_prompt() -> None:
    built = build_system_prompt(GRAMMAR, KNOWN)
    assert built.endswith("\nKnown words:\n勉強、食べる、ゲーム")


def test_grammar_points_keep_their_order() -> None:
    points = ["Nによると", "～なら", "Particles: を"]
    built = build_system_prompt(points, KNOWN)
    expected = "Grammar list (closed):\nNによると\n～なら\nParticles: を\n"
    assert expected in built


def test_known_words_keep_their_order() -> None:
    words = ["ゲーム", "食べる", "勉強"]
    built = build_system_prompt(GRAMMAR, words)
    assert built.endswith("Known words:\nゲーム、食べる、勉強")


def test_japanese_text_comes_through_unchanged() -> None:
    # Full-width forms, the wave dash, katakana and a long vowel mark
    # are not normalized.
    points = ["～とおり（に）／Nどおり（に）", "「気」を使った表現"]
    words = ["ｶﾀｶﾅ", "コーヒー", "々", "〆切"]
    built = build_system_prompt(points, words)
    assert "～とおり（に）／Nどおり（に）\n「気」を使った表現\n" in built
    assert built.endswith("ｶﾀｶﾅ、コーヒー、々、〆切")


def test_grammar_point_with_a_comma_is_not_split() -> None:
    # The grammar section is line based, so 、 inside a point is text.
    built = build_system_prompt(["Particles: を、で"], ["勉強"])
    assert "Grammar list (closed):\nParticles: を、で\nKnown words:" in built


def test_one_grammar_point_and_one_known_word() -> None:
    built = build_system_prompt(["～なら"], ["勉強"])
    assert built == (
        PROMPT + "\nGrammar list (closed):\n～なら\nKnown words:\n勉強"
    )


def test_empty_lists_keep_both_headers() -> None:
    built = build_system_prompt([], [])
    assert built == PROMPT + "\nGrammar list (closed):\n\nKnown words:\n"


def test_tuples_are_accepted() -> None:
    assert build_system_prompt(tuple(GRAMMAR), tuple(KNOWN)) == (
        build_system_prompt(GRAMMAR, KNOWN)
    )


def test_builder_does_not_change_its_lists() -> None:
    points = list(GRAMMAR)
    words = list(KNOWN)
    build_system_prompt(points, words)
    assert points == GRAMMAR
    assert words == KNOWN


def test_grammar_section_helper() -> None:
    assert grammar_section(["a", "b"]) == "Grammar list (closed):\na\nb"


def test_known_words_section_helper() -> None:
    assert known_words_section(["a", "b"]) == "Known words:\na、b"


def test_known_word_separator_is_the_ideographic_comma() -> None:
    assert KNOWN_WORD_SEPARATOR == "\u3001"


# ---------------------------------------------------------------------
# build_user_message
# ---------------------------------------------------------------------


def test_user_message_for_a_normal_word() -> None:
    assert build_user_message("勉強", "study") == (
        "Expression: 勉強; Meaning: study"
    )


def test_user_message_with_several_glosses() -> None:
    meaning = "to ascend; to go up; to climb"
    assert build_user_message("登る", meaning) == (
        "Expression: 登る; Meaning: to ascend; to go up; to climb"
    )


def test_user_message_for_a_kana_word() -> None:
    assert build_user_message("おいしい", "delicious; tasty") == (
        "Expression: おいしい; Meaning: delicious; tasty"
    )


def test_user_message_has_no_pitch_number() -> None:
    message = build_user_message("勉強", "study")
    assert "Pitch" not in message
    assert not re.search(r"\d", message)


def test_user_message_keeps_the_text_as_given() -> None:
    # No trimming or escaping: the caller passes field text.
    message = build_user_message("友好的", "friendly (relations)")
    assert message == "Expression: 友好的; Meaning: friendly (relations)"
