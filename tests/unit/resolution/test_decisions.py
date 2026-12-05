"""Tests for the plain-data types of the decision interface (4.4)."""

import json
from typing import Any

import pytest
from support.stub_deck_mirror import EMPTY_DECK

from jido.lookup.index import LookupIndexes
from jido.resolution.decisions import (
    DECISION_ORDER,
    Choices,
    Decision,
    DecisionKind,
    DuplicateChoice,
    EntryOption,
    Extra,
    InvalidChoicesError,
    ReadingOption,
    Resolved,
    ResolveResult,
    SenseOption,
    Status,
    suggestion_from_json,
)
from jido.resolution.resolver import InvalidChoicesError as ResolverError
from jido.resolution.resolver import resolve as resolve_with_lookup

NOBORU_ID = 1352570


def resolve(
    word: str, choices: Choices, indexes: LookupIndexes
) -> ResolveResult:
    """Resolve against an empty deck, so no duplicate prompt appears.

    The duplicate check has its own tests in test_duplicates.py.
    """
    return resolve_with_lookup(word, choices, indexes, EMPTY_DECK)


# The needs_decision illustration of design doc 4.4, for 上る after
# the user chose the のぼる entry. The illustration shortens the list
# with "..." and shows two glosses of sense 1; here the full list is
# written out. The illustration's request also sends the reading, but
# のぼる is the only reading, so it is chosen automatically and not
# sent. Back is offered, because the entry was the user's choice.
UE_RU_SENSE_DECISION: dict[str, Any] = {
    "status": "needs_decision",
    "decision": {
        "kind": "sense",
        "options": [
            {
                "number": 1,
                "glosses": ["to ascend", "to go up", "to climb"],
            },
            {
                "number": 2,
                "glosses": [
                    "to ascend (as a natural process, e.g. the Sun)",
                    "to rise",
                ],
            },
            {"number": 3, "glosses": ["to go to (the capital)"]},
            {"number": 5, "glosses": ["to add up to"]},
            {"number": 6, "glosses": ["to advance (in price)"]},
            {"number": 7, "glosses": ["to swim up (a river)", "to sail up"]},
            {"number": 8, "glosses": ["to come up (on the agenda)"]},
        ],
        "allow_multiple": True,
        "extras": ["skip", "own_meaning", "back"],
    },
}

# The resolved illustration of design doc 4.4 for 登る, without the
# notes and pitch fields (slice 2) and with the selected sense numbers
# and the own-meaning flag of this task.
NOBORU_RESOLVED: dict[str, Any] = {
    "status": "resolved",
    "resolved": {
        "user_input": "登る",
        "entry_id": 1352570,
        "reading": "のぼる",
        "meaning": "to ascend; to go up; to climb",
        "sentence_meaning": "to ascend; to go up; to climb",
        "sense_numbers": [1],
        "own_meaning": False,
    },
}


# ---------------------------------------------------------------------
# The 4.4 illustrations
# ---------------------------------------------------------------------


def test_needs_decision_matches_the_illustration(
    jmdict_extract_indexes: LookupIndexes,
) -> None:
    result = resolve(
        "上る", Choices(entry_id=NOBORU_ID), jmdict_extract_indexes
    )
    assert result.to_dict() == UE_RU_SENSE_DECISION


def test_resolved_matches_the_illustration(
    jmdict_extract_indexes: LookupIndexes,
) -> None:
    result = resolve("登る", Choices(), jmdict_extract_indexes)
    assert result.to_dict() == NOBORU_RESOLVED


@pytest.mark.parametrize("payload", [UE_RU_SENSE_DECISION, NOBORU_RESOLVED])
def test_from_dict_reverses_the_illustrations(payload: dict[str, Any]) -> None:
    result = ResolveResult.from_dict(payload)
    assert result.to_dict() == payload


def test_illustration_survives_a_json_round_trip(
    jmdict_extract_indexes: LookupIndexes,
) -> None:
    result = resolve(
        "上る", Choices(entry_id=NOBORU_ID), jmdict_extract_indexes
    )
    text = json.dumps(result.to_dict(), ensure_ascii=False)
    assert ResolveResult.from_dict(json.loads(text)) == result


def test_illustration_request_choices_convert() -> None:
    request_choices = {"entry_id": 1352570, "reading": "のぼる"}
    choices = Choices.from_dict(request_choices)
    assert choices == Choices(entry_id=1352570, reading="のぼる")
    assert choices.to_dict() == request_choices


# ---------------------------------------------------------------------
# Choices
# ---------------------------------------------------------------------


def test_empty_choices_give_an_empty_object() -> None:
    assert Choices().to_dict() == {}
    assert Choices.from_dict({}) == Choices()


def test_every_choice_converts_both_ways() -> None:
    choices = Choices(
        entry_id=1352570,
        reading="のぼる",
        senses=(1, 2),
        sentence_sense=2,
        skipped_at=DecisionKind.SENSE_FOR_SENTENCE,
    )
    data = choices.to_dict()
    assert data == {
        "entry_id": 1352570,
        "reading": "のぼる",
        "senses": [1, 2],
        "sentence_sense": 2,
        "skipped_at": "sense_for_sentence",
    }
    assert Choices.from_dict(data) == choices
    assert Choices.from_dict(json.loads(json.dumps(data))) == choices


def test_own_meaning_converts_both_ways() -> None:
    choices = Choices(own_meaning="to climb (a mountain)")
    assert choices.to_dict() == {"own_meaning": "to climb (a mountain)"}
    assert Choices.from_dict(choices.to_dict()) == choices


def test_choices_are_frozen() -> None:
    choices = Choices()
    with pytest.raises(AttributeError):
        choices.reading = "のぼる"  # type: ignore[misc]


def test_decision_kinds_have_the_fixed_order() -> None:
    assert [kind.value for kind in DECISION_ORDER] == [
        "entry",
        "reading",
        "sense",
        "duplicate",
        "sense_for_sentence",
    ]


@pytest.mark.parametrize(
    ("choices", "kind", "expected"),
    [
        (Choices(entry_id=1), DecisionKind.ENTRY, 1),
        (Choices(reading="よみ"), DecisionKind.READING, "よみ"),
        (Choices(senses=(1, 3)), DecisionKind.SENSE, (1, 3)),
        (Choices(own_meaning="mine"), DecisionKind.SENSE, "mine"),
        (Choices(sentence_sense=3), DecisionKind.SENSE_FOR_SENTENCE, 3),
        (Choices(), DecisionKind.ENTRY, None),
        (Choices(), DecisionKind.SENSE, None),
        (Choices(reading="よみ"), DecisionKind.ENTRY, None),
    ],
)
def test_choice_for(
    choices: Choices, kind: DecisionKind, expected: object
) -> None:
    assert choices.choice_for(kind) == expected


@pytest.mark.parametrize(
    ("choices", "expected"),
    [
        (Choices(), False),
        (Choices(entry_id=1), True),
        (Choices(reading="よみ"), True),
        (Choices(senses=(1,)), True),
        (Choices(own_meaning="mine"), True),
        (Choices(sentence_sense=1), True),
        (Choices(skipped_at=DecisionKind.ENTRY), True),
    ],
)
def test_has_user_choice(choices: Choices, expected: bool) -> None:
    assert choices.has_user_choice() is expected


def test_without_removes_one_kind() -> None:
    choices = Choices(
        entry_id=1, reading="よみ", senses=(1, 2), sentence_sense=2
    )
    assert choices.without(DecisionKind.ENTRY) == Choices(
        reading="よみ", senses=(1, 2), sentence_sense=2
    )
    assert choices.without(DecisionKind.READING) == Choices(
        entry_id=1, senses=(1, 2), sentence_sense=2
    )
    assert choices.without(DecisionKind.SENSE) == Choices(
        entry_id=1, reading="よみ", sentence_sense=2
    )
    assert choices.without(DecisionKind.SENSE_FOR_SENTENCE) == Choices(
        entry_id=1, reading="よみ", senses=(1, 2)
    )


def test_without_sense_removes_an_own_meaning() -> None:
    choices = Choices(reading="よみ", own_meaning="mine")
    assert choices.without(DecisionKind.SENSE) == Choices(reading="よみ")


def test_unknown_skip_stage_is_refused() -> None:
    with pytest.raises(ValueError):
        Choices.from_dict({"skipped_at": "pitch"})


# The JSON of every valid choice, to check that the type checks do
# not refuse a valid value.
VALID_CHOICES_JSON: dict[str, Any] = {
    "entry_id": NOBORU_ID,
    "reading": "のぼる",
    "senses": [1, 3],
    "duplicate": "continue",
    "sentence_sense": 3,
}


def test_from_dict_accepts_every_valid_value() -> None:
    assert Choices.from_dict(VALID_CHOICES_JSON) == Choices(
        entry_id=NOBORU_ID,
        reading="のぼる",
        senses=(1, 3),
        duplicate=DuplicateChoice.CONTINUE,
        sentence_sense=3,
    )
    assert Choices.from_dict(
        {"own_meaning": "mine", "skipped_at": "sense"}
    ) == Choices(own_meaning="mine", skipped_at=DecisionKind.SENSE)


def test_from_dict_reads_null_as_not_made() -> None:
    keys = [*VALID_CHOICES_JSON, "own_meaning", "skipped_at"]
    data = {key: None for key in keys}
    assert Choices.from_dict(data) == Choices()


@pytest.mark.parametrize(
    ("stored", "expected"),
    [
        (" to eat ", "to eat"),
        ("to eat\n", "to eat"),
        ("\tto eat", "to eat"),
        ("\u3000to eat\u3000", "to eat"),
        ("to  eat", "to  eat"),  # inner spaces stay
        ("to eat", "to eat"),
    ],
)
def test_own_meaning_is_stripped_in_choices(
    stored: str, expected: str
) -> None:
    from_json = Choices.from_dict({"own_meaning": stored})
    built = Choices(own_meaning=stored)
    assert from_json.own_meaning == expected
    assert built.own_meaning == expected
    assert built.to_dict() == {"own_meaning": expected}


def test_blank_own_meaning_is_stored_as_empty_text() -> None:
    # Choices holds it; the resolver refuses it as blank.
    assert Choices(own_meaning="   ").own_meaning == ""
    assert Choices().own_meaning is None


def test_from_dict_accepts_zero_and_negative_numbers() -> None:
    # The type is checked here; whether the number is offered is the
    # resolver's check.
    assert Choices.from_dict({"entry_id": 0}) == Choices(entry_id=0)
    assert Choices.from_dict({"sentence_sense": -1}) == Choices(
        sentence_sense=-1
    )


@pytest.mark.parametrize(
    ("data", "message"),
    [
        # senses: a list of numbers.
        ({"senses": 2}, "'senses' must be a list of numbers"),
        ({"senses": "12"}, "'senses' must be a list of numbers"),
        ({"senses": {"1": 2}}, "'senses' must be a list of numbers"),
        ({"senses": [1, "2"]}, "'senses' must hold numbers"),
        ({"senses": [1, True]}, "'senses' must hold numbers"),
        ({"senses": [1.0]}, "'senses' must hold numbers"),
        ({"senses": [None]}, "'senses' must hold numbers"),
        ({"senses": [[1]]}, "'senses' must hold numbers"),
        # entry_id and sentence_sense: a number, not a boolean.
        ({"entry_id": True}, "'entry_id' must be a number"),
        ({"entry_id": False}, "'entry_id' must be a number"),
        ({"entry_id": "1352570"}, "'entry_id' must be a number"),
        ({"entry_id": 1.0}, "'entry_id' must be a number"),
        ({"entry_id": [1]}, "'entry_id' must be a number"),
        ({"sentence_sense": True}, "'sentence_sense' must be a number"),
        ({"sentence_sense": 1.0}, "'sentence_sense' must be a number"),
        ({"sentence_sense": "2"}, "'sentence_sense' must be a number"),
        # reading and own_meaning: a text.
        ({"reading": 1}, "'reading' must be a text"),
        ({"reading": ["のぼる"]}, "'reading' must be a text"),
        ({"reading": True}, "'reading' must be a text"),
        ({"own_meaning": 1}, "'own_meaning' must be a text"),
        ({"own_meaning": ["mine"]}, "'own_meaning' must be a text"),
        # duplicate and skipped_at: one of the known texts.
        ({"duplicate": True}, "'duplicate' must be a text"),
        ({"duplicate": ["continue"]}, "'duplicate' must be a text"),
        ({"duplicate": "skip"}, "'duplicate' must be one of"),
        ({"skipped_at": 1}, "'skipped_at' must be a text"),
        ({"skipped_at": "pitch"}, "'skipped_at' must be one of"),
    ],
)
def test_from_dict_refuses_values_of_the_wrong_type(
    data: dict[str, Any], message: str
) -> None:
    with pytest.raises(InvalidChoicesError, match=message):
        Choices.from_dict(data)


@pytest.mark.parametrize("data", [[], "choices", 1, None])
def test_from_dict_refuses_a_payload_that_is_not_an_object(
    data: object,
) -> None:
    with pytest.raises(InvalidChoicesError, match="must be an object"):
        Choices.from_dict(data)  # type: ignore[arg-type]


def test_invalid_choices_error_is_one_class() -> None:
    # The resolver raises the same class, so a server route catches
    # one error for both.
    assert ResolverError is InvalidChoicesError
    assert issubclass(InvalidChoicesError, ValueError)


# ---------------------------------------------------------------------
# Options and decisions
# ---------------------------------------------------------------------


def entry_decision() -> Decision:
    return Decision(
        kind=DecisionKind.ENTRY,
        options=(
            EntryOption(
                entry_id=1452400,
                written_forms=("同士",),
                readings=("どうし", "どし"),
                first_gloss="fellow",
                common=True,
            ),
            EntryOption(
                entry_id=1143680,
                written_forms=(),
                readings=("ルート",),
                first_gloss="route",
                common=False,
            ),
        ),
        allow_multiple=False,
        extras=(Extra.SKIP,),
    )


def test_entry_decision_to_dict() -> None:
    assert entry_decision().to_dict() == {
        "kind": "entry",
        "options": [
            {
                "entry_id": 1452400,
                "written_forms": ["同士"],
                "readings": ["どうし", "どし"],
                "first_gloss": "fellow",
                "common": True,
            },
            {
                "entry_id": 1143680,
                "written_forms": [],
                "readings": ["ルート"],
                "first_gloss": "route",
                "common": False,
            },
        ],
        "allow_multiple": False,
        "extras": ["skip"],
    }


def reading_decision() -> Decision:
    return Decision(
        kind=DecisionKind.READING,
        options=(ReadingOption("きょう"), ReadingOption("こんにち")),
        allow_multiple=False,
        extras=(Extra.SKIP, Extra.BACK),
    )


def test_reading_decision_to_dict() -> None:
    assert reading_decision().to_dict() == {
        "kind": "reading",
        "options": [{"reading": "きょう"}, {"reading": "こんにち"}],
        "allow_multiple": False,
        "extras": ["skip", "back"],
    }


def sentence_decision() -> Decision:
    return Decision(
        kind=DecisionKind.SENSE_FOR_SENTENCE,
        options=(SenseOption(2, ("to rise",)), SenseOption(4, ("promoted",))),
        allow_multiple=False,
        extras=(Extra.SKIP, Extra.BACK),
    )


@pytest.mark.parametrize(
    "decision",
    [entry_decision(), reading_decision(), sentence_decision()],
    ids=["entry", "reading", "sense_for_sentence"],
)
def test_decision_round_trip(decision: Decision) -> None:
    data = decision.to_dict()
    assert Decision.from_dict(data) == decision
    assert Decision.from_dict(json.loads(json.dumps(data))) == decision


def test_suggested_is_left_out_when_none() -> None:
    assert "suggested" not in reading_decision().to_dict()


@pytest.mark.parametrize(
    ("kind", "options", "suggested", "json_value"),
    [
        (
            DecisionKind.READING,
            (ReadingOption("きょう"),),
            "きょう",
            "きょう",
        ),
        (
            DecisionKind.SENSE,
            (SenseOption(1, ("a",)), SenseOption(2, ("b",))),
            (1, 2),
            [1, 2],
        ),
        (
            DecisionKind.SENSE_FOR_SENTENCE,
            (SenseOption(1, ("a",)),),
            1,
            1,
        ),
    ],
)
def test_suggested_round_trip(
    kind: DecisionKind,
    options: tuple[ReadingOption | SenseOption, ...],
    suggested: object,
    json_value: object,
) -> None:
    decision = Decision(
        kind=kind,
        options=options,
        allow_multiple=kind is DecisionKind.SENSE,
        extras=(Extra.SKIP,),
        suggested=suggested,  # type: ignore[arg-type]
    )
    data = decision.to_dict()
    assert data["suggested"] == json_value
    assert Decision.from_dict(data) == decision


def test_suggestion_of_a_wrong_type_is_refused() -> None:
    data = reading_decision().to_dict()
    data["suggested"] = {"reading": "きょう"}
    with pytest.raises(ValueError, match="suggestion"):
        Decision.from_dict(data)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (1452400, 1452400),
        (0, 0),
        ("きょう", "きょう"),
        ("", ""),
        ([2, 4], (2, 4)),
        ([2], (2,)),
    ],
)
def test_suggestion_from_json_accepts_valid_values(
    value: object, expected: object
) -> None:
    assert suggestion_from_json(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        True,  # equals 1, so it would name option 1
        False,
        1.0,
        {"reading": "きょう"},
        [2, "4"],
        [2, True],
        [2.0],
        [None],
        [[2]],
        (2, 4),  # JSON gives a list, never a tuple
    ],
)
def test_suggestion_from_json_refuses_wrong_types(value: object) -> None:
    with pytest.raises(InvalidChoicesError, match="suggestion"):
        suggestion_from_json(value)


def test_decision_with_a_boolean_suggestion_is_refused() -> None:
    data = reading_decision().to_dict()
    data["suggested"] = True
    with pytest.raises(InvalidChoicesError, match="suggestion"):
        Decision.from_dict(data)


def test_option_values() -> None:
    assert entry_decision().option_values() == [1452400, 1143680]
    assert reading_decision().option_values() == ["きょう", "こんにち"]
    assert sentence_decision().option_values() == [2, 4]


def test_sense_option_meaning_joins_glosses() -> None:
    option = SenseOption(1, ("to ascend", "to go up", "to climb"))
    assert option.meaning == "to ascend; to go up; to climb"


def test_unknown_decision_kind_is_refused() -> None:
    data = reading_decision().to_dict()
    data["kind"] = "pitch"
    with pytest.raises(ValueError):
        Decision.from_dict(data)


# ---------------------------------------------------------------------
# Resolved and ResolveResult
# ---------------------------------------------------------------------


def own_meaning_resolved() -> Resolved:
    return Resolved(
        user_input="昇る",
        entry_id=1352570,
        reading="のぼる",
        meaning="to climb the ranks",
        sentence_meaning="to climb the ranks",
        sense_numbers=(),
        own_meaning=True,
    )


def test_own_meaning_resolved_to_dict() -> None:
    assert own_meaning_resolved().to_dict() == {
        "user_input": "昇る",
        "entry_id": 1352570,
        "reading": "のぼる",
        "meaning": "to climb the ranks",
        "sentence_meaning": "to climb the ranks",
        "sense_numbers": [],
        "own_meaning": True,
    }


@pytest.mark.parametrize(
    ("result", "expected"),
    [
        (
            ResolveResult.no_match("世界文化遺産"),
            {"status": "no_match", "word": "世界文化遺産"},
        ),
        (
            ResolveResult.skipped(DecisionKind.READING),
            {"status": "skipped", "stage": "reading"},
        ),
        (
            ResolveResult.needs_decision(reading_decision()),
            {
                "status": "needs_decision",
                "decision": reading_decision().to_dict(),
            },
        ),
        (
            ResolveResult.resolved_as(own_meaning_resolved()),
            {
                "status": "resolved",
                "resolved": own_meaning_resolved().to_dict(),
            },
        ),
    ],
    ids=["no_match", "skipped", "needs_decision", "resolved"],
)
def test_result_round_trip(
    result: ResolveResult, expected: dict[str, Any]
) -> None:
    assert result.to_dict() == expected
    assert ResolveResult.from_dict(expected) == result
    assert ResolveResult.from_dict(json.loads(json.dumps(expected))) == result


def test_result_status_values() -> None:
    assert [status.value for status in Status] == [
        "needs_decision",
        "resolved",
        "no_match",
        "skipped",
    ]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"status": Status.NO_MATCH},  # no payload
        {"status": Status.NO_MATCH, "stage": DecisionKind.ENTRY},  # wrong
        {
            "status": Status.SKIPPED,
            "stage": DecisionKind.ENTRY,
            "word": "上る",
        },  # two payloads
        {"status": Status.NEEDS_DECISION, "word": "上る"},
    ],
)
def test_result_payload_must_match_status(kwargs: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="payload"):
        ResolveResult(**kwargs)


def test_unknown_status_is_refused() -> None:
    with pytest.raises(ValueError):
        ResolveResult.from_dict({"status": "done"})
