"""Tests for resolve_word() through the scripted front end (4.4).

The golden examples of design doc 14.1 are driven from a list of
answers, as the slice 1 done-when list asks. Words come from the
pinned extract, except the made-up 甲 file (tests/support/
made_up_jmdict), which gives an entry decision followed by a reading
decision for the back tests.
"""

from pathlib import Path

import pytest
from support.made_up_jmdict import build, entry, sense
from support.scripted_front_end import ScriptedFrontEnd, ScriptError
from support.stub_deck_mirror import EMPTY_DECK

from jido.lookup.index import LookupIndexes
from jido.resolution.decisions import (
    Choices,
    Decision,
    DecisionKind,
    Extra,
    ReadingOption,
    Resolved,
    ResolveResult,
)
from jido.resolution.driver import (
    Answer,
    AnswerAction,
    AnswerError,
    apply_answer,
    resolve_word,
)
from jido.resolution.resolver import InvalidChoicesError

ENTRY = DecisionKind.ENTRY
READING = DecisionKind.READING
SENSE = DecisionKind.SENSE
SENTENCE = DecisionKind.SENSE_FOR_SENTENCE

NOBORU_ID = 1352570
AGARU_ID = 1352290
HIRAKU_ID = 1202440
AKU_ID = 1586270
DOUSHI_ID = 1452400  # 同士, the second of 12 entries

KOU_ID = 9200001  # 甲: こう and かぶと
KINOE_ID = 9200002  # 甲: きのえ


@pytest.fixture
def indexes(jmdict_extract_indexes: LookupIndexes) -> LookupIndexes:
    return jmdict_extract_indexes


@pytest.fixture
def made_up(tmp_path: Path) -> LookupIndexes:
    return build(
        tmp_path,
        [
            entry(
                str(KOU_ID),
                ["甲"],
                ["こう", "かぶと"],
                [
                    sense(["shell", "carapace"]),
                    sense(["instep"], kana=["こう"]),
                    sense(["helmet"], kana=["かぶと"]),
                ],
                common=True,
            ),
            entry(
                str(KINOE_ID),
                ["甲"],
                ["きのえ"],
                [sense(["first sign of the calendar"])],
            ),
        ],
    )


def run(
    word: str, indexes: LookupIndexes, answers: list[Answer]
) -> tuple[ResolveResult, ScriptedFrontEnd]:
    """Resolve the word and check that every answer was used."""
    front_end = ScriptedFrontEnd(answers)
    result = resolve_word(word, indexes, front_end, EMPTY_DECK)
    assert front_end.unused == []
    return result, front_end


def kinds(front_end: ScriptedFrontEnd) -> list[DecisionKind]:
    return [decision.kind for decision in front_end.asked]


def resolved_of(result: ResolveResult) -> Resolved:
    assert result.resolved is not None, result
    return result.resolved


def choose(kind: DecisionKind, value: object) -> Answer:
    return Answer.choose(kind, value)  # type: ignore[arg-type]


# ---------------------------------------------------------------------
# Golden examples (design doc 14.1)
# ---------------------------------------------------------------------


def test_noboru_needs_no_prompt(indexes: LookupIndexes) -> None:
    result, front_end = run("登る", indexes, [])
    assert front_end.asked == []
    assert resolved_of(result).meaning == "to ascend; to go up; to climb"
    assert resolved_of(result).entry_id == NOBORU_ID


def test_shou_ru_senses_two_and_four(indexes: LookupIndexes) -> None:
    result, front_end = run("昇る", indexes, [choose(SENSE, (4,))])
    assert kinds(front_end) == [SENSE]
    assert front_end.asked[0].option_values() == [2, 4]
    assert resolved_of(result).meaning == "to be promoted"


def test_ue_ru_full_resolution(indexes: LookupIndexes) -> None:
    result, front_end = run(
        "上る",
        indexes,
        [choose(ENTRY, NOBORU_ID), choose(SENSE, (3,))],
    )
    assert kinds(front_end) == [ENTRY, SENSE]
    assert front_end.asked[0].option_values() == [NOBORU_ID, AGARU_ID]
    assert front_end.asked[1].option_values() == [1, 2, 3, 5, 6, 7, 8]
    assert resolved_of(result) == Resolved(
        user_input="上る",
        entry_id=NOBORU_ID,
        reading="のぼる",
        meaning="to go to (the capital)",
        sentence_meaning="to go to (the capital)",
        sense_numbers=(3,),
        own_meaning=False,
    )


def test_ue_ru_agaru_entry(indexes: LookupIndexes) -> None:
    result, front_end = run(
        "上る", indexes, [choose(ENTRY, AGARU_ID), choose(SENSE, (1,))]
    )
    # アガる is hidden, so the reading is automatic.
    assert kinds(front_end) == [ENTRY, SENSE]
    assert resolved_of(result).reading == "あがる"


def test_goraikou_needs_no_prompt(indexes: LookupIndexes) -> None:
    result, front_end = run("ご来光", indexes, [])
    assert front_end.asked == []
    assert resolved_of(result).reading == "ごらいこう"


@pytest.mark.parametrize(
    ("entry_id", "reading", "meaning"),
    [
        (HIRAKU_ID, "ひらく", "to open; to undo; to unseal; to unpack"),
        (AKU_ID, "あく", "to open (e.g. doors)"),
    ],
)
def test_hiraku_two_readings(
    indexes: LookupIndexes, entry_id: int, reading: str, meaning: str
) -> None:
    result, front_end = run(
        "開く", indexes, [choose(ENTRY, entry_id), choose(SENSE, (1,))]
    )
    assert kinds(front_end) == [ENTRY, SENSE]
    entry_readings = [
        option.readings  # type: ignore[union-attr]
        for option in front_end.asked[0].options
    ]
    assert entry_readings == [("ひらく",), ("あく",)]
    assert resolved_of(result).reading == reading
    assert resolved_of(result).meaning == meaning


def test_kyou_with_kyou(indexes: LookupIndexes) -> None:
    result, front_end = run("今日", indexes, [choose(READING, "きょう")])
    # Sense 2 applies only to こんにち, so one sense is left.
    assert kinds(front_end) == [READING]
    assert resolved_of(result).sense_numbers == (1,)
    assert resolved_of(result).meaning == "today; this day"


def test_ashita_with_ashita(indexes: LookupIndexes) -> None:
    result, front_end = run("明日", indexes, [choose(READING, "あした")])
    assert kinds(front_end) == [READING]
    assert front_end.asked[0].options == (
        ReadingOption("あした"),
        ReadingOption("あす"),
        ReadingOption("みょうにち"),
    )
    assert resolved_of(result).sense_numbers == (1,)
    assert resolved_of(result).meaning == "tomorrow"


def test_doushi_twelve_entries(indexes: LookupIndexes) -> None:
    result, front_end = run("どうし", indexes, [choose(ENTRY, DOUSHI_ID)])
    assert kinds(front_end) == [ENTRY]
    assert len(front_end.asked[0].options) == 12
    assert front_end.asked[0].option_values()[1] == DOUSHI_ID
    resolved = resolved_of(result)
    assert resolved.user_input == "どうし"
    assert resolved.reading == "どうし"
    assert resolved.entry_id == DOUSHI_ID


def test_benkyou_suru_gives_the_stem(indexes: LookupIndexes) -> None:
    result, front_end = run("勉強する", indexes, [choose(SENSE, (1,))])
    assert kinds(front_end) == [SENSE]
    assert resolved_of(result).user_input == "勉強"
    assert resolved_of(result).meaning == "study"


def test_no_match(indexes: LookupIndexes) -> None:
    result, front_end = run("世界文化遺産", indexes, [])
    assert front_end.asked == []
    assert result == ResolveResult.no_match("世界文化遺産")


# ---------------------------------------------------------------------
# Several senses
# ---------------------------------------------------------------------


def test_two_senses_ask_the_sentence_sense(indexes: LookupIndexes) -> None:
    result, front_end = run(
        "上る",
        indexes,
        [
            choose(ENTRY, NOBORU_ID),
            choose(SENSE, (1, 2)),
            choose(SENTENCE, 2),
        ],
    )
    assert kinds(front_end) == [ENTRY, SENSE, SENTENCE]
    assert front_end.asked[2].option_values() == [1, 2]
    resolved = resolved_of(result)
    # Glosses joined by "; ", senses by " / " (task 10).
    assert resolved.meaning == (
        "to ascend; to go up; to climb / "
        "to ascend (as a natural process, e.g. the Sun); to rise"
    )
    assert resolved.sentence_meaning == (
        "to ascend (as a natural process, e.g. the Sun); to rise"
    )
    assert resolved.sense_numbers == (1, 2)


def test_one_sense_asks_no_sentence_sense(indexes: LookupIndexes) -> None:
    result, front_end = run(
        "上る", indexes, [choose(ENTRY, NOBORU_ID), choose(SENSE, (2,))]
    )
    assert SENTENCE not in kinds(front_end)
    assert resolved_of(result).meaning == resolved_of(result).sentence_meaning


# ---------------------------------------------------------------------
# Own meaning and skip
# ---------------------------------------------------------------------


def test_own_meaning(indexes: LookupIndexes) -> None:
    result, front_end = run(
        "昇る", indexes, [Answer.own_meaning("to climb the ranks")]
    )
    assert kinds(front_end) == [SENSE]
    resolved = resolved_of(result)
    assert resolved.meaning == "to climb the ranks"
    assert resolved.sentence_meaning == "to climb the ranks"
    assert resolved.sense_numbers == ()
    assert resolved.own_meaning is True


@pytest.mark.parametrize(
    ("word", "answers", "stage"),
    [
        ("上る", [Answer.skip()], ENTRY),
        ("今日", [Answer.skip()], READING),
        ("昇る", [Answer.skip()], SENSE),
        ("昇る", [choose(SENSE, (2, 4)), Answer.skip()], SENTENCE),
        ("上る", [choose(ENTRY, NOBORU_ID), Answer.skip()], SENSE),
    ],
)
def test_skip_at_each_stage(
    indexes: LookupIndexes,
    word: str,
    answers: list[Answer],
    stage: DecisionKind,
) -> None:
    result, front_end = run(word, indexes, answers)
    assert result == ResolveResult.skipped(stage)
    assert kinds(front_end)[-1] is stage


def test_skip_at_the_reading_after_an_entry(made_up: LookupIndexes) -> None:
    result, _ = run("甲", made_up, [choose(ENTRY, KOU_ID), Answer.skip()])
    assert result == ResolveResult.skipped(READING)


# ---------------------------------------------------------------------
# Answers that do not fit
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("word", "answers", "message"),
    [
        ("上る", [choose(ENTRY, 1)], "not among the options"),
        ("今日", [choose(READING, "あした")], "not among the options"),
        ("昇る", [choose(SENSE, (1,))], "not among the options"),
        ("昇る", [choose(SENSE, (2, 3))], "not among the options"),
        (
            "昇る",
            [choose(SENSE, (2, 4)), choose(SENTENCE, 1)],
            "not among the options",
        ),
        ("上る", [choose(SENSE, (1,))], "the decision is 'entry'"),
        ("上る", [Answer.own_meaning("mine")], "'own_meaning' is not offered"),
        ("上る", [Answer.back()], "'back' is not offered"),
        ("昇る", [], "ran out"),
        ("上る", [choose(ENTRY, NOBORU_ID)], "ran out"),
    ],
)
def test_script_errors(
    indexes: LookupIndexes,
    word: str,
    answers: list[Answer],
    message: str,
) -> None:
    with pytest.raises(ScriptError, match=message):
        resolve_word(word, indexes, ScriptedFrontEnd(answers), EMPTY_DECK)


class TrustingFrontEnd:
    """Returns its answers without the scripted front end's checks."""

    def __init__(self, answers: list[Answer]) -> None:
        self.answers = list(answers)

    def answer(self, decision: Decision) -> Answer:
        return self.answers.pop(0)


def test_core_refuses_an_option_that_is_not_offered(
    indexes: LookupIndexes,
) -> None:
    # Without the front end's check, the resolver refuses the value.
    front_end = TrustingFrontEnd([choose(ENTRY, 1)])
    with pytest.raises(InvalidChoicesError, match="not among"):
        resolve_word("上る", indexes, front_end, EMPTY_DECK)


def test_core_refuses_an_extra_that_is_not_offered(
    indexes: LookupIndexes,
) -> None:
    front_end = TrustingFrontEnd([Answer.back()])
    with pytest.raises(AnswerError, match="does not offer 'back'"):
        resolve_word("上る", indexes, front_end, EMPTY_DECK)


# ---------------------------------------------------------------------
# Back
# ---------------------------------------------------------------------


def test_back_is_absent_without_a_user_choice(indexes: LookupIndexes) -> None:
    _, front_end = run("上る", indexes, [Answer.skip()])
    assert Extra.BACK not in front_end.asked[0].extras


def test_back_is_absent_when_earlier_choices_were_automatic(
    indexes: LookupIndexes,
) -> None:
    # 昇る: entry and reading are automatic, so the sense prompt is
    # the first one and offers no back.
    _, front_end = run("昇る", indexes, [Answer.skip()])
    assert Extra.BACK not in front_end.asked[0].extras


def test_back_returns_to_the_entry_prompt(indexes: LookupIndexes) -> None:
    result, front_end = run(
        "上る",
        indexes,
        [
            choose(ENTRY, NOBORU_ID),
            Answer.back(),
            choose(ENTRY, AGARU_ID),
            choose(SENSE, (8,)),
        ],
    )
    assert kinds(front_end) == [ENTRY, SENSE, ENTRY, SENSE]
    assert Extra.BACK in front_end.asked[1].extras
    assert Extra.BACK not in front_end.asked[2].extras
    assert resolved_of(result).entry_id == AGARU_ID
    assert resolved_of(result).meaning == "to be promoted; to advance"


def test_back_from_the_sentence_sense(indexes: LookupIndexes) -> None:
    result, front_end = run(
        "昇る",
        indexes,
        [
            choose(SENSE, (2, 4)),
            Answer.back(),
            choose(SENSE, (2,)),
        ],
    )
    # Back removes the senses, not an automatic reading or entry.
    assert kinds(front_end) == [SENSE, SENTENCE, SENSE]
    assert resolved_of(result).sense_numbers == (2,)


def test_entry_reading_back_back(made_up: LookupIndexes) -> None:
    result, front_end = run(
        "甲",
        made_up,
        [
            choose(ENTRY, KOU_ID),
            choose(READING, "こう"),
            Answer.back(),  # at the sense prompt: removes the reading
            Answer.back(),  # at the reading prompt: removes the entry
            choose(ENTRY, KINOE_ID),
        ],
    )
    assert kinds(front_end) == [ENTRY, READING, SENSE, READING, ENTRY]
    assert front_end.asked[3].option_values() == ["こう", "かぶと"]
    assert Extra.BACK not in front_end.asked[4].extras
    assert resolved_of(result).entry_id == KINOE_ID
    assert resolved_of(result).reading == "きのえ"


def test_back_after_own_meaning_prompt_and_a_new_choice(
    made_up: LookupIndexes,
) -> None:
    result, front_end = run(
        "甲",
        made_up,
        [
            choose(ENTRY, KOU_ID),
            choose(READING, "かぶと"),
            Answer.back(),
            choose(READING, "こう"),
            Answer.own_meaning("first in rank"),
        ],
    )
    assert kinds(front_end) == [ENTRY, READING, SENSE, READING, SENSE]
    assert front_end.asked[2].option_values() == [1, 3]
    assert front_end.asked[4].option_values() == [1, 2]
    resolved = resolved_of(result)
    assert resolved.reading == "こう"
    assert resolved.meaning == "first in rank"


# ---------------------------------------------------------------------
# apply_answer
# ---------------------------------------------------------------------


def sense_decision(extras: tuple[Extra, ...]) -> Decision:
    return Decision(kind=SENSE, options=(), allow_multiple=True, extras=extras)


ALL_SENSE_EXTRAS = (Extra.SKIP, Extra.OWN_MEANING, Extra.BACK)


def test_apply_choice_for_each_kind() -> None:
    choices = Choices()
    for kind, value, expected in [
        (ENTRY, 5, Choices(entry_id=5)),
        (READING, "よみ", Choices(reading="よみ")),
        (SENSE, (1, 2), Choices(senses=(1, 2))),
        (SENTENCE, 2, Choices(sentence_sense=2)),
    ]:
        decision = Decision(
            kind=kind, options=(), allow_multiple=False, extras=()
        )
        assert apply_answer(choices, decision, choose(kind, value)) == expected


def test_apply_skip_sets_the_marker() -> None:
    choices = Choices(reading="よみ")
    result = apply_answer(
        choices, sense_decision(ALL_SENSE_EXTRAS), Answer.skip()
    )
    assert result == Choices(reading="よみ", skipped_at=SENSE)


def test_apply_own_meaning() -> None:
    result = apply_answer(
        Choices(), sense_decision(ALL_SENSE_EXTRAS), Answer.own_meaning("x")
    )
    assert result == Choices(own_meaning="x")


def test_apply_back() -> None:
    choices = Choices(entry_id=1, reading="よみ")
    result = apply_answer(
        choices, sense_decision(ALL_SENSE_EXTRAS), Answer.back()
    )
    assert result == Choices(entry_id=1)


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        (Answer.skip(), "does not offer 'skip'"),
        (Answer.own_meaning("x"), "does not offer 'own_meaning'"),
        (Answer.back(), "does not offer 'back'"),
    ],
)
def test_apply_refuses_extras_not_offered(
    answer: Answer, message: str
) -> None:
    with pytest.raises(AnswerError, match=message):
        apply_answer(Choices(), sense_decision(()), answer)


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        (choose(READING, "よみ"), "'reading' answer was given"),
        (Answer(AnswerAction.CHOOSE), "None"),
        (choose(SENSE, 1), "tuple of numbers"),
        (choose(SENSE, ("1",)), "must be a number"),
        (choose(SENSE, (True,)), "must be a number"),
    ],
)
def test_apply_refuses_wrong_choices(answer: Answer, message: str) -> None:
    with pytest.raises(AnswerError, match=message):
        apply_answer(Choices(), sense_decision(ALL_SENSE_EXTRAS), answer)


@pytest.mark.parametrize(
    ("kind", "value", "message"),
    [
        (ENTRY, "1352570", "must be a number"),
        (ENTRY, True, "must be a number"),
        (READING, 1, "must be a text"),
        (SENTENCE, (2,), "must be a number"),
    ],
)
def test_apply_refuses_values_of_the_wrong_type(
    kind: DecisionKind, value: object, message: str
) -> None:
    decision = Decision(kind=kind, options=(), allow_multiple=False, extras=())
    with pytest.raises(AnswerError, match=message):
        apply_answer(Choices(), decision, choose(kind, value))


def test_answer_constructors() -> None:
    assert Answer.skip() == Answer(AnswerAction.SKIP)
    assert Answer.back() == Answer(AnswerAction.BACK)
    assert Answer.own_meaning("x") == Answer(
        AnswerAction.OWN_MEANING, text="x"
    )
    assert Answer.choose(READING, "よみ") == Answer(
        AnswerAction.CHOOSE, kind=READING, value="よみ"
    )
