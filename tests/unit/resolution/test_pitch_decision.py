"""Tests for the pitch decision (design doc 4.3 item 4, 4.4).

The pitch prompt asks for a downstep when the pitch data has no row
for the chosen reading. The resolver does not read the pitch data
itself: it takes a PitchCheck. These tests use a stub check, so each
test controls whether the prompt appears and what its range is; the
check on the real pitch code is tested in tests/unit/cards.

Words come from the pinned extract:
- 登る (のぼる, three morae) resolves without any other prompt, so the
  pitch decision is the only one.
- 上る needs an entry choice and a sense choice first.
- 麦酒 (ばくしゅ, ビール) needs a reading choice first.
"""

import json
from dataclasses import dataclass, field

import pytest
from support.scripted_front_end import ScriptedFrontEnd
from support.stub_deck_mirror import EMPTY_DECK, StubDeckMirror

from jido.lookup.index import LookupIndexes
from jido.resolution.decisions import (
    DECISION_ORDER,
    LOWEST_DOWNSTEP,
    Choices,
    Decision,
    DecisionKind,
    DuplicateChoice,
    Extra,
    InvalidChoicesError,
    InvalidResolvedError,
    PitchChoice,
    PitchOption,
    Resolved,
    ResolveResult,
    Status,
)
from jido.resolution.driver import (
    Answer,
    AnswerAction,
    AnswerError,
    apply_answer,
    check_answer,
    resolve_word,
)
from jido.resolution.duplicates import DeckLookup, RunCards
from jido.resolution.resolver import PitchCheck, go_back, resolve

ENTRY = DecisionKind.ENTRY
READING = DecisionKind.READING
SENSE = DecisionKind.SENSE
DUPLICATE = DecisionKind.DUPLICATE
SENTENCE = DecisionKind.SENSE_FOR_SENTENCE
PITCH = DecisionKind.PITCH

NOBORU_ID = 1352570
BEER_ID = 1104550

# のぼる has three morae, so the downstep runs from 0 to 3.
NOBORU_MORAE = 3
# ビール has three morae too: ビ, ー, ル.
BEER_MORAE = 3

# Sense 1 of 登る, as the Meaning of a deck note.
NOBORU_SENSE_1 = "to ascend; to go up; to climb"


@pytest.fixture
def indexes(jmdict_extract_indexes: LookupIndexes) -> LookupIndexes:
    return jmdict_extract_indexes


# ---------------------------------------------------------------------
# Stub checks and helpers
# ---------------------------------------------------------------------


@dataclass
class StubPitchCheck:
    """A PitchCheck with fixed answers, recording every call.

    `missing` maps (typed form, reading) to the highest downstep;
    a pair not listed has a pitch row, so the result is None.
    """

    missing: dict[tuple[str, str], int] = field(default_factory=dict)
    calls: list[tuple[int, str, str]] = field(default_factory=list)

    def max_manual_downstep(
        self, entry_id: int, typed_form: str, reading: str
    ) -> int | None:
        self.calls.append((entry_id, typed_form, reading))
        return self.missing.get((typed_form, reading))


def noboru_missing() -> StubPitchCheck:
    """Return a check that finds no row for 登る read のぼる."""
    return StubPitchCheck({("登る", "のぼる"): NOBORU_MORAE})


def beer_missing() -> StubPitchCheck:
    """Return a check that finds no row for 麦酒 read ビール."""
    return StubPitchCheck({("麦酒", "ビール"): BEER_MORAE})


def noboru_option() -> PitchOption:
    return PitchOption("登る", "のぼる", NOBORU_MORAE)


def pitch_decision(
    option: PitchOption | None = None,
    extras: tuple[Extra, ...] = (Extra.SKIP,),
) -> Decision:
    return Decision(
        kind=PITCH,
        options=(option or noboru_option(),),
        allow_multiple=False,
        extras=extras,
    )


def decision_of(result: ResolveResult) -> Decision:
    assert result.status is Status.NEEDS_DECISION, result
    assert result.decision is not None
    return result.decision


def resolved_of(result: ResolveResult) -> Resolved:
    assert result.status is Status.RESOLVED, result
    assert result.resolved is not None
    return result.resolved


def choose(kind: DecisionKind, value: object) -> Answer:
    return Answer.choose(kind, value)  # type: ignore[arg-type]


def run(
    word: str,
    indexes: LookupIndexes,
    answers: list[Answer],
    pitch_check: PitchCheck | None,
    lookup: DeckLookup = EMPTY_DECK,
    run_cards: RunCards | None = None,
) -> tuple[ResolveResult, ScriptedFrontEnd]:
    """Resolve the word with scripted answers, all of them used."""
    front_end = ScriptedFrontEnd(answers)
    result = resolve_word(
        word,
        indexes,
        front_end,
        lookup,
        run_cards,
        pitch_check=pitch_check,
    )
    assert front_end.unused == []
    return result, front_end


def kinds(front_end: ScriptedFrontEnd) -> list[DecisionKind]:
    return [decision.kind for decision in front_end.asked]


def noboru_deck() -> StubDeckMirror:
    """Return a deck holding 登る (のぼる) with sense 1."""
    return StubDeckMirror.from_rows([(101, "登る", "のぼる", NOBORU_SENSE_1)])


# ---------------------------------------------------------------------
# The kind and its place in the order
# ---------------------------------------------------------------------


def test_pitch_kind_value_is_the_4_4_name() -> None:
    assert PITCH.value == "pitch"


def test_pitch_is_the_last_decision() -> None:
    # Design doc 4.3: pitch comes after the duplicate check.
    assert DECISION_ORDER[-1] is PITCH
    assert DECISION_ORDER.index(PITCH) > DECISION_ORDER.index(DUPLICATE)


def test_lowest_downstep_is_heiban() -> None:
    assert LOWEST_DOWNSTEP == 0


# ---------------------------------------------------------------------
# When the decision is raised
# ---------------------------------------------------------------------


def test_raised_when_no_row_is_found(indexes: LookupIndexes) -> None:
    result = resolve(
        "登る", Choices(), indexes, EMPTY_DECK, None, noboru_missing()
    )
    decision = decision_of(result)
    assert decision.kind is PITCH
    assert decision.options == (noboru_option(),)


def test_request_carries_the_word_and_the_range(
    indexes: LookupIndexes,
) -> None:
    decision = decision_of(
        resolve("登る", Choices(), indexes, EMPTY_DECK, None, noboru_missing())
    )
    (option,) = decision.options
    assert isinstance(option, PitchOption)
    assert option.typed_form == "登る"
    assert option.reading == "のぼる"
    assert option.max_downstep == NOBORU_MORAE


def test_request_is_single_choice_with_skip(indexes: LookupIndexes) -> None:
    # No user choice was made for 登る (everything was automatic),
    # so back is not offered.
    decision = decision_of(
        resolve("登る", Choices(), indexes, EMPTY_DECK, None, noboru_missing())
    )
    assert decision.allow_multiple is False
    assert decision.extras == (Extra.SKIP,)
    assert decision.suggested is None


def test_request_offers_back_after_a_user_choice(
    indexes: LookupIndexes,
) -> None:
    choices = Choices(reading="ビール")
    decision = decision_of(
        resolve("麦酒", choices, indexes, EMPTY_DECK, None, beer_missing())
    )
    assert decision.kind is PITCH
    assert decision.extras == (Extra.SKIP, Extra.BACK)


def test_not_raised_when_a_row_exists(indexes: LookupIndexes) -> None:
    check = StubPitchCheck()
    result = resolve("登る", Choices(), indexes, EMPTY_DECK, None, check)
    assert resolved_of(result).manual_downstep is None
    # The check was asked, and it found a row.
    assert check.calls == [(NOBORU_ID, "登る", "のぼる")]


def test_not_raised_without_a_pitch_check(indexes: LookupIndexes) -> None:
    result = resolve("登る", Choices(), indexes, EMPTY_DECK)
    assert resolved_of(result).manual_downstep is None


def test_not_raised_for_another_reading(indexes: LookupIndexes) -> None:
    # Only ビール lacks a row here; ばくしゅ has one.
    result = resolve(
        "麦酒",
        Choices(reading="ばくしゅ"),
        indexes,
        EMPTY_DECK,
        None,
        beer_missing(),
    )
    assert resolved_of(result).manual_downstep is None


def test_check_gets_the_entry_typed_form_and_chosen_reading(
    indexes: LookupIndexes,
) -> None:
    check = beer_missing()
    resolve(
        "麦酒", Choices(reading="ビール"), indexes, EMPTY_DECK, None, check
    )
    assert check.calls == [(BEER_ID, "麦酒", "ビール")]


def test_check_is_not_called_before_the_reading_is_chosen(
    indexes: LookupIndexes,
) -> None:
    check = beer_missing()
    decision = decision_of(
        resolve("麦酒", Choices(), indexes, EMPTY_DECK, None, check)
    )
    assert decision.kind is READING
    assert check.calls == []


def test_not_raised_when_skipped_as_a_duplicate(
    indexes: LookupIndexes,
) -> None:
    check = noboru_missing()
    result, front_end = run(
        "登る", indexes, [Answer.skip()], check, lookup=noboru_deck()
    )
    assert result == ResolveResult.skipped(DUPLICATE)
    assert kinds(front_end) == [DUPLICATE]
    # A skipped word never reaches the pitch check.
    assert check.calls == []


def test_duplicate_decision_comes_before_the_pitch_decision(
    indexes: LookupIndexes,
) -> None:
    check = noboru_missing()
    decision = decision_of(
        resolve("登る", Choices(), indexes, noboru_deck(), None, check)
    )
    assert decision.kind is DUPLICATE
    assert check.calls == []


def test_raised_after_continue_at_the_duplicate(
    indexes: LookupIndexes,
) -> None:
    result, front_end = run(
        "登る",
        indexes,
        [Answer.continue_anyway(), choose(PITCH, 2)],
        noboru_missing(),
        lookup=noboru_deck(),
    )
    assert kinds(front_end) == [DUPLICATE, PITCH]
    assert resolved_of(result).manual_downstep == 2


def test_raised_after_the_sentence_sense(indexes: LookupIndexes) -> None:
    # 上る: entry, senses 1 and 3, sentence sense, then pitch.
    check = StubPitchCheck({("上る", "のぼる"): NOBORU_MORAE})
    result, front_end = run(
        "上る",
        indexes,
        [
            choose(ENTRY, NOBORU_ID),
            choose(SENSE, (1, 3)),
            choose(SENTENCE, 3),
            choose(PITCH, 1),
        ],
        check,
    )
    assert kinds(front_end) == [ENTRY, SENSE, SENTENCE, PITCH]
    resolved = resolved_of(result)
    assert resolved.sense_numbers == (1, 3)
    assert resolved.manual_downstep == 1


def test_not_raised_for_a_word_with_no_match(indexes: LookupIndexes) -> None:
    check = StubPitchCheck({("世界文化遺産", ""): 6})
    result = resolve(
        "世界文化遺産", Choices(), indexes, EMPTY_DECK, None, check
    )
    assert result == ResolveResult.no_match("世界文化遺産")
    assert check.calls == []


# ---------------------------------------------------------------------
# Accepted answers, through the scripted front end
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "downstep",
    [
        pytest.param(0, id="zero-heiban"),
        pytest.param(2, id="middle"),
        pytest.param(NOBORU_MORAE, id="mora-count-odaka"),
    ],
)
def test_accepted_downstep_is_stored_on_resolved(
    indexes: LookupIndexes, downstep: int
) -> None:
    result, front_end = run(
        "登る", indexes, [choose(PITCH, downstep)], noboru_missing()
    )
    assert kinds(front_end) == [PITCH]
    assert resolved_of(result).manual_downstep == downstep


def test_every_downstep_in_the_range_is_accepted(
    indexes: LookupIndexes,
) -> None:
    for downstep in range(LOWEST_DOWNSTEP, NOBORU_MORAE + 1):
        result, _ = run(
            "登る", indexes, [choose(PITCH, downstep)], noboru_missing()
        )
        assert resolved_of(result).manual_downstep == downstep


def test_skip_makes_the_card_without_a_downstep(
    indexes: LookupIndexes,
) -> None:
    # A pitch skip does not skip the word (design doc 4.3).
    result, front_end = run("登る", indexes, [Answer.skip()], noboru_missing())
    assert kinds(front_end) == [PITCH]
    resolved = resolved_of(result)
    assert resolved.manual_downstep is None
    assert resolved.entry_id == NOBORU_ID


def test_skipped_pitch_asks_again_on_a_later_run(
    indexes: LookupIndexes,
) -> None:
    # A skip is not stored on Resolved, so the next run (its own
    # RunCards, so no duplicate prompt) asks again.
    check = noboru_missing()
    first, _ = run("登る", indexes, [Answer.skip()], check)
    assert resolved_of(first).manual_downstep is None
    second, front_end = run("登る", indexes, [choose(PITCH, 0)], check)
    assert kinds(front_end) == [PITCH]
    assert resolved_of(second).manual_downstep == 0


def test_resolved_card_with_a_downstep_joins_the_run(
    indexes: LookupIndexes,
) -> None:
    run_cards = RunCards()
    run(
        "登る",
        indexes,
        [choose(PITCH, 1)],
        noboru_missing(),
        run_cards=run_cards,
    )
    # The same word again raises the duplicate prompt before pitch.
    result, front_end = run(
        "登る", indexes, [Answer.skip()], noboru_missing(), run_cards=run_cards
    )
    assert kinds(front_end) == [DUPLICATE]
    assert result == ResolveResult.skipped(DUPLICATE)


def test_reading_then_pitch_for_beer(indexes: LookupIndexes) -> None:
    result, front_end = run(
        "麦酒",
        indexes,
        [choose(READING, "ビール"), choose(PITCH, 0)],
        beer_missing(),
    )
    assert kinds(front_end) == [READING, PITCH]
    assert front_end.asked[1].options == (
        PitchOption("麦酒", "ビール", BEER_MORAE),
    )
    resolved = resolved_of(result)
    assert resolved.reading == "ビール"
    assert resolved.manual_downstep == 0


def test_back_at_the_pitch_returns_to_the_reading(
    indexes: LookupIndexes,
) -> None:
    result, front_end = run(
        "麦酒",
        indexes,
        [
            choose(READING, "ビール"),
            Answer.back(),
            choose(READING, "ばくしゅ"),
        ],
        beer_missing(),
    )
    assert kinds(front_end) == [READING, PITCH, READING]
    resolved = resolved_of(result)
    assert resolved.reading == "ばくしゅ"
    assert resolved.manual_downstep is None


# ---------------------------------------------------------------------
# Rejected answers: asked again through rejected()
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


@pytest.mark.parametrize(
    ("invalid", "reason"),
    [
        pytest.param(
            choose(PITCH, -1), "must be from 0 to 3, not -1", id="negative"
        ),
        pytest.param(
            choose(PITCH, NOBORU_MORAE + 1),
            "must be from 0 to 3, not 4",
            id="above-mora-count",
        ),
        pytest.param(
            choose(PITCH, True), "must be a whole number", id="bool-true"
        ),
        pytest.param(
            choose(PITCH, False), "must be a whole number", id="bool-false"
        ),
        pytest.param(choose(PITCH, "2"), "must be a whole number", id="text"),
        pytest.param(choose(PITCH, 2.0), "must be a whole number", id="float"),
        pytest.param(
            choose(PITCH, (2,)), "must be a whole number", id="tuple"
        ),
        pytest.param(choose(PITCH, None), "must be a whole number", id="none"),
        pytest.param(
            Answer.continue_anyway(),
            "'continue' is not offered",
            id="extra-continue",
        ),
        pytest.param(Answer.back(), "'back' is not offered", id="extra-back"),
        pytest.param(
            choose(SENSE, (2,)), "the decision is 'pitch'", id="other-kind"
        ),
    ],
)
@pytest.mark.parametrize(
    "final",
    [
        pytest.param(choose(PITCH, 2), id="then-downstep"),
        pytest.param(Answer.skip(), id="then-skip"),
    ],
)
def test_invalid_answer_is_asked_again(
    indexes: LookupIndexes, invalid: Answer, reason: str, final: Answer
) -> None:
    front_end = RecordingFrontEnd([invalid, final])
    result = resolve_word(
        "登る",
        indexes,
        front_end,
        EMPTY_DECK,
        pitch_check=noboru_missing(),
    )
    assert front_end.answers == []
    assert len(front_end.reasons) == 1
    assert reason in front_end.reasons[0]
    assert [decision.kind for decision in front_end.asked] == [PITCH, PITCH]
    # The same decision is asked again, unchanged.
    assert front_end.asked[1] == front_end.asked[0]
    expected = 2 if final.action is AnswerAction.CHOOSE else None
    assert resolved_of(result).manual_downstep == expected


def test_several_invalid_downsteps_in_a_row(indexes: LookupIndexes) -> None:
    front_end = RecordingFrontEnd(
        [
            choose(PITCH, -1),
            choose(PITCH, 4),
            choose(PITCH, True),
            choose(PITCH, "2"),
            choose(PITCH, 3),
        ]
    )
    result = resolve_word(
        "登る",
        indexes,
        front_end,
        EMPTY_DECK,
        pitch_check=noboru_missing(),
    )
    assert len(front_end.reasons) == 4
    assert len(front_end.asked) == 5
    assert resolved_of(result).manual_downstep == NOBORU_MORAE


def test_the_range_follows_the_option(indexes: LookupIndexes) -> None:
    # A one-mora range: 0 and 1 pass, 2 does not.
    check = StubPitchCheck({("登る", "のぼる"): 1})
    front_end = RecordingFrontEnd([choose(PITCH, 2), choose(PITCH, 1)])
    result = resolve_word(
        "登る", indexes, front_end, EMPTY_DECK, pitch_check=check
    )
    assert front_end.reasons == ["the downstep must be from 0 to 1, not 2"]
    assert resolved_of(result).manual_downstep == 1


# ---------------------------------------------------------------------
# check_answer and apply_answer on a hand-built decision
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "answer",
    [
        choose(PITCH, 0),
        choose(PITCH, 1),
        choose(PITCH, NOBORU_MORAE),
        Answer.skip(),
    ],
)
def test_check_answer_accepts(answer: Answer) -> None:
    assert check_answer(pitch_decision(), answer) is None


def test_check_answer_accepts_back_when_offered() -> None:
    decision = pitch_decision(extras=(Extra.SKIP, Extra.BACK))
    assert check_answer(decision, Answer.back()) is None


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        (choose(PITCH, -1), "the downstep must be from 0 to 3, not -1"),
        (choose(PITCH, 4), "the downstep must be from 0 to 3, not 4"),
        (choose(PITCH, 100), "the downstep must be from 0 to 3, not 100"),
        (choose(PITCH, True), "the downstep must be a whole number, not True"),
        (choose(PITCH, "2"), "the downstep must be a whole number, not '2'"),
        (choose(PITCH, 1.5), "the downstep must be a whole number, not 1.5"),
        (choose(PITCH, [2]), "the downstep must be a whole number, not [2]"),
        (
            Answer.continue_anyway(),
            "'continue' is not offered at the 'pitch' decision",
        ),
        (Answer.back(), "'back' is not offered at the 'pitch' decision"),
        (
            choose(ENTRY, 2),
            "a 'entry' answer was given, but the decision is 'pitch'",
        ),
        (
            Answer(AnswerAction.CHOOSE),
            "a None answer was given, but the decision is 'pitch'",
        ),
    ],
)
def test_check_answer_gives_a_reason(answer: Answer, reason: str) -> None:
    assert check_answer(pitch_decision(), answer) == reason


def test_check_answer_refuses_continue_even_when_listed() -> None:
    # A hand-built decision that lists continue still refuses it.
    decision = pitch_decision(extras=(Extra.SKIP, Extra.CONTINUE))
    reason = check_answer(decision, Answer.continue_anyway())
    assert reason is not None
    assert "only at the 'duplicate' decision" in reason


def test_check_answer_refuses_skip_when_not_offered() -> None:
    decision = pitch_decision(extras=())
    assert check_answer(decision, Answer.skip()) == (
        "'skip' is not offered at the 'pitch' decision"
    )


def test_apply_downstep_stores_the_number() -> None:
    choices = Choices(reading="ビール")
    result = apply_answer(choices, pitch_decision(), choose(PITCH, 2))
    assert result == Choices(reading="ビール", downstep=2)


def test_apply_zero_is_stored_and_not_taken_as_none() -> None:
    result = apply_answer(Choices(), pitch_decision(), choose(PITCH, 0))
    assert result.downstep == 0
    assert result.choice_for(PITCH) == 0


def test_apply_skip_stores_the_pitch_skip_not_the_marker() -> None:
    result = apply_answer(Choices(), pitch_decision(), Answer.skip())
    assert result == Choices(downstep=PitchChoice.SKIP)
    assert result.skipped_at is None


def test_apply_back_removes_the_latest_choice() -> None:
    decision = pitch_decision(extras=(Extra.SKIP, Extra.BACK))
    choices = Choices(reading="ビール")
    assert apply_answer(choices, decision, Answer.back()) == Choices()


@pytest.mark.parametrize(
    "answer",
    [choose(PITCH, -1), choose(PITCH, 4), choose(PITCH, True)],
)
def test_apply_refuses_an_invalid_downstep(answer: Answer) -> None:
    with pytest.raises(AnswerError, match="downstep"):
        apply_answer(Choices(), pitch_decision(), answer)


# ---------------------------------------------------------------------
# Stored choices in the resolver
# ---------------------------------------------------------------------


@pytest.mark.parametrize("downstep", [0, 2, NOBORU_MORAE])
def test_stored_downstep_resolves(
    indexes: LookupIndexes, downstep: int
) -> None:
    result = resolve(
        "登る",
        Choices(downstep=downstep),
        indexes,
        EMPTY_DECK,
        None,
        noboru_missing(),
    )
    assert resolved_of(result).manual_downstep == downstep


def test_stored_pitch_skip_resolves_without_a_downstep(
    indexes: LookupIndexes,
) -> None:
    result = resolve(
        "登る",
        Choices(downstep=PitchChoice.SKIP),
        indexes,
        EMPTY_DECK,
        None,
        noboru_missing(),
    )
    assert resolved_of(result).manual_downstep is None


@pytest.mark.parametrize(
    "downstep",
    [pytest.param(-1, id="negative"), pytest.param(4, id="above")],
)
def test_stored_downstep_out_of_range_is_refused(
    indexes: LookupIndexes, downstep: int
) -> None:
    with pytest.raises(InvalidChoicesError, match="is not from 0 to 3"):
        resolve(
            "登る",
            Choices(downstep=downstep),
            indexes,
            EMPTY_DECK,
            None,
            noboru_missing(),
        )


@pytest.mark.parametrize("downstep", [0, PitchChoice.SKIP])
def test_stored_pitch_choice_without_a_prompt_is_refused(
    indexes: LookupIndexes, downstep: int | PitchChoice
) -> None:
    # A row exists, so the prompt was never asked.
    with pytest.raises(InvalidChoicesError, match="needs no pitch prompt"):
        resolve(
            "登る",
            Choices(downstep=downstep),
            indexes,
            EMPTY_DECK,
            None,
            StubPitchCheck(),
        )


def test_stored_pitch_choice_without_a_check_is_refused(
    indexes: LookupIndexes,
) -> None:
    with pytest.raises(InvalidChoicesError, match="needs no pitch prompt"):
        resolve("登る", Choices(downstep=1), indexes, EMPTY_DECK)


def test_stored_downstep_while_the_reading_is_open_is_refused(
    indexes: LookupIndexes,
) -> None:
    with pytest.raises(InvalidChoicesError, match="'reading' decision"):
        resolve(
            "麦酒",
            Choices(downstep=0),
            indexes,
            EMPTY_DECK,
            None,
            beer_missing(),
        )


def test_stored_downstep_while_the_duplicate_is_open_is_refused(
    indexes: LookupIndexes,
) -> None:
    with pytest.raises(InvalidChoicesError, match="'duplicate' decision"):
        resolve(
            "登る",
            Choices(downstep=0),
            indexes,
            noboru_deck(),
            None,
            noboru_missing(),
        )


def test_downstep_with_continue_at_the_duplicate_resolves(
    indexes: LookupIndexes,
) -> None:
    choices = Choices(duplicate=DuplicateChoice.CONTINUE, downstep=3)
    result = resolve(
        "登る", choices, indexes, noboru_deck(), None, noboru_missing()
    )
    assert resolved_of(result).manual_downstep == 3


def test_skip_marker_naming_pitch_is_refused(indexes: LookupIndexes) -> None:
    # A pitch skip is stored as the pitch choice, never the marker.
    with pytest.raises(InvalidChoicesError, match="cannot name 'pitch'"):
        resolve(
            "登る",
            Choices(skipped_at=PITCH),
            indexes,
            EMPTY_DECK,
            None,
            noboru_missing(),
        )


def test_skip_marker_for_an_earlier_kind_at_the_pitch_is_refused(
    indexes: LookupIndexes,
) -> None:
    with pytest.raises(InvalidChoicesError, match="next decision is 'pitch'"):
        resolve(
            "登る",
            Choices(skipped_at=SENSE),
            indexes,
            EMPTY_DECK,
            None,
            noboru_missing(),
        )


# ---------------------------------------------------------------------
# Choices: the pitch choice
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("choices", "expected"),
    [
        (Choices(downstep=2), 2),
        (Choices(downstep=0), 0),
        (Choices(downstep=PitchChoice.SKIP), PitchChoice.SKIP),
        (Choices(), None),
        (Choices(sentence_sense=2), None),
    ],
)
def test_choice_for_pitch(choices: Choices, expected: object) -> None:
    assert choices.choice_for(PITCH) == expected


@pytest.mark.parametrize(
    "choices",
    [Choices(downstep=0), Choices(downstep=PitchChoice.SKIP)],
)
def test_pitch_choice_counts_as_a_user_choice(choices: Choices) -> None:
    assert choices.has_user_choice() is True


def test_without_pitch_removes_only_the_downstep() -> None:
    choices = Choices(reading="ビール", sentence_sense=2, downstep=1)
    assert choices.without(PITCH) == Choices(
        reading="ビール", sentence_sense=2
    )


def test_go_back_removes_the_downstep_first() -> None:
    choices = Choices(entry_id=1, sentence_sense=2, downstep=1)
    assert go_back(choices) == Choices(entry_id=1, sentence_sense=2)


def test_go_back_removes_the_pitch_skip() -> None:
    choices = Choices(reading="ビール", downstep=PitchChoice.SKIP)
    assert go_back(choices) == Choices(reading="ビール")


@pytest.mark.parametrize(
    ("choices", "expected"),
    [
        (Choices(downstep=2), {"downstep": 2}),
        (Choices(downstep=0), {"downstep": 0}),
        (Choices(downstep=PitchChoice.SKIP), {"downstep": "skip"}),
        (Choices(), {}),
    ],
)
def test_choices_downstep_to_dict(
    choices: Choices, expected: dict[str, object]
) -> None:
    assert choices.to_dict() == expected


@pytest.mark.parametrize(
    "choices",
    [
        Choices(reading="ビール", downstep=0),
        Choices(reading="ビール", downstep=3),
        Choices(reading="ビール", downstep=PitchChoice.SKIP),
    ],
)
def test_choices_downstep_json_round_trip(choices: Choices) -> None:
    text = json.dumps(choices.to_dict(), ensure_ascii=False)
    assert Choices.from_dict(json.loads(text)) == choices


def test_choices_from_dict_reads_null_downstep_as_not_made() -> None:
    assert Choices.from_dict({"downstep": None}) == Choices()


def test_choices_from_dict_leaves_the_range_to_the_resolver() -> None:
    # The type is checked here; the range depends on the reading.
    assert Choices.from_dict({"downstep": -1}) == Choices(downstep=-1)
    assert Choices.from_dict({"downstep": 99}) == Choices(downstep=99)


@pytest.mark.parametrize(
    "value",
    [True, False, "2", "SKIP", "back", 1.5, 2.0, [2], {"downstep": 2}],
)
def test_choices_from_dict_refuses_a_wrong_downstep(value: object) -> None:
    with pytest.raises(
        InvalidChoicesError, match="'downstep' must be a number or 'skip'"
    ):
        Choices.from_dict({"downstep": value})


def test_choices_from_dict_accepts_pitch_as_skip_marker_name() -> None:
    # "pitch" is a known kind, so from_dict reads it; the resolver
    # refuses it (test_skip_marker_naming_pitch_is_refused).
    assert Choices.from_dict({"skipped_at": "pitch"}) == Choices(
        skipped_at=PITCH
    )


# ---------------------------------------------------------------------
# The request as JSON
# ---------------------------------------------------------------------


def test_pitch_option_to_dict() -> None:
    assert noboru_option().to_dict() == {
        "typed_form": "登る",
        "reading": "のぼる",
        "max_downstep": 3,
    }


def test_pitch_option_value_is_the_highest_downstep() -> None:
    assert noboru_option().value == NOBORU_MORAE


def test_pitch_decision_to_dict() -> None:
    decision = pitch_decision(
        PitchOption("麦酒", "ビール", BEER_MORAE), (Extra.SKIP, Extra.BACK)
    )
    assert decision.to_dict() == {
        "kind": "pitch",
        "options": [
            {"typed_form": "麦酒", "reading": "ビール", "max_downstep": 3}
        ],
        "allow_multiple": False,
        "extras": ["skip", "back"],
    }


def test_pitch_decision_json_round_trip(indexes: LookupIndexes) -> None:
    result = resolve(
        "麦酒",
        Choices(reading="ビール"),
        indexes,
        EMPTY_DECK,
        None,
        beer_missing(),
    )
    text = json.dumps(result.to_dict(), ensure_ascii=False)
    assert ResolveResult.from_dict(json.loads(text)) == result


def test_needs_decision_result_for_pitch_to_dict(
    indexes: LookupIndexes,
) -> None:
    result = resolve(
        "登る", Choices(), indexes, EMPTY_DECK, None, noboru_missing()
    )
    assert result.to_dict() == {
        "status": "needs_decision",
        "decision": {
            "kind": "pitch",
            "options": [
                {"typed_form": "登る", "reading": "のぼる", "max_downstep": 3}
            ],
            "allow_multiple": False,
            "extras": ["skip"],
        },
    }


# ---------------------------------------------------------------------
# Resolved.manual_downstep as JSON
# ---------------------------------------------------------------------


def beer_resolved(manual_downstep: int | None) -> Resolved:
    return Resolved(
        user_input="麦酒",
        entry_id=BEER_ID,
        reading="ビール",
        meaning="beer",
        sentence_meaning="beer",
        sense_numbers=(1,),
        manual_downstep=manual_downstep,
    )


def test_resolved_manual_downstep_defaults_to_none() -> None:
    resolved = Resolved(
        user_input="麦酒",
        entry_id=BEER_ID,
        reading="ビール",
        meaning="beer",
        sentence_meaning="beer",
        sense_numbers=(1,),
    )
    assert resolved.manual_downstep is None


@pytest.mark.parametrize("manual_downstep", [None, 0, 2, 3])
def test_resolved_to_dict_writes_the_manual_downstep(
    manual_downstep: int | None,
) -> None:
    data = beer_resolved(manual_downstep).to_dict()
    assert data["manual_downstep"] == manual_downstep


@pytest.mark.parametrize("manual_downstep", [None, 0, 2, 3])
def test_resolved_json_round_trip_with_manual_downstep(
    manual_downstep: int | None,
) -> None:
    resolved = beer_resolved(manual_downstep)
    text = json.dumps(resolved.to_dict(), ensure_ascii=False)
    assert Resolved.from_dict(json.loads(text)) == resolved


def test_resolve_result_round_trip_with_manual_downstep() -> None:
    result = ResolveResult.resolved_as(beer_resolved(1))
    text = json.dumps(result.to_dict(), ensure_ascii=False)
    assert ResolveResult.from_dict(json.loads(text)) == result


def test_resolved_from_dict_reads_a_missing_manual_downstep_as_none() -> None:
    data = beer_resolved(None).to_dict()
    del data["manual_downstep"]
    assert Resolved.from_dict(data).manual_downstep is None


@pytest.mark.parametrize(
    ("value", "message"),
    [
        (-1, "'manual_downstep' must be 0 or more, not -1"),
        (True, "'manual_downstep' must be a number"),
        (False, "'manual_downstep' must be a number"),
        ("2", "'manual_downstep' must be a number"),
        (2.0, "'manual_downstep' must be a number"),
        ([2], "'manual_downstep' must be a number"),
        ("skip", "'manual_downstep' must be a number"),
    ],
)
def test_resolved_from_dict_refuses_a_wrong_manual_downstep(
    value: object, message: str
) -> None:
    data = {**beer_resolved(None).to_dict(), "manual_downstep": value}
    with pytest.raises(InvalidResolvedError, match=message):
        Resolved.from_dict(data)


def test_resolved_from_dict_leaves_the_upper_bound_to_the_card() -> None:
    # The mora count is not known here; build_card_data checks it.
    data = {**beer_resolved(None).to_dict(), "manual_downstep": 99}
    assert Resolved.from_dict(data).manual_downstep == 99
