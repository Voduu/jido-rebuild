"""Tests for the plain-data types of the decision interface (4.4)."""

import json
from dataclasses import replace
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
    InvalidResolvedError,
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
        "extras": ["skip", "back"],
    },
}

# The resolved illustration of design doc 4.4 for 登る, without the
# notes and pitch fields (they are in CardData), with the selected
# sense numbers, and with the manual downstep of the pitch prompt
# (null: the prompt was not asked).
NOBORU_RESOLVED: dict[str, Any] = {
    "status": "resolved",
    "resolved": {
        "user_input": "登る",
        "entry_id": 1352570,
        "reading": "のぼる",
        "meaning": "to ascend; to go up; to climb",
        "sentence_meaning": "to ascend; to go up; to climb",
        "sense_numbers": [1],
        "manual_downstep": None,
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
        duplicate=DuplicateChoice.CONTINUE,
        downstep=2,
        skipped_at=DecisionKind.DUPLICATE,
    )
    data = choices.to_dict()
    assert data == {
        "entry_id": 1352570,
        "reading": "のぼる",
        "senses": [1, 2],
        "duplicate": "continue",
        "downstep": 2,
        "skipped_at": "duplicate",
    }
    assert Choices.from_dict(data) == choices
    assert Choices.from_dict(json.loads(json.dumps(data))) == choices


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
        "pitch",
    ]


@pytest.mark.parametrize(
    ("choices", "kind", "expected"),
    [
        (Choices(entry_id=1), DecisionKind.ENTRY, 1),
        (Choices(reading="よみ"), DecisionKind.READING, "よみ"),
        (Choices(senses=(1, 3)), DecisionKind.SENSE, (1, 3)),
        (
            Choices(duplicate=DuplicateChoice.CONTINUE),
            DecisionKind.DUPLICATE,
            DuplicateChoice.CONTINUE,
        ),
        (Choices(downstep=3), DecisionKind.PITCH, 3),
        (Choices(), DecisionKind.ENTRY, None),
        (Choices(), DecisionKind.SENSE, None),
        (Choices(reading="よみ"), DecisionKind.ENTRY, None),
    ],
)
def test_choice_for(
    choices: Choices, kind: DecisionKind, expected: object
) -> None:
    assert choices.choice_for(kind) == expected


def test_choice_for_refuses_a_kind_it_does_not_know() -> None:
    # The removed sentence-sense kind, given as its old text.
    with pytest.raises(ValueError, match="no choice for the kind"):
        Choices().choice_for("sense_for_sentence")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("choices", "expected"),
    [
        (Choices(), False),
        (Choices(entry_id=1), True),
        (Choices(reading="よみ"), True),
        (Choices(senses=(1,)), True),
        (Choices(downstep=1), True),
        (Choices(skipped_at=DecisionKind.ENTRY), True),
    ],
)
def test_has_user_choice(choices: Choices, expected: bool) -> None:
    assert choices.has_user_choice() is expected


def test_without_removes_one_kind() -> None:
    choices = Choices(
        entry_id=1,
        reading="よみ",
        senses=(1, 2),
        duplicate=DuplicateChoice.CONTINUE,
        downstep=2,
    )
    assert choices.without(DecisionKind.ENTRY) == replace(
        choices, entry_id=None
    )
    assert choices.without(DecisionKind.READING) == replace(
        choices, reading=None
    )
    assert choices.without(DecisionKind.SENSE) == replace(choices, senses=None)
    assert choices.without(DecisionKind.DUPLICATE) == replace(
        choices, duplicate=None
    )
    assert choices.without(DecisionKind.PITCH) == replace(
        choices, downstep=None
    )


def test_without_refuses_a_kind_it_does_not_know() -> None:
    with pytest.raises(ValueError, match="no choice for the kind"):
        Choices().without("sense_for_sentence")  # type: ignore[arg-type]


def test_unknown_skip_stage_is_refused() -> None:
    with pytest.raises(ValueError):
        Choices.from_dict({"skipped_at": "furigana"})


# The JSON of every valid choice, to check that the type checks do
# not refuse a valid value.
VALID_CHOICES_JSON: dict[str, Any] = {
    "entry_id": NOBORU_ID,
    "reading": "のぼる",
    "senses": [1, 3],
    "duplicate": "continue",
    "downstep": 2,
}


def test_from_dict_accepts_every_valid_value() -> None:
    assert Choices.from_dict(VALID_CHOICES_JSON) == Choices(
        entry_id=NOBORU_ID,
        reading="のぼる",
        senses=(1, 3),
        duplicate=DuplicateChoice.CONTINUE,
        downstep=2,
    )
    assert Choices.from_dict({"skipped_at": "sense"}) == Choices(
        skipped_at=DecisionKind.SENSE
    )


@pytest.mark.parametrize(
    ("data", "key"),
    [
        ({"entry_id": NOBORU_ID, "sense": [1]}, "sense"),
        ({**VALID_CHOICES_JSON, "pitch": 2}, "pitch"),
        ({"own_meaning": "to climb the ranks"}, "own_meaning"),
        ({"senses": [1], "own_meaning": None}, "own_meaning"),
        # The removed sentence-sense choice (task 41).
        ({"sentence_sense": 2}, "sentence_sense"),
        ({"senses": [1, 2], "sentence_sense": None}, "sentence_sense"),
        ({"Reading": "のぼる"}, "Reading"),
    ],
)
def test_from_dict_refuses_an_unknown_key(
    data: dict[str, Any], key: str
) -> None:
    with pytest.raises(InvalidChoicesError, match=f"unknown key {key!r}"):
        Choices.from_dict(data)


def test_from_dict_names_every_unknown_key() -> None:
    with pytest.raises(InvalidChoicesError) as raised:
        Choices.from_dict({"sense": [1], "own_meaning": "x"})
    assert "'own_meaning'" in str(raised.value)
    assert "'sense'" in str(raised.value)


def test_from_dict_accepts_every_known_key_at_once() -> None:
    data = {**VALID_CHOICES_JSON, "skipped_at": "duplicate"}
    assert Choices.from_dict(data).to_dict() == data


def test_from_dict_reads_null_as_not_made() -> None:
    keys = [*VALID_CHOICES_JSON, "skipped_at"]
    data = {key: None for key in keys}
    assert Choices.from_dict(data) == Choices()


def test_from_dict_accepts_zero_and_negative_numbers() -> None:
    # The type is checked here; whether the number is offered is the
    # resolver's check.
    assert Choices.from_dict({"entry_id": 0}) == Choices(entry_id=0)
    assert Choices.from_dict({"downstep": -1}) == Choices(downstep=-1)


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
        # entry_id: a number, not a boolean.
        ({"entry_id": True}, "'entry_id' must be a number"),
        ({"entry_id": False}, "'entry_id' must be a number"),
        ({"entry_id": "1352570"}, "'entry_id' must be a number"),
        ({"entry_id": 1.0}, "'entry_id' must be a number"),
        ({"entry_id": [1]}, "'entry_id' must be a number"),
        # reading: a text.
        ({"reading": 1}, "'reading' must be a text"),
        ({"reading": ["のぼる"]}, "'reading' must be a text"),
        ({"reading": True}, "'reading' must be a text"),
        # duplicate and skipped_at: one of the known texts.
        ({"duplicate": True}, "'duplicate' must be a text"),
        ({"duplicate": ["continue"]}, "'duplicate' must be a text"),
        ({"duplicate": "skip"}, "'duplicate' must be one of"),
        ({"skipped_at": 1}, "'skipped_at' must be a text"),
        ({"skipped_at": "furigana"}, "'skipped_at' must be one of"),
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


def sense_decision() -> Decision:
    return Decision(
        kind=DecisionKind.SENSE,
        options=(SenseOption(2, ("to rise",)), SenseOption(4, ("promoted",))),
        allow_multiple=True,
        extras=(Extra.SKIP, Extra.BACK),
    )


@pytest.mark.parametrize(
    "decision",
    [entry_decision(), reading_decision(), sense_decision()],
    ids=["entry", "reading", "sense"],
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
            DecisionKind.ENTRY,
            (EntryOption(1352570, ("上る",), ("のぼる",), "a", True),),
            1352570,
            1352570,
        ),
    ],
)
def test_suggested_round_trip(
    kind: DecisionKind,
    options: tuple[EntryOption | ReadingOption | SenseOption, ...],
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
    assert sense_decision().option_values() == [2, 4]


def test_sense_option_meaning_joins_glosses() -> None:
    option = SenseOption(1, ("to ascend", "to go up", "to climb"))
    assert option.meaning == "to ascend; to go up; to climb"


def test_unknown_decision_kind_is_refused() -> None:
    data = reading_decision().to_dict()
    data["kind"] = "furigana"
    with pytest.raises(ValueError):
        Decision.from_dict(data)


# ---------------------------------------------------------------------
# Resolved and ResolveResult
# ---------------------------------------------------------------------


def multi_sense_resolved() -> Resolved:
    return Resolved(
        user_input="上る",
        entry_id=1352570,
        reading="のぼる",
        meaning="to ascend; to go up; to climb / to go to (the capital)",
        sentence_meaning="to go to (the capital)",
        sense_numbers=(1, 3),
    )


def test_multi_sense_resolved_to_dict() -> None:
    assert multi_sense_resolved().to_dict() == {
        "user_input": "上る",
        "entry_id": 1352570,
        "reading": "のぼる",
        "meaning": "to ascend; to go up; to climb / to go to (the capital)",
        "sentence_meaning": "to go to (the capital)",
        "sense_numbers": [1, 3],
        "manual_downstep": None,
    }


# ---------------------------------------------------------------------
# Resolved.from_dict: client input from the add-on
# ---------------------------------------------------------------------


# Marks a key that resolved_json removes.
MISSING = object()


def resolved_json(**changes: object) -> dict[str, Any]:
    """Return valid Resolved JSON, with keys changed or removed.

    A change to the value MISSING removes the key.
    """
    data = multi_sense_resolved().to_dict()
    for key, value in changes.items():
        if value is MISSING:
            del data[key]
        else:
            data[key] = value
    return data


def assert_refused(data: object, message: str) -> None:
    with pytest.raises(InvalidResolvedError, match=message):
        Resolved.from_dict(data)  # type: ignore[arg-type]


def test_resolved_from_dict_accepts_valid_json() -> None:
    assert Resolved.from_dict(resolved_json()) == multi_sense_resolved()
    text = json.dumps(resolved_json(), ensure_ascii=False)
    assert Resolved.from_dict(json.loads(text)) == multi_sense_resolved()


def test_invalid_resolved_error_is_an_invalid_choices_error() -> None:
    # A server route catches one class and replies with a 4xx.
    assert issubclass(InvalidResolvedError, InvalidChoicesError)
    assert issubclass(InvalidResolvedError, ValueError)


@pytest.mark.parametrize("data", [None, [], "resolved", 1])
def test_resolved_from_dict_refuses_a_non_object(data: object) -> None:
    assert_refused(data, "must be an object")


@pytest.mark.parametrize(
    ("value", "message"),
    [
        (MISSING, "'user_input' is missing"),
        (None, "'user_input' is missing"),
        (1, "'user_input' must be a text"),
        (["上る"], "'user_input' must be a text"),
        (True, "'user_input' must be a text"),
    ],
)
def test_resolved_user_input_is_checked(value: object, message: str) -> None:
    assert_refused(resolved_json(user_input=value), message)


@pytest.mark.parametrize(
    ("value", "message"),
    [
        (MISSING, "'entry_id' is missing"),
        (None, "'entry_id' is missing"),
        (True, "'entry_id' must be a number"),
        (False, "'entry_id' must be a number"),
        ("1352570", "'entry_id' must be a number"),
        (1352570.0, "'entry_id' must be a number"),
        ([1352570], "'entry_id' must be a number"),
    ],
)
def test_resolved_entry_id_is_checked(value: object, message: str) -> None:
    assert_refused(resolved_json(entry_id=value), message)


@pytest.mark.parametrize(
    ("value", "message"),
    [
        (MISSING, "'reading' is missing"),
        (None, "'reading' is missing"),
        (1, "'reading' must be a text"),
        (["のぼる"], "'reading' must be a text"),
    ],
)
def test_resolved_reading_is_checked(value: object, message: str) -> None:
    assert_refused(resolved_json(reading=value), message)


@pytest.mark.parametrize(
    ("value", "message"),
    [
        (MISSING, "'meaning' is missing"),
        (None, "'meaning' is missing"),
        (1, "'meaning' must be a text"),
        (["to ascend"], "'meaning' must be a text"),
    ],
)
def test_resolved_meaning_is_checked(value: object, message: str) -> None:
    assert_refused(resolved_json(meaning=value), message)


@pytest.mark.parametrize(
    ("value", "message"),
    [
        (MISSING, "'sentence_meaning' is missing"),
        (None, "'sentence_meaning' is missing"),
        (3, "'sentence_meaning' must be a text"),
        ({"text": "x"}, "'sentence_meaning' must be a text"),
    ],
)
def test_resolved_sentence_meaning_is_checked(
    value: object, message: str
) -> None:
    assert_refused(resolved_json(sentence_meaning=value), message)


@pytest.mark.parametrize(
    ("value", "message"),
    [
        (MISSING, "'sense_numbers' is missing"),
        (None, "'sense_numbers' is missing"),
        ("12", "'sense_numbers' must be a list of numbers"),
        (1, "'sense_numbers' must be a list of numbers"),
        ({"1": 3}, "'sense_numbers' must be a list of numbers"),
        (["1", "3"], "'sense_numbers' must hold numbers"),
        ([1, True], "'sense_numbers' must hold numbers"),
        ([1.0], "'sense_numbers' must hold numbers"),
    ],
)
def test_resolved_sense_numbers_are_checked(
    value: object, message: str
) -> None:
    assert_refused(resolved_json(sense_numbers=value), message)


def test_resolved_sense_numbers_must_not_be_empty() -> None:
    # A resolved word always has at least one sense.
    assert_refused(
        resolved_json(sense_numbers=[]),
        "'sense_numbers' must hold at least one sense number",
    )


def test_resolved_one_sense_number_is_enough() -> None:
    data = resolved_json(sense_numbers=[3])
    assert Resolved.from_dict(data).sense_numbers == (3,)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("pitch_type", 2),
        ("own_meaning", False),
        ("own_meaning", None),
        ("Reading", "のぼる"),
        ("entry_ID", NOBORU_ID),
    ],
)
def test_resolved_from_dict_refuses_an_unknown_key(
    key: str, value: object
) -> None:
    data = {**resolved_json(), key: value}
    assert_refused(data, f"unknown key {key!r}")


def test_resolved_from_dict_names_every_unknown_key() -> None:
    data = {**resolved_json(), "pitch_type": 2, "own_meaning": False}
    with pytest.raises(InvalidResolvedError) as raised:
        Resolved.from_dict(data)
    message = str(raised.value)
    assert "unknown keys" in message
    assert "'own_meaning'" in message
    assert "'pitch_type'" in message


def test_resolved_from_dict_accepts_every_known_key_at_once() -> None:
    data = resolved_json()
    assert set(data) == {
        "user_input",
        "entry_id",
        "reading",
        "meaning",
        "sentence_meaning",
        "sense_numbers",
        "manual_downstep",
    }
    assert Resolved.from_dict(data).to_dict() == data


def test_resolve_result_from_dict_checks_the_resolved_object() -> None:
    data = {"status": "resolved", "resolved": resolved_json(entry_id="1")}
    with pytest.raises(InvalidResolvedError, match="'entry_id'"):
        ResolveResult.from_dict(data)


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
            ResolveResult.resolved_as(multi_sense_resolved()),
            {
                "status": "resolved",
                "resolved": multi_sense_resolved().to_dict(),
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
