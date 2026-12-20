"""Tests for the audio file names and the sentence cleaning (8).

The names must equal the reference's names, so the existing audio
files on Devonte's cards stay valid. The known-answer digests were
computed once with hashlib, outside the tests:

    hashlib.sha1("食べる_たべる".encode("utf-8")).hexdigest()
    hashlib.sha1("晩ご飯を食べたいです。".encode("utf-8")).hexdigest()
"""

import re

from jido.audio.names import (
    AUDIO_NAME_PREFIX,
    AUDIO_NAME_SUFFIX,
    clean_sentence,
    expression_audio_name,
    sentence_audio_name,
)

# The full shape of a name: prefix, 40 lowercase hex characters
# (a SHA-1 digest), suffix.
NAME_SHAPE = re.compile(r"jido-[0-9a-f]{40}\.mp3")
HEX_LENGTH = 40

# Computed once with hashlib, outside the tests (module docstring).
TABERU_DIGEST = "87d16b72403f84231857cef8dc663ce088c35912"
SENTENCE_DIGEST = "f89dc46f6e287746d719ec3ddd2acfd2f747d1f8"

SPAN_OPEN = '<span style="color: rgb(177, 156, 217);">'
NO_BREAK_SPACE = "\u00a0"


def hex_part(name: str) -> str:
    return name.removeprefix(AUDIO_NAME_PREFIX).removesuffix(AUDIO_NAME_SUFFIX)


# expression_audio_name


def test_expression_name_starts_with_prefix() -> None:
    assert expression_audio_name("食べる", "たべる").startswith("jido-")


def test_expression_name_ends_with_suffix() -> None:
    assert expression_audio_name("食べる", "たべる").endswith(".mp3")


def test_expression_name_hex_part_is_40_lowercase_hex() -> None:
    hex_text = hex_part(expression_audio_name("食べる", "たべる"))
    assert len(hex_text) == HEX_LENGTH
    assert re.fullmatch(r"[0-9a-f]+", hex_text)


def test_expression_name_has_full_shape() -> None:
    assert NAME_SHAPE.fullmatch(expression_audio_name("食べる", "たべる"))


def test_expression_name_is_stable_for_same_input() -> None:
    first = expression_audio_name("食べる", "たべる")
    second = expression_audio_name("食べる", "たべる")
    assert first == second


def test_expression_name_changes_with_reading() -> None:
    assert expression_audio_name("札", "ふだ") != expression_audio_name(
        "札", "さつ"
    )


def test_expression_name_changes_with_expression() -> None:
    assert expression_audio_name("雨", "あめ") != expression_audio_name(
        "飴", "あめ"
    )


def test_expression_name_known_answer() -> None:
    assert (
        expression_audio_name("食べる", "たべる")
        == f"jido-{TABERU_DIGEST}.mp3"
    )


def test_expression_name_accepts_japanese_text() -> None:
    name = expression_audio_name("日本語：単語", "にほんご：たんご")
    assert NAME_SHAPE.fullmatch(name)


def test_expression_name_accepts_empty_reading() -> None:
    name = expression_audio_name("食べる", "")
    assert NAME_SHAPE.fullmatch(name)
    assert name != expression_audio_name("食べる", "たべる")


def test_expression_name_is_not_trimmed() -> None:
    # The raw Expression is hashed: a space makes a different key.
    assert expression_audio_name(" 食べる", "たべる") != (
        expression_audio_name("食べる", "たべる")
    )


def test_expression_name_is_not_escaped() -> None:
    # The key uses the raw text, not the HTML-escaped field text.
    assert expression_audio_name("A&B", "えーあんどびー") != (
        expression_audio_name("A&amp;B", "えーあんどびー")
    )


# clean_sentence


def test_clean_removes_span_with_style_and_closing_tag() -> None:
    sentence = f"晩ご飯を{SPAN_OPEN}食べたい</span>です。"
    assert clean_sentence(sentence) == "晩ご飯を食べたいです。"


def test_clean_removes_several_tags() -> None:
    sentence = f"晩ご飯を{SPAN_OPEN}<b>食べたい</b></span>です。<br>"
    assert clean_sentence(sentence) == "晩ご飯を食べたいです。"


def test_clean_leaves_sentence_without_tags_unchanged() -> None:
    assert clean_sentence("晩ご飯を食べたいです。") == "晩ご飯を食べたいです。"


def test_clean_empty_string_gives_empty_string() -> None:
    assert clean_sentence("") == ""


def test_clean_keeps_lone_less_than() -> None:
    assert clean_sentence("3 < 5です。") == "3 < 5です。"


def test_clean_keeps_lone_greater_than() -> None:
    assert clean_sentence("5 > 3です。") == "5 > 3です。"


def test_clean_keeps_tag_with_newline() -> None:
    # The pattern has no DOTALL flag, so "." stops at a newline.
    sentence = "晩ご飯を<span\nstyle='x'>食べたい"
    assert clean_sentence(sentence) == sentence


def test_clean_keeps_spaces_around_tags() -> None:
    sentence = f" 晩ご飯を {SPAN_OPEN}食べたい</span> です。 "
    assert clean_sentence(sentence) == " 晩ご飯を 食べたい です。 "


def test_clean_unescapes_ampersand() -> None:
    assert clean_sentence("A&amp;Bです。") == "A&Bです。"


def test_clean_unescapes_less_and_greater_than() -> None:
    assert clean_sentence("3 &lt; 5 &gt; 1") == "3 < 5 > 1"


def test_clean_removes_tags_before_unescaping() -> None:
    # The escaped <b> is not a tag when the tags are removed, so it
    # stays as the plain characters after unescaping.
    assert clean_sentence("&lt;b&gt;text") == "<b>text"


def test_clean_unescapes_numeric_entity() -> None:
    assert clean_sentence("&#12354;です。") == "あです。"


def test_clean_turns_nbsp_into_no_break_space() -> None:
    cleaned = clean_sentence("晩ご飯を&nbsp;食べたい")
    assert cleaned == f"晩ご飯を{NO_BREAK_SPACE}食べたい"
    assert " " not in cleaned


# sentence_audio_name


def test_sentence_name_starts_with_prefix() -> None:
    assert sentence_audio_name("晩ご飯を食べたいです。").startswith("jido-")


def test_sentence_name_ends_with_suffix() -> None:
    assert sentence_audio_name("晩ご飯を食べたいです。").endswith(".mp3")


def test_sentence_name_hex_part_is_40_lowercase_hex() -> None:
    hex_text = hex_part(sentence_audio_name("晩ご飯を食べたいです。"))
    assert len(hex_text) == HEX_LENGTH
    assert re.fullmatch(r"[0-9a-f]+", hex_text)


def test_sentence_name_is_stable_for_same_input() -> None:
    first = sentence_audio_name("晩ご飯を食べたいです。")
    second = sentence_audio_name("晩ご飯を食べたいです。")
    assert first == second


def test_sentence_name_changes_with_text() -> None:
    assert sentence_audio_name("晩ご飯を食べたいです。") != (
        sentence_audio_name("朝ご飯を食べたいです。")
    )


def test_sentence_name_known_answer() -> None:
    assert (
        sentence_audio_name("晩ご飯を食べたいです。")
        == f"jido-{SENTENCE_DIGEST}.mp3"
    )


def test_sentence_name_accepts_empty_text() -> None:
    assert NAME_SHAPE.fullmatch(sentence_audio_name(""))


def test_sentence_name_ignores_differences_inside_tags() -> None:
    purple = f"晩ご飯を{SPAN_OPEN}食べたい</span>です。"
    red = '晩ご飯を<span style="color: rgb(255, 0, 0);">食べたい</span>です。'
    assert sentence_audio_name(clean_sentence(purple)) == (
        sentence_audio_name(clean_sentence(red))
    )


def test_sentence_name_same_for_escaped_and_plain_ampersand() -> None:
    escaped = clean_sentence("A&amp;Bを食べたいです。")
    plain = clean_sentence("A&Bを食べたいです。")
    assert sentence_audio_name(escaped) == sentence_audio_name(plain)
