"""Tests for the part-of-speech labels of the Notes field (5.1).

labels_for_senses takes the chosen senses and returns their Japanese
labels joined by ／ (U+FF0F). Made-up Sense objects cover the rules;
the pinned extract supplies real senses of 登る, 昇る, 上る and 開く:

1352570 上る, 登る, 昇る (のぼる): every sense is v5r, vi.
1352290 上がる, 上る (あがる): senses 1-19 v5r, vi; 20 v5r, vt;
    24 suf, v5r; 26 exp.
1202440 開く (ひらく): senses 1-4 v5k, vi, vt; 5-13 v5k, vt;
    14-16 v5k, vi.
1586270 開く, 空く, 明く (あく): sense 1 v5k, vi; sense 8 v5k, vt.
"""

import pytest

from jido.cards.notes import (
    LABEL_SEPARATOR,
    PART_OF_SPEECH_LABELS,
    labels_for_senses,
)
from jido.lookup.jmdict import Dictionary, Sense

NOBORU_ID = "1352570"
AGARU_ID = "1352290"
HIRAKU_ID = "1202440"
AKU_ID = "1586270"

# The twelve label texts of the reference, in its order.
REFERENCE_LABELS = (
    "する動詞",
    "一段動詞",
    "五段動詞",
    "他動詞",
    "自動詞",
    "な形容詞",
    "い形容詞",
    "副詞",
    "助数詞",
    "接頭語",
    "接尾語",
    "表現",
)


def made_up_sense(*codes: str, number: int = 1) -> Sense:
    return Sense(
        number=number,
        part_of_speech=codes,
        applies_to_kanji=("*",),
        applies_to_kana=("*",),
        misc=(),
        glosses=("made-up gloss",),
    )


def extract_senses(
    dictionary: Dictionary, entry_id: str, *numbers: int
) -> list[Sense]:
    # The senses with these 1-based numbers, in the order given.
    senses = {
        sense.number: sense for sense in dictionary.entry(entry_id).senses
    }
    return [senses[number] for number in numbers]


# ---------------------------------------------------------------------
# The examples in the design
# ---------------------------------------------------------------------


def test_ichidan_transitive_example_of_5_1() -> None:
    sense = made_up_sense("v1", "vt")
    assert labels_for_senses([sense]) == "一段動詞／他動詞"


def test_godan_intransitive_example_of_4_4() -> None:
    sense = made_up_sense("v5r", "vi")
    assert labels_for_senses([sense]) == "五段動詞／自動詞"


# ---------------------------------------------------------------------
# Repeated labels
# ---------------------------------------------------------------------


def test_two_senses_with_the_same_codes_give_each_label_once() -> None:
    senses = [made_up_sense("v5r", "vi"), made_up_sense("v5r", "vi")]
    assert labels_for_senses(senses) == "五段動詞／自動詞"


def test_two_senses_with_one_label_from_different_codes() -> None:
    # v5k and v5r are different codes with one label.
    senses = [made_up_sense("v5k"), made_up_sense("v5r")]
    assert labels_for_senses(senses) == "五段動詞"


def test_two_codes_with_one_label_in_one_sense_give_it_once() -> None:
    assert labels_for_senses([made_up_sense("v5r", "v5r-i")]) == "五段動詞"


def test_repeated_code_in_one_sense_gives_its_label_once() -> None:
    assert labels_for_senses([made_up_sense("vt", "vt")]) == "他動詞"


def test_repeated_label_keeps_its_first_place() -> None:
    # 自動詞 comes first in sense 1; its repeat in sense 2 does not
    # move it behind 他動詞.
    senses = [made_up_sense("vi", "v5r"), made_up_sense("vt", "vi")]
    assert labels_for_senses(senses) == "自動詞／五段動詞／他動詞"


# ---------------------------------------------------------------------
# Order
# ---------------------------------------------------------------------


def test_order_follows_the_codes_inside_a_sense() -> None:
    assert labels_for_senses([made_up_sense("vt", "v1")]) == "他動詞／一段動詞"


def test_order_follows_the_senses() -> None:
    senses = [made_up_sense("exp"), made_up_sense("v5r", "vi")]
    assert labels_for_senses(senses) == "表現／五段動詞／自動詞"


def test_reversed_senses_give_reversed_order() -> None:
    senses = [made_up_sense("v5r", "vi"), made_up_sense("exp")]
    assert labels_for_senses(senses) == "五段動詞／自動詞／表現"


def test_order_is_not_the_order_of_the_table() -> None:
    # The reference wrote its labels in its table's order, where
    # する動詞 comes before 表現; here the order of the codes decides.
    senses = [made_up_sense("exp"), made_up_sense("n", "vs")]
    assert labels_for_senses(senses) == "表現／する動詞"


# ---------------------------------------------------------------------
# Codes without a label
# ---------------------------------------------------------------------


def test_code_without_a_label_is_dropped() -> None:
    # n (noun) has no label; vs keeps its place.
    assert labels_for_senses([made_up_sense("n", "vs", "vi")]) == (
        "する動詞／自動詞"
    )


def test_dropped_codes_between_labeled_ones() -> None:
    sense = made_up_sense("adj-no", "adj-na", "n", "adv")
    assert labels_for_senses([sense]) == "な形容詞／副詞"


def test_only_codes_without_a_label_give_an_empty_string() -> None:
    assert labels_for_senses([made_up_sense("n", "adj-no")]) == ""


def test_several_senses_without_labels_give_an_empty_string() -> None:
    senses = [made_up_sense("n"), made_up_sense("int"), made_up_sense("suf")]
    assert labels_for_senses(senses) == ""


def test_sense_without_labels_next_to_one_with_labels() -> None:
    senses = [made_up_sense("n"), made_up_sense("ctr")]
    assert labels_for_senses(senses) == "助数詞"


def test_unknown_code_is_dropped() -> None:
    # A code not in JMdict at all, such as a later addition.
    assert labels_for_senses([made_up_sense("v9z", "vi")]) == "自動詞"


def test_code_case_matters() -> None:
    # JMdict codes are lower case; "VT" is not "vt".
    assert labels_for_senses([made_up_sense("VT")]) == ""


# ---------------------------------------------------------------------
# No senses
# ---------------------------------------------------------------------


def test_empty_list_gives_an_empty_string() -> None:
    assert labels_for_senses([]) == ""


def test_empty_tuple_gives_an_empty_string() -> None:
    assert labels_for_senses(()) == ""


def test_senses_may_come_from_a_generator() -> None:
    senses = (made_up_sense(code) for code in ("v1", "vi"))
    assert labels_for_senses(senses) == "一段動詞／自動詞"


# ---------------------------------------------------------------------
# The separator
# ---------------------------------------------------------------------


def test_separator_is_fullwidth_solidus() -> None:
    assert LABEL_SEPARATOR == "／"
    assert LABEL_SEPARATOR != "/"


def test_result_uses_the_fullwidth_solidus() -> None:
    result = labels_for_senses([made_up_sense("v1", "vt")])
    assert result.split("／") == ["一段動詞", "他動詞"]
    assert "/" not in result
    assert " " not in result


def test_one_label_has_no_separator() -> None:
    assert labels_for_senses([made_up_sense("adj-i")]) == "い形容詞"


# ---------------------------------------------------------------------
# The table
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("code", "label"),
    [
        ("vs", "する動詞"),
        ("v1", "一段動詞"),
        ("v5aru", "五段動詞"),
        ("v5b", "五段動詞"),
        ("v5g", "五段動詞"),
        ("v5k", "五段動詞"),
        ("v5k-s", "五段動詞"),
        ("v5m", "五段動詞"),
        ("v5n", "五段動詞"),
        ("v5r", "五段動詞"),
        ("v5r-i", "五段動詞"),
        ("v5s", "五段動詞"),
        ("v5t", "五段動詞"),
        ("v5u", "五段動詞"),
        ("v5u-s", "五段動詞"),
        ("v5uru", "五段動詞"),
        ("vt", "他動詞"),
        ("vi", "自動詞"),
        ("adj-na", "な形容詞"),
        ("adj-i", "い形容詞"),
        ("adv", "副詞"),
        ("ctr", "助数詞"),
        ("pref", "接頭語"),
        ("n-suf", "接尾語"),
        ("exp", "表現"),
    ],
)
def test_each_code_gives_its_label(code: str, label: str) -> None:
    assert PART_OF_SPEECH_LABELS[code] == label
    assert labels_for_senses([made_up_sense(code)]) == label


def test_table_has_twenty_five_codes() -> None:
    assert len(PART_OF_SPEECH_LABELS) == 25


def test_table_uses_exactly_the_reference_labels() -> None:
    assert set(PART_OF_SPEECH_LABELS.values()) == set(REFERENCE_LABELS)


@pytest.mark.parametrize(
    "code",
    [
        # Close relatives of labeled codes that the reference's
        # Jisho wording did not match.
        "vs-i",
        "vs-s",
        "vs-c",
        "v1-s",
        "vz",
        "adj-ix",
        "adj-nari",
        "adv-to",
        "n-pref",
        "suf",
        # Common codes the reference never labeled.
        "n",
        "adj-no",
        "int",
        "pn",
    ],
)
def test_codes_the_reference_did_not_label(code: str) -> None:
    assert code not in PART_OF_SPEECH_LABELS
    assert labels_for_senses([made_up_sense(code)]) == ""


def test_table_codes_are_jmdict_codes(jmdict_extract: Dictionary) -> None:
    # Guards against a typo in a code: each is in the tags table.
    unknown = set(PART_OF_SPEECH_LABELS) - set(jmdict_extract.tags)
    assert unknown == set()


def test_every_godan_code_has_the_godan_label(
    jmdict_extract: Dictionary,
) -> None:
    # The reference labeled every wording that starts with "Godan
    # verb"; the JMdict descriptions start the same way.
    godan_codes = {
        code
        for code, description in jmdict_extract.tags.items()
        if description.startswith("Godan verb")
    }
    assert len(godan_codes) == 14
    for code in godan_codes:
        assert PART_OF_SPEECH_LABELS[code] == "五段動詞"


def test_table_cannot_be_changed() -> None:
    with pytest.raises(TypeError):
        PART_OF_SPEECH_LABELS["n"] = "名詞"  # type: ignore[index]


# ---------------------------------------------------------------------
# Senses from the pinned extract
# ---------------------------------------------------------------------


@pytest.mark.parametrize("written_form", ["登る", "昇る", "上る"])
def test_noboru_sense_1(jmdict_extract: Dictionary, written_form: str) -> None:
    # One entry carries all three written forms.
    entry = jmdict_extract.entry(NOBORU_ID)
    assert written_form in [form.text for form in entry.kanji]
    senses = extract_senses(jmdict_extract, NOBORU_ID, 1)
    assert labels_for_senses(senses) == "五段動詞／自動詞"


def test_noboru_all_senses_give_two_labels(
    jmdict_extract: Dictionary,
) -> None:
    senses = jmdict_extract.entry(NOBORU_ID).senses
    assert len(senses) == 8
    assert labels_for_senses(senses) == "五段動詞／自動詞"


def test_agaru_intransitive_sense(jmdict_extract: Dictionary) -> None:
    senses = extract_senses(jmdict_extract, AGARU_ID, 1)
    assert labels_for_senses(senses) == "五段動詞／自動詞"


def test_agaru_transitive_sense(jmdict_extract: Dictionary) -> None:
    # Sense 20, "to eat; to drink", is the one transitive sense.
    senses = extract_senses(jmdict_extract, AGARU_ID, 20)
    assert labels_for_senses(senses) == "五段動詞／他動詞"


def test_agaru_intransitive_and_transitive_senses(
    jmdict_extract: Dictionary,
) -> None:
    senses = extract_senses(jmdict_extract, AGARU_ID, 1, 20)
    assert labels_for_senses(senses) == "五段動詞／自動詞／他動詞"


def test_agaru_suffix_sense_drops_suf(jmdict_extract: Dictionary) -> None:
    # Sense 24 is suf, v5r; suf has no label.
    senses = extract_senses(jmdict_extract, AGARU_ID, 24)
    assert labels_for_senses(senses) == "五段動詞"


def test_agaru_expression_sense(jmdict_extract: Dictionary) -> None:
    senses = extract_senses(jmdict_extract, AGARU_ID, 26)
    assert labels_for_senses(senses) == "表現"


def test_agaru_expression_sense_first(jmdict_extract: Dictionary) -> None:
    senses = extract_senses(jmdict_extract, AGARU_ID, 26, 1)
    assert labels_for_senses(senses) == "表現／五段動詞／自動詞"


def test_hiraku_sense_1(jmdict_extract: Dictionary) -> None:
    # v5k, vi, vt: the dictionary lists vi before vt.
    senses = extract_senses(jmdict_extract, HIRAKU_ID, 1)
    assert labels_for_senses(senses) == "五段動詞／自動詞／他動詞"


def test_hiraku_transitive_sense(jmdict_extract: Dictionary) -> None:
    senses = extract_senses(jmdict_extract, HIRAKU_ID, 5)
    assert labels_for_senses(senses) == "五段動詞／他動詞"


def test_hiraku_transitive_sense_first(jmdict_extract: Dictionary) -> None:
    # 他動詞 from sense 5 stays ahead of 自動詞 from sense 1.
    senses = extract_senses(jmdict_extract, HIRAKU_ID, 5, 1)
    assert labels_for_senses(senses) == "五段動詞／他動詞／自動詞"


def test_hiraku_intransitive_sense(jmdict_extract: Dictionary) -> None:
    senses = extract_senses(jmdict_extract, HIRAKU_ID, 14)
    assert labels_for_senses(senses) == "五段動詞／自動詞"


def test_aku_intransitive_sense(jmdict_extract: Dictionary) -> None:
    senses = extract_senses(jmdict_extract, AKU_ID, 1)
    assert labels_for_senses(senses) == "五段動詞／自動詞"


def test_aku_transitive_sense(jmdict_extract: Dictionary) -> None:
    senses = extract_senses(jmdict_extract, AKU_ID, 8)
    assert labels_for_senses(senses) == "五段動詞／他動詞"
