"""Plain-data types of the decision interface (design doc 4.4).

Every type is a frozen dataclass with to_dict() and from_dict(). The
dicts use only JSON types (objects, lists, strings, numbers, booleans
and null), so json.dumps(value.to_dict()) is the payload of 4.4.

- Choices: what the user chose so far for one word.
- Decision: the next question for the user, with its options
  (entries, readings, senses or existing notes).
- Resolved: the finished resolution of one word.
- ResolveResult: what one call of the resolver returns.

The JMdict entry id is a string in the lookup modules, as the file
stores it. Here it is an int, because 4.4 sends it as a number.
"""

from dataclasses import dataclass, replace
from enum import Enum
from typing import Any

JsonObject = dict[str, Any]

# A sense choice is one or more sense numbers, or a meaning the user
# typed. A sentence sense is one number.
SenseNumbers = tuple[int, ...]

# The separator between the glosses of one sense (design doc 5.1).
GLOSS_SEPARATOR = "; "

# The separator between the senses of a multi-sense card. It replaces
# "; " between senses (decided in task 10), so a Meaning field can be
# split back into its senses: no gloss of JMdict 3.6.2 contains " / ",
# while 871 senses have a gloss that contains "; ".
SENSE_SEPARATOR = " / "


class InvalidChoicesError(ValueError):
    """Choices, or a payload that carries them, do not fit.

    The resolver raises it for choices that do not fit the word's
    decisions, and the from-JSON readers raise it for a value of the
    wrong type, so a server route maps one error to a 4xx reply.
    """


class DecisionKind(Enum):
    """The kinds of decision, in the order they are asked.

    Design doc 4.4 also names `pitch`. It belongs to a later task and
    is not listed yet.
    """

    ENTRY = "entry"
    READING = "reading"
    SENSE = "sense"
    DUPLICATE = "duplicate"
    SENSE_FOR_SENTENCE = "sense_for_sentence"


# The fixed order of the decisions for one word. The duplicate check
# comes right after the sense choice, so a word the user skips there
# costs no sentence-sense question.
DECISION_ORDER: tuple[DecisionKind, ...] = (
    DecisionKind.ENTRY,
    DecisionKind.READING,
    DecisionKind.SENSE,
    DecisionKind.DUPLICATE,
    DecisionKind.SENSE_FOR_SENTENCE,
)


class Extra(Enum):
    """The choices a decision offers besides its options."""

    SKIP = "skip"
    OWN_MEANING = "own_meaning"
    CONTINUE = "continue"
    BACK = "back"


class DuplicateChoice(Enum):
    """The user's choice at the duplicate prompt, when it is stored.

    Skip ends the word and is stored as the skip marker instead.
    """

    CONTINUE = "continue"


class Status(Enum):
    """The status of a resolve call (design doc 4.4)."""

    NEEDS_DECISION = "needs_decision"
    RESOLVED = "resolved"
    NO_MATCH = "no_match"
    SKIPPED = "skipped"


# ---------------------------------------------------------------------
# Choices
# ---------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Choices:
    """The choices the user made so far for one word.

    Only the user's own choices are stored. A choice the resolver
    made automatically (one entry, one reading, one sense) is worked
    out again on every call, so it never appears here.

    The sense choice is either `senses` (one or more sense numbers)
    or `own_meaning` (a meaning the user typed, stored without the
    whitespace around it), never both.
    `duplicate` holds "continue" once the user chose to make the card
    despite a duplicate. `skipped_at` is the skip marker: the kind of
    the decision the user skipped.
    """

    entry_id: int | None = None
    reading: str | None = None
    senses: SenseNumbers | None = None
    own_meaning: str | None = None
    duplicate: DuplicateChoice | None = None
    sentence_sense: int | None = None
    skipped_at: DecisionKind | None = None

    def __post_init__(self) -> None:
        """Remove the whitespace around an own meaning.

        Done here, so the text is stripped whichever route it took:
        an answer, from_dict() on the stateless route, or a direct
        construction. A meaning that is blank becomes "", which the
        resolver refuses.
        """
        if self.own_meaning is not None:
            # The dataclass is frozen, so the field is set this way.
            object.__setattr__(self, "own_meaning", self.own_meaning.strip())

    def choice_for(self, kind: DecisionKind) -> object:
        """Return the stored choice for one kind, or None.

        For the sense kind, that is the sense numbers or the own
        meaning, whichever is set.
        """
        if kind is DecisionKind.ENTRY:
            return self.entry_id
        if kind is DecisionKind.READING:
            return self.reading
        if kind is DecisionKind.SENSE:
            if self.senses is not None:
                return self.senses
            return self.own_meaning
        if kind is DecisionKind.DUPLICATE:
            return self.duplicate
        return self.sentence_sense

    def has_user_choice(self) -> bool:
        """Return True when the user made at least one choice.

        A skip marker counts as a choice, because it was the user's.
        """
        made = [self.choice_for(kind) for kind in DECISION_ORDER]
        made.append(self.skipped_at)
        return any(choice is not None for choice in made)

    def without(self, kind: DecisionKind) -> "Choices":
        """Return a copy with the choice for one kind removed."""
        if kind is DecisionKind.ENTRY:
            return replace(self, entry_id=None)
        if kind is DecisionKind.READING:
            return replace(self, reading=None)
        if kind is DecisionKind.SENSE:
            return replace(self, senses=None, own_meaning=None)
        if kind is DecisionKind.DUPLICATE:
            return replace(self, duplicate=None)
        return replace(self, sentence_sense=None)

    def to_dict(self) -> JsonObject:
        """Return the choices as a JSON object.

        Only the choices that were made appear as keys, so empty
        Choices give an empty object.
        """
        result: JsonObject = {}
        if self.entry_id is not None:
            result["entry_id"] = self.entry_id
        if self.reading is not None:
            result["reading"] = self.reading
        if self.senses is not None:
            result["senses"] = list(self.senses)
        if self.own_meaning is not None:
            result["own_meaning"] = self.own_meaning
        if self.duplicate is not None:
            result["duplicate"] = self.duplicate.value
        if self.sentence_sense is not None:
            result["sentence_sense"] = self.sentence_sense
        if self.skipped_at is not None:
            result["skipped_at"] = self.skipped_at.value
        return result

    @classmethod
    def from_dict(cls, data: JsonObject) -> "Choices":
        """Build Choices from the object to_dict() returns.

        A missing key, or null, means the choice was not made. A value
        of the wrong type raises InvalidChoicesError: the object comes
        from a client of the stateless server route, so nothing in it
        is trusted.
        """
        if not isinstance(data, dict):
            message = f"the choices must be an object, not {data!r}"
            raise InvalidChoicesError(message)
        return cls(
            entry_id=optional_number(data, "entry_id"),
            reading=optional_text(data, "reading"),
            senses=optional_numbers(data, "senses"),
            own_meaning=optional_text(data, "own_meaning"),
            duplicate=optional_member(data, "duplicate", DuplicateChoice),
            sentence_sense=optional_number(data, "sentence_sense"),
            skipped_at=optional_member(data, "skipped_at", DecisionKind),
        )


# ---------------------------------------------------------------------
# Reading checked values from JSON
# ---------------------------------------------------------------------


def is_number(value: object) -> bool:
    """Return True for an int that is not a bool.

    bool is a subclass of int, so true would otherwise read as 1.
    """
    return isinstance(value, int) and not isinstance(value, bool)


def optional_number(data: JsonObject, key: str) -> int | None:
    """Return the number under the key, or None when it is absent."""
    value = data.get(key)
    if value is None:
        return None
    if not is_number(value):
        message = f"{key!r} must be a number, not {value!r}"
        raise InvalidChoicesError(message)
    return value


def optional_text(data: JsonObject, key: str) -> str | None:
    """Return the text under the key, or None when it is absent."""
    value = data.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        message = f"{key!r} must be a text, not {value!r}"
        raise InvalidChoicesError(message)
    return value


def optional_numbers(data: JsonObject, key: str) -> SenseNumbers | None:
    """Return the list of numbers under the key as a tuple, or None.

    Only a JSON list is accepted: a text such as "12" would otherwise
    become ("1", "2").
    """
    value = data.get(key)
    if value is None:
        return None
    if not isinstance(value, list):
        message = f"{key!r} must be a list of numbers, not {value!r}"
        raise InvalidChoicesError(message)
    for item in value:
        if not is_number(item):
            message = f"{key!r} must hold numbers, not {item!r}"
            raise InvalidChoicesError(message)
    return tuple(value)


def optional_member[EnumType: Enum](
    data: JsonObject, key: str, enum_type: type[EnumType]
) -> EnumType | None:
    """Return the member the text under the key names, or None."""
    value = optional_text(data, key)
    if value is None:
        return None
    known = [member.value for member in enum_type]
    if value not in known:
        message = f"{key!r} must be one of {known}, not {value!r}"
        raise InvalidChoicesError(message)
    return enum_type(value)


# ---------------------------------------------------------------------
# Options
# ---------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class EntryOption:
    """One line of the entry prompt (design doc 4.2).

    `written_forms` are the entry's kanji texts (empty for a kana-only
    entry), `readings` are the readings the reading prompt would
    offer for this entry, `first_gloss` is the first gloss of the
    first listed sense, and `common` marks a common entry.
    """

    entry_id: int
    written_forms: tuple[str, ...]
    readings: tuple[str, ...]
    first_gloss: str
    common: bool

    @property
    def value(self) -> int:
        """Return what a user's answer names: the entry id."""
        return self.entry_id

    def to_dict(self) -> JsonObject:
        """Return the option as a JSON object."""
        return {
            "entry_id": self.entry_id,
            "written_forms": list(self.written_forms),
            "readings": list(self.readings),
            "first_gloss": self.first_gloss,
            "common": self.common,
        }

    @classmethod
    def from_dict(cls, data: JsonObject) -> "EntryOption":
        """Build the option from the object to_dict() returns."""
        return cls(
            entry_id=data["entry_id"],
            written_forms=tuple(data["written_forms"]),
            readings=tuple(data["readings"]),
            first_gloss=data["first_gloss"],
            common=data["common"],
        )


@dataclass(frozen=True, slots=True)
class ReadingOption:
    """One reading at the reading prompt."""

    reading: str

    @property
    def value(self) -> str:
        """Return what a user's answer names: the reading text."""
        return self.reading

    def to_dict(self) -> JsonObject:
        """Return the option as a JSON object."""
        return {"reading": self.reading}

    @classmethod
    def from_dict(cls, data: JsonObject) -> "ReadingOption":
        """Build the option from the object to_dict() returns."""
        return cls(reading=data["reading"])


@dataclass(frozen=True, slots=True)
class SenseOption:
    """One sense at the sense or sentence-sense prompt.

    `number` is the dictionary's sense number, so a filtered list
    can skip numbers.
    """

    number: int
    glosses: tuple[str, ...]

    @property
    def value(self) -> int:
        """Return what a user's answer names: the sense number."""
        return self.number

    @property
    def meaning(self) -> str:
        """Return the glosses joined as the Meaning field joins them."""
        return GLOSS_SEPARATOR.join(self.glosses)

    def to_dict(self) -> JsonObject:
        """Return the option as a JSON object."""
        return {"number": self.number, "glosses": list(self.glosses)}

    @classmethod
    def from_dict(cls, data: JsonObject) -> "SenseOption":
        """Build the option from the object to_dict() returns."""
        return cls(number=data["number"], glosses=tuple(data["glosses"]))


@dataclass(frozen=True, slots=True)
class DuplicateOption:
    """One existing note at the duplicate prompt (design doc 4.6).

    `note_id` is the Anki note id, or None for a card made earlier
    in this run (`this_run` is then True). `meaning` is the note's
    Meaning field as plain text: the HTML escaping Anki stores is
    undone, as for every other text in a decision.
    The options are shown, not chosen: the answer is skip or
    continue.
    """

    note_id: int | None
    expression: str
    reading: str
    meaning: str
    this_run: bool

    @property
    def value(self) -> int | None:
        """Return the note id, which names the option."""
        return self.note_id

    def to_dict(self) -> JsonObject:
        """Return the option as a JSON object."""
        return {
            "note_id": self.note_id,
            "expression": self.expression,
            "reading": self.reading,
            "meaning": self.meaning,
            "this_run": self.this_run,
        }

    @classmethod
    def from_dict(cls, data: JsonObject) -> "DuplicateOption":
        """Build the option from the object to_dict() returns."""
        return cls(
            note_id=data["note_id"],
            expression=data["expression"],
            reading=data["reading"],
            meaning=data["meaning"],
            this_run=data["this_run"],
        )


Option = EntryOption | ReadingOption | SenseOption | DuplicateOption

# The option type each decision kind lists.
OPTION_TYPE_FOR_KIND: dict[DecisionKind, type[Option]] = {
    DecisionKind.ENTRY: EntryOption,
    DecisionKind.READING: ReadingOption,
    DecisionKind.SENSE: SenseOption,
    DecisionKind.DUPLICATE: DuplicateOption,
    DecisionKind.SENSE_FOR_SENTENCE: SenseOption,
}

# The value a `suggested` field can hold: an entry id or a sense
# number, a reading, or several sense numbers.
Suggestion = int | str | SenseNumbers


# ---------------------------------------------------------------------
# Decision
# ---------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Decision:
    """One question for the user (design doc 4.4).

    `suggested` names the option an LLM picked (subtitle import
    only). It is left out of the JSON when it is None.
    """

    kind: DecisionKind
    options: tuple[Option, ...]
    allow_multiple: bool
    extras: tuple[Extra, ...]
    suggested: Suggestion | None = None

    def option_values(self) -> list[object]:
        """Return the value of each option, in order."""
        return [option.value for option in self.options]

    def to_dict(self) -> JsonObject:
        """Return the decision as a JSON object."""
        result: JsonObject = {
            "kind": self.kind.value,
            "options": [option.to_dict() for option in self.options],
            "allow_multiple": self.allow_multiple,
            "extras": [extra.value for extra in self.extras],
        }
        if self.suggested is not None:
            result["suggested"] = suggestion_to_json(self.suggested)
        return result

    @classmethod
    def from_dict(cls, data: JsonObject) -> "Decision":
        """Build the decision from the object to_dict() returns."""
        kind = DecisionKind(data["kind"])
        option_type = OPTION_TYPE_FOR_KIND[kind]
        suggested = data.get("suggested")
        return cls(
            kind=kind,
            options=tuple(
                option_type.from_dict(option) for option in data["options"]
            ),
            allow_multiple=data["allow_multiple"],
            extras=tuple(Extra(extra) for extra in data["extras"]),
            suggested=(
                None if suggested is None else suggestion_from_json(suggested)
            ),
        )


def suggestion_to_json(suggested: Suggestion) -> object:
    """Return a suggestion as JSON: a tuple becomes a list."""
    if isinstance(suggested, tuple):
        return list(suggested)
    return suggested


def suggestion_from_json(suggested: object) -> Suggestion:
    """Return a suggestion read from JSON: a list becomes a tuple.

    A suggestion is a number (not a boolean, which would read as 1),
    a text, or a list of numbers. Anything else raises
    InvalidChoicesError.
    """
    if isinstance(suggested, list):
        for item in suggested:
            if not is_number(item):
                message = f"a suggestion list must hold numbers, not {item!r}"
                raise InvalidChoicesError(message)
        return tuple(suggested)
    is_bool = isinstance(suggested, bool)
    if not is_bool and isinstance(suggested, (int, str)):
        return suggested
    message = f"a suggestion must be a number, a text or a list: {suggested!r}"
    raise InvalidChoicesError(message)


# ---------------------------------------------------------------------
# Resolved
# ---------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Resolved:
    """The finished resolution of one word (design doc 4.4).

    `user_input` is the typed form, or the stem when a する or な was
    stripped. `meaning` holds the selected senses in dictionary
    order, each sense's glosses joined by "; " and the senses joined
    by " / " (SENSE_SEPARATOR).
    `sentence_meaning` holds the glosses of the sentence sense. With
    an own meaning, both hold the entered text, `sense_numbers` is
    empty and `own_meaning` is True.

    The pitch and notes fields of 4.4 are added in slice 2.
    """

    user_input: str
    entry_id: int
    reading: str
    meaning: str
    sentence_meaning: str
    sense_numbers: SenseNumbers
    own_meaning: bool

    def to_dict(self) -> JsonObject:
        """Return the resolution as a JSON object."""
        return {
            "user_input": self.user_input,
            "entry_id": self.entry_id,
            "reading": self.reading,
            "meaning": self.meaning,
            "sentence_meaning": self.sentence_meaning,
            "sense_numbers": list(self.sense_numbers),
            "own_meaning": self.own_meaning,
        }

    @classmethod
    def from_dict(cls, data: JsonObject) -> "Resolved":
        """Build the resolution from the object to_dict() returns."""
        return cls(
            user_input=data["user_input"],
            entry_id=data["entry_id"],
            reading=data["reading"],
            meaning=data["meaning"],
            sentence_meaning=data["sentence_meaning"],
            sense_numbers=tuple(data["sense_numbers"]),
            own_meaning=data["own_meaning"],
        )


# ---------------------------------------------------------------------
# ResolveResult
# ---------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ResolveResult:
    """What one resolve call returns (design doc 4.4).

    Exactly one payload field is set, the one that belongs to the
    status: `decision` for needs_decision, `resolved` for resolved,
    `word` (the typed word) for no_match, and `stage` (the kind of
    the skipped decision) for skipped. Build one with the class
    methods, which set the status and the payload together.
    """

    status: Status
    decision: Decision | None = None
    resolved: Resolved | None = None
    word: str | None = None
    stage: DecisionKind | None = None

    def __post_init__(self) -> None:
        """Check that the payload matches the status."""
        expected_name = PAYLOAD_NAME_FOR_STATUS[self.status]
        for name in PAYLOAD_NAMES:
            is_set = getattr(self, name) is not None
            if is_set != (name == expected_name):
                message = (
                    f"a {self.status.value} result carries "
                    f"{expected_name!r} and no other payload"
                )
                raise ValueError(message)

    @classmethod
    def needs_decision(cls, decision: Decision) -> "ResolveResult":
        """Return a result that asks the user a decision."""
        return cls(status=Status.NEEDS_DECISION, decision=decision)

    @classmethod
    def resolved_as(cls, resolved: Resolved) -> "ResolveResult":
        """Return a result for a finished resolution."""
        return cls(status=Status.RESOLVED, resolved=resolved)

    @classmethod
    def no_match(cls, word: str) -> "ResolveResult":
        """Return a result for a word that matched nothing."""
        return cls(status=Status.NO_MATCH, word=word)

    @classmethod
    def skipped(cls, stage: DecisionKind) -> "ResolveResult":
        """Return a result for a word the user skipped."""
        return cls(status=Status.SKIPPED, stage=stage)

    def to_dict(self) -> JsonObject:
        """Return the result as a JSON object."""
        result: JsonObject = {"status": self.status.value}
        if self.decision is not None:
            result["decision"] = self.decision.to_dict()
        if self.resolved is not None:
            result["resolved"] = self.resolved.to_dict()
        if self.word is not None:
            result["word"] = self.word
        if self.stage is not None:
            result["stage"] = self.stage.value
        return result

    @classmethod
    def from_dict(cls, data: JsonObject) -> "ResolveResult":
        """Build the result from the object to_dict() returns."""
        status = Status(data["status"])
        if status is Status.NEEDS_DECISION:
            return cls.needs_decision(Decision.from_dict(data["decision"]))
        if status is Status.RESOLVED:
            return cls.resolved_as(Resolved.from_dict(data["resolved"]))
        if status is Status.NO_MATCH:
            return cls.no_match(data["word"])
        return cls.skipped(DecisionKind(data["stage"]))


# The payload fields of a ResolveResult, and the one each status
# carries.
PAYLOAD_NAMES = ("decision", "resolved", "word", "stage")
PAYLOAD_NAME_FOR_STATUS: dict[Status, str] = {
    Status.NEEDS_DECISION: "decision",
    Status.RESOLVED: "resolved",
    Status.NO_MATCH: "word",
    Status.SKIPPED: "stage",
}
