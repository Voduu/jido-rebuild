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
    DuplicateChoice,
    DuplicateOption,
    EntryOption,
    Extra,
    ReadingOption,
    Resolved,
    ResolveResult,
    SenseOption,
)
from jido.resolution.driver import (
    Answer,
    AnswerAction,
    AnswerError,
    apply_answer,
    check_answer,
    resolve_word,
)
from jido.resolution.duplicates import RunCards
from jido.resolution.resolver import resolve

ENTRY = DecisionKind.ENTRY
READING = DecisionKind.READING
SENSE = DecisionKind.SENSE
DUPLICATE = DecisionKind.DUPLICATE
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
    "typed",
    [
        "  to climb the ranks ",
        "to climb the ranks\n",
        "\tto climb the ranks",
        "　to climb the ranks　",  # ideographic space
    ],
)
def test_own_meaning_is_stripped_everywhere(
    indexes: LookupIndexes, typed: str
) -> None:
    run_cards = RunCards()
    front_end = ScriptedFrontEnd([Answer.own_meaning(typed)])
    result = resolve_word("昇る", indexes, front_end, EMPTY_DECK, run_cards)
    resolved = resolved_of(result)
    assert resolved.meaning == "to climb the ranks"
    assert resolved.sentence_meaning == "to climb the ranks"
    assert [note.meaning for note in run_cards.notes] == ["to climb the ranks"]


def test_own_meaning_keeps_inner_spaces(indexes: LookupIndexes) -> None:
    result, _ = run("昇る", indexes, [Answer.own_meaning(" to  climb up ")])
    assert resolved_of(result).meaning == "to  climb up"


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
        ("上る", [Answer.continue_anyway()], "'continue' is not offered"),
        ("昇る", [choose(SENSE, ())], "no sense number"),
        ("昇る", [choose(SENSE, (2, 2))], "repeat"),
        ("昇る", [Answer.own_meaning("   ")], "blank"),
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


def test_scripted_rejected_raises_with_the_reason() -> None:
    # An invalid scripted answer is a bug in the test, so the
    # scripted front end never answers again after a rejection.
    with pytest.raises(ScriptError, match="sense 9 is not offered"):
        ScriptedFrontEnd([]).rejected("sense 9 is not offered")


# ---------------------------------------------------------------------
# Re-asking after an invalid answer
# ---------------------------------------------------------------------


class RecordingFrontEnd:
    """Gives its answers unchecked and records every rejection."""

    def __init__(self, answers: list[Answer]) -> None:
        self.answers = list(answers)
        self.asked: list[Decision] = []
        self.reasons: list[str] = []

    def answer(self, decision: Decision) -> Answer:
        self.asked.append(decision)
        return self.answers.pop(0)

    def rejected(self, reason: str) -> None:
        self.reasons.append(reason)


def run_recording(
    word: str, indexes: LookupIndexes, answers: list[Answer]
) -> tuple[ResolveResult, RecordingFrontEnd]:
    """Resolve the word and check that every answer was used."""
    front_end = RecordingFrontEnd(answers)
    result = resolve_word(word, indexes, front_end, EMPTY_DECK)
    assert front_end.answers == []
    return result, front_end


def test_invalid_answer_is_rejected_and_asked_again(
    indexes: LookupIndexes,
) -> None:
    result, front_end = run_recording(
        "上る",
        indexes,
        [choose(ENTRY, 1), choose(ENTRY, NOBORU_ID), choose(SENSE, (3,))],
    )
    assert len(front_end.reasons) == 1
    assert "not among" in front_end.reasons[0]
    assert [decision.kind for decision in front_end.asked] == [
        ENTRY,
        ENTRY,
        SENSE,
    ]
    # The same decision is asked again, unchanged.
    assert front_end.asked[1] == front_end.asked[0]
    assert resolved_of(result).entry_id == NOBORU_ID


@pytest.mark.parametrize(
    ("invalid", "reason"),
    [
        (choose(ENTRY, 1), "not among"),
        (choose(ENTRY, True), "must be a number"),
        (choose(ENTRY, str(NOBORU_ID)), "must be a number"),
        (choose(SENSE, (1,)), "the decision is 'entry'"),
        (Answer.back(), "'back' is not offered"),
        (Answer.own_meaning("mine"), "'own_meaning' is not offered"),
        (Answer.continue_anyway(), "'continue' is not offered"),
    ],
)
def test_each_invalid_entry_answer_is_asked_again(
    indexes: LookupIndexes, invalid: Answer, reason: str
) -> None:
    result, front_end = run_recording(
        "上る", indexes, [invalid, Answer.skip()]
    )
    assert result == ResolveResult.skipped(ENTRY)
    assert len(front_end.reasons) == 1
    assert reason in front_end.reasons[0]


@pytest.mark.parametrize(
    ("invalid", "reason"),
    [
        (choose(SENSE, ()), "no sense number"),
        (choose(SENSE, (1,)), "not among"),
        (choose(SENSE, (2, 3)), "not among"),
        (choose(SENSE, (2, 2)), "repeat"),
        (choose(SENSE, 2), "tuple of numbers"),
        (choose(SENSE, (True,)), "must be a number"),
        (Answer.own_meaning(""), "blank"),
        (Answer.own_meaning("  \t\n"), "blank"),
        (Answer.continue_anyway(), "'continue' is not offered"),
    ],
)
def test_each_invalid_sense_answer_is_asked_again(
    indexes: LookupIndexes, invalid: Answer, reason: str
) -> None:
    result, front_end = run_recording(
        "昇る", indexes, [invalid, choose(SENSE, (2,))]
    )
    assert resolved_of(result).sense_numbers == (2,)
    assert [decision.kind for decision in front_end.asked] == [SENSE, SENSE]
    assert len(front_end.reasons) == 1
    assert reason in front_end.reasons[0]


def test_several_invalid_answers_in_a_row(indexes: LookupIndexes) -> None:
    result, front_end = run_recording(
        "昇る",
        indexes,
        [
            Answer.own_meaning("  "),
            choose(SENSE, ()),
            choose(SENSE, (9,)),
            Answer.own_meaning("  to rise  "),
        ],
    )
    assert len(front_end.reasons) == 3
    assert resolved_of(result).meaning == "to rise"


def test_invalid_sentence_sense_is_asked_again(
    indexes: LookupIndexes,
) -> None:
    result, front_end = run_recording(
        "昇る",
        indexes,
        [choose(SENSE, (2, 4)), choose(SENTENCE, 1), choose(SENTENCE, 4)],
    )
    assert [decision.kind for decision in front_end.asked] == [
        SENSE,
        SENTENCE,
        SENTENCE,
    ]
    assert len(front_end.reasons) == 1
    assert resolved_of(result).sense_numbers == (2, 4)


def test_valid_answers_are_never_rejected(indexes: LookupIndexes) -> None:
    _, front_end = run_recording(
        "上る", indexes, [choose(ENTRY, NOBORU_ID), choose(SENSE, (3,))]
    )
    assert front_end.reasons == []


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


def sense_options(*numbers: int) -> tuple[SenseOption, ...]:
    return tuple(
        SenseOption(number, (f"gloss {number}",)) for number in numbers
    )


def sense_decision(
    extras: tuple[Extra, ...], numbers: tuple[int, ...] = (1, 2, 3)
) -> Decision:
    return Decision(
        kind=SENSE,
        options=sense_options(*numbers),
        allow_multiple=True,
        extras=extras,
    )


def entry_decision(*entry_ids: int) -> Decision:
    options = tuple(
        EntryOption(entry_id, ("上",), ("よみ",), "gloss", common=True)
        for entry_id in entry_ids
    )
    return Decision(
        kind=ENTRY, options=options, allow_multiple=False, extras=(Extra.SKIP,)
    )


def reading_decision(*readings: str) -> Decision:
    options = tuple(ReadingOption(reading) for reading in readings)
    return Decision(
        kind=READING,
        options=options,
        allow_multiple=False,
        extras=(Extra.SKIP,),
    )


def sentence_decision(*numbers: int) -> Decision:
    return Decision(
        kind=SENTENCE,
        options=sense_options(*numbers),
        allow_multiple=False,
        extras=(Extra.SKIP, Extra.BACK),
    )


def duplicate_decision() -> Decision:
    option = DuplicateOption(
        note_id=507,
        expression="登る",
        reading="のぼる",
        meaning="to climb",
        this_run=False,
    )
    return Decision(
        kind=DUPLICATE,
        options=(option,),
        allow_multiple=False,
        extras=(Extra.SKIP, Extra.CONTINUE),
    )


ALL_SENSE_EXTRAS = (Extra.SKIP, Extra.OWN_MEANING, Extra.BACK)


def test_apply_choice_for_each_kind() -> None:
    choices = Choices()
    for decision, value, expected in [
        (entry_decision(5, 6), 5, Choices(entry_id=5)),
        (reading_decision("よみ", "かな"), "よみ", Choices(reading="よみ")),
        (sense_decision(()), (1, 2), Choices(senses=(1, 2))),
        (sentence_decision(1, 2), 2, Choices(sentence_sense=2)),
    ]:
        answer = choose(decision.kind, value)
        assert apply_answer(choices, decision, answer) == expected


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


@pytest.mark.parametrize(
    ("typed", "stored"),
    [
        ("  to nibble ", "to nibble"),
        ("to nibble\n", "to nibble"),
        ("\t to nibble", "to nibble"),
        ("to  nibble", "to  nibble"),  # inner spaces stay
        ("x", "x"),
    ],
)
def test_apply_own_meaning_strips_the_text(typed: str, stored: str) -> None:
    result = apply_answer(
        Choices(), sense_decision(ALL_SENSE_EXTRAS), Answer.own_meaning(typed)
    )
    assert result == Choices(own_meaning=stored)


def test_apply_continue() -> None:
    choices = Choices(senses=(1,))
    result = apply_answer(
        choices, duplicate_decision(), Answer.continue_anyway()
    )
    assert result == Choices(senses=(1,), duplicate=DuplicateChoice.CONTINUE)


def test_apply_back() -> None:
    choices = Choices(entry_id=1, reading="よみ")
    result = apply_answer(
        choices, sense_decision(ALL_SENSE_EXTRAS), Answer.back()
    )
    assert result == Choices(entry_id=1)


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        (Answer.skip(), "'skip' is not offered"),
        (Answer.own_meaning("x"), "'own_meaning' is not offered"),
        (Answer.back(), "'back' is not offered"),
        (Answer.continue_anyway(), "'continue' is not offered"),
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
        (choose(SENSE, ()), "no sense number"),
        (choose(SENSE, (4,)), "not among"),
        (choose(SENSE, (1, 1)), "repeat"),
        (Answer.own_meaning("   "), "blank"),
    ],
)
def test_apply_refuses_wrong_choices(answer: Answer, message: str) -> None:
    with pytest.raises(AnswerError, match=message):
        apply_answer(Choices(), sense_decision(ALL_SENSE_EXTRAS), answer)


@pytest.mark.parametrize(
    ("decision", "value", "message"),
    [
        (entry_decision(NOBORU_ID), str(NOBORU_ID), "must be a number"),
        (entry_decision(1), True, "must be a number"),
        (reading_decision("よみ"), 1, "must be a text"),
        (sentence_decision(1, 2), (2,), "must be a number"),
        (sentence_decision(0, 1), False, "must be a number"),
    ],
)
def test_apply_refuses_values_of_the_wrong_type(
    decision: Decision, value: object, message: str
) -> None:
    with pytest.raises(AnswerError, match=message):
        apply_answer(Choices(), decision, choose(decision.kind, value))


def test_answer_constructors() -> None:
    assert Answer.skip() == Answer(AnswerAction.SKIP)
    assert Answer.back() == Answer(AnswerAction.BACK)
    assert Answer.own_meaning("x") == Answer(
        AnswerAction.OWN_MEANING, text="x"
    )
    assert Answer.choose(READING, "よみ") == Answer(
        AnswerAction.CHOOSE, kind=READING, value="よみ"
    )


# ---------------------------------------------------------------------
# check_answer
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("decision", "answer"),
    [
        (entry_decision(5, 6), choose(ENTRY, 6)),
        (reading_decision("よみ", "かな"), choose(READING, "かな")),
        (sense_decision(()), choose(SENSE, (1,))),
        (sense_decision(()), choose(SENSE, (3, 1))),
        (sense_decision(()), choose(SENSE, (1, 2, 3))),
        (sentence_decision(2, 4), choose(SENTENCE, 4)),
        (sense_decision(ALL_SENSE_EXTRAS), Answer.skip()),
        (sense_decision(ALL_SENSE_EXTRAS), Answer.back()),
        (sense_decision(ALL_SENSE_EXTRAS), Answer.own_meaning("mine")),
        (sense_decision(ALL_SENSE_EXTRAS), Answer.own_meaning(" mine ")),
        (duplicate_decision(), Answer.continue_anyway()),
        (duplicate_decision(), Answer.skip()),
    ],
)
def test_check_answer_accepts_valid_answers(
    decision: Decision, answer: Answer
) -> None:
    assert check_answer(decision, answer) is None


@pytest.mark.parametrize(
    ("decision", "answer", "reason"),
    [
        # An empty sense choice.
        (sense_decision(()), choose(SENSE, ()), "no sense number"),
        # Values that were not offered.
        (sense_decision(()), choose(SENSE, (4,)), "sense 4 is not among"),
        (sense_decision(()), choose(SENSE, (1, 4)), "sense 4 is not among"),
        (sense_decision((), (2, 4)), choose(SENSE, (3,)), "not among"),
        (entry_decision(5, 6), choose(ENTRY, 7), "entry 7 is not among"),
        (
            reading_decision("よみ", "かな"),
            choose(READING, "カナ"),
            "reading 'カナ' is not among",
        ),
        (sentence_decision(2, 4), choose(SENTENCE, 3), "is not among"),
        # Repeated sense numbers.
        (sense_decision(()), choose(SENSE, (2, 2)), "repeat"),
        # Values of the wrong type. True equals 1, so it would
        # otherwise pass as option 1.
        (entry_decision(1, 2), choose(ENTRY, True), "must be a number"),
        (entry_decision(1, 2), choose(ENTRY, "1"), "must be a number"),
        (entry_decision(1, 2), choose(ENTRY, 1.0), "must be a number"),
        (entry_decision(1, 2), choose(ENTRY, None), "must be a number"),
        (reading_decision("よみ"), choose(READING, 1), "must be a text"),
        (sense_decision(()), choose(SENSE, 1), "tuple of numbers"),
        (sense_decision(()), choose(SENSE, [1]), "tuple of numbers"),
        (sense_decision(()), choose(SENSE, (True,)), "must be a number"),
        (sense_decision(()), choose(SENSE, ("1",)), "must be a number"),
        (sentence_decision(0, 1), choose(SENTENCE, False), "must be a number"),
        (sentence_decision(1, 2), choose(SENTENCE, (1,)), "must be a number"),
        # A choice for another kind, or at the duplicate decision.
        (entry_decision(5), choose(SENSE, (1,)), "the decision is 'entry'"),
        (entry_decision(5), Answer(AnswerAction.CHOOSE), "None"),
        (duplicate_decision(), choose(DUPLICATE, 507), "skip or continue"),
        # Blank or missing own meanings.
        (sense_decision(ALL_SENSE_EXTRAS), Answer.own_meaning(""), "blank"),
        (sense_decision(ALL_SENSE_EXTRAS), Answer.own_meaning(" "), "blank"),
        (
            sense_decision(ALL_SENSE_EXTRAS),
            Answer.own_meaning("\t\n\u3000"),
            "blank",
        ),
        (
            sense_decision(ALL_SENSE_EXTRAS),
            Answer(AnswerAction.OWN_MEANING),
            "must be a text",
        ),
        # Extras the decision does not offer.
        (
            entry_decision(5),
            Answer.own_meaning("mine"),
            "'own_meaning' is not offered at the 'entry' decision",
        ),
        (
            sense_decision((Extra.SKIP,)),
            Answer.own_meaning("mine"),
            "'own_meaning' is not offered",
        ),
        (
            sense_decision(ALL_SENSE_EXTRAS),
            Answer.continue_anyway(),
            "'continue' is not offered",
        ),
        (entry_decision(5), Answer.back(), "'back' is not offered"),
        (sense_decision(()), Answer.skip(), "'skip' is not offered"),
        # Continue at a decision that is not the duplicate decision,
        # even when a hand-built decision lists it.
        (
            sense_decision((Extra.CONTINUE,)),
            Answer.continue_anyway(),
            "only at the 'duplicate' decision",
        ),
    ],
)
def test_check_answer_gives_a_reason(
    decision: Decision, answer: Answer, reason: str
) -> None:
    found = check_answer(decision, answer)
    assert found is not None
    assert reason in found


def test_check_answer_refuses_back_without_a_user_choice(
    indexes: LookupIndexes,
) -> None:
    # The resolver offers back only once the choices hold a user
    # choice, so check_answer refuses back at the first prompt.
    first = resolve("上る", Choices(), indexes, EMPTY_DECK).decision
    assert first is not None
    assert check_answer(first, Answer.back()) == (
        "'back' is not offered at the 'entry' decision"
    )
    later = resolve(
        "上る", Choices(entry_id=NOBORU_ID), indexes, EMPTY_DECK
    ).decision
    assert later is not None
    assert check_answer(later, Answer.back()) is None


def test_check_answer_does_not_change_its_arguments() -> None:
    decision = sense_decision(ALL_SENSE_EXTRAS)
    answer = Answer.own_meaning("  mine  ")
    check_answer(decision, answer)
    assert answer.text == "  mine  "
    assert decision == sense_decision(ALL_SENSE_EXTRAS)
