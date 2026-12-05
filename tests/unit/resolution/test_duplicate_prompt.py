"""Tests for the duplicate prompt in the resolver and the driver (4.6).

The words come from the pinned extract: 登る, 昇る, 上る, 開く, 勉強する
and 美味しい. Made-up files (tests/support/made_up_jmdict) cover a gloss
with "&" (the R&D case) and 甲, an entry decision followed by an
automatic sense, for the back test.
"""

import json
from pathlib import Path

import pytest
from support.made_up_jmdict import build, entry, sense
from support.scripted_front_end import ScriptedFrontEnd, ScriptError
from support.stub_deck_mirror import EMPTY_DECK, StubDeckMirror

from jido.lookup.index import LookupIndexes
from jido.resolution.decisions import (
    Choices,
    Decision,
    DecisionKind,
    DuplicateChoice,
    DuplicateOption,
    Extra,
    Resolved,
    ResolveResult,
    Status,
)
from jido.resolution.driver import (
    Answer,
    AnswerError,
    apply_answer,
    resolve_word,
)
from jido.resolution.duplicates import DeckLookup, RunCards, combine_lookups
from jido.resolution.resolver import InvalidChoicesError, go_back, resolve

ENTRY = DecisionKind.ENTRY
READING = DecisionKind.READING
SENSE = DecisionKind.SENSE
DUPLICATE = DecisionKind.DUPLICATE
SENTENCE = DecisionKind.SENSE_FOR_SENTENCE

NOBORU_ID = 1352570
HIRAKU_ID = 1202440
AKU_ID = 1586270

SENSE_1 = "to ascend; to go up; to climb"
SENSE_2 = "to ascend (as a natural process, e.g. the Sun); to rise"
SENSE_3 = "to go to (the capital)"
SENSE_4 = "to be promoted"

# Made-up ids.
RND_ID = 9300001  # 研開 / けんかい: "R&D" and "lab"
KOU_ID = 9300002  # 甲 / こう: one sense
KINOE_ID = 9300003  # 甲 / きのえ: one sense


@pytest.fixture
def indexes(jmdict_extract_indexes: LookupIndexes) -> LookupIndexes:
    return jmdict_extract_indexes


@pytest.fixture
def made_up(tmp_path: Path) -> LookupIndexes:
    return build(
        tmp_path,
        [
            entry(
                str(RND_ID),
                ["研開"],
                ["けんかい"],
                [sense(["R&D"]), sense(["lab"])],
            ),
            entry(str(KOU_ID), ["甲"], ["こう"], [sense(["shell"])]),
            entry(
                str(KINOE_ID),
                ["甲"],
                ["きのえ"],
                [sense(["first sign of the calendar"])],
            ),
        ],
    )


def deck(*rows: tuple[int, str, str, str]) -> StubDeckMirror:
    return StubDeckMirror.from_rows(list(rows))


def decision_of(result: ResolveResult) -> Decision:
    assert result.status is Status.NEEDS_DECISION, result
    assert result.decision is not None
    return result.decision


def resolved_of(result: ResolveResult) -> Resolved:
    assert result.status is Status.RESOLVED, result
    assert result.resolved is not None
    return result.resolved


def kinds(front_end: ScriptedFrontEnd) -> list[DecisionKind]:
    return [decision.kind for decision in front_end.asked]


def run(
    word: str,
    indexes: LookupIndexes,
    answers: list[Answer],
    lookup: DeckLookup = EMPTY_DECK,
    run_cards: RunCards | None = None,
    regenerating_note_id: int | None = None,
) -> tuple[ResolveResult, ScriptedFrontEnd]:
    front_end = ScriptedFrontEnd(answers)
    result = resolve_word(
        word, indexes, front_end, lookup, run_cards, regenerating_note_id
    )
    assert front_end.unused == []
    return result, front_end


def choose(kind: DecisionKind, value: object) -> Answer:
    return Answer.choose(kind, value)  # type: ignore[arg-type]


# ---------------------------------------------------------------------
# Golden examples (design doc 14.1)
# ---------------------------------------------------------------------


def test_duplicate_word_raises_the_prompt(indexes: LookupIndexes) -> None:
    lookup = deck((101, "登る", "のぼる", SENSE_1))
    decision = decision_of(resolve("登る", Choices(), indexes, lookup))
    assert decision.kind is DUPLICATE
    assert decision.options == (
        DuplicateOption(101, "登る", "のぼる", SENSE_1, this_run=False),
    )
    assert decision.allow_multiple is False
    assert decision.extras == (Extra.SKIP, Extra.CONTINUE)


def test_hiraku_against_an_aku_note_is_no_duplicate(
    indexes: LookupIndexes,
) -> None:
    lookup = deck((102, "開く", "あく", "to open (e.g. doors)"))
    result, front_end = run(
        "開く",
        indexes,
        [choose(ENTRY, HIRAKU_ID), choose(SENSE, (1,))],
        lookup,
    )
    assert DUPLICATE not in kinds(front_end)
    assert resolved_of(result).reading == "ひらく"


def test_aku_against_an_aku_note_is_a_duplicate(
    indexes: LookupIndexes,
) -> None:
    lookup = deck((102, "開く", "あく", "to open (e.g. doors)"))
    result, front_end = run(
        "開く",
        indexes,
        [choose(ENTRY, AKU_ID), choose(SENSE, (1,)), Answer.skip()],
        lookup,
    )
    assert kinds(front_end) == [ENTRY, SENSE, DUPLICATE]
    assert result == ResolveResult.skipped(DUPLICATE)


def test_other_jmdict_sense_is_no_duplicate(indexes: LookupIndexes) -> None:
    # 昇る sense 2 against an existing sense 4 note.
    lookup = deck((103, "昇る", "のぼる", SENSE_4))
    result = resolve("昇る", Choices(senses=(2,)), indexes, lookup)
    assert resolved_of(result).sense_numbers == (2,)


def test_same_jmdict_sense_is_a_duplicate(indexes: LookupIndexes) -> None:
    lookup = deck((103, "昇る", "のぼる", SENSE_4))
    result = resolve("昇る", Choices(senses=(4,)), indexes, lookup)
    assert decision_of(result).kind is DUPLICATE


def test_free_text_meaning_is_shown_in_the_prompt(
    indexes: LookupIndexes,
) -> None:
    lookup = deck((104, "登る", "のぼる", "climb (a mountain) &amp; hike"))
    decision = decision_of(resolve("登る", Choices(), indexes, lookup))
    assert decision.kind is DUPLICATE
    # The meaning is shown as plain text, unescaped (task 10b).
    assert decision.options[0] == DuplicateOption(
        104, "登る", "のぼる", "climb (a mountain) & hike", this_run=False
    )


def test_word_repeated_in_one_run(indexes: LookupIndexes) -> None:
    run_cards = RunCards()
    first, first_front_end = run("登る", indexes, [], run_cards=run_cards)
    assert first_front_end.asked == []
    assert resolved_of(first).meaning == SENSE_1

    second, second_front_end = run(
        "登る", indexes, [Answer.skip()], run_cards=run_cards
    )
    assert kinds(second_front_end) == [DUPLICATE]
    assert second_front_end.asked[0].options == (
        DuplicateOption(None, "登る", "のぼる", SENSE_1, this_run=True),
    )
    assert second == ResolveResult.skipped(DUPLICATE)


def test_skipped_word_is_not_added_to_the_run(indexes: LookupIndexes) -> None:
    run_cards = RunCards()
    run("登る", indexes, [], run_cards=run_cards)
    run("登る", indexes, [Answer.skip()], run_cards=run_cards)
    # Only the first card was made.
    assert len(run_cards.notes) == 1
    run("登る", indexes, [Answer.continue_anyway()], run_cards=run_cards)
    assert len(run_cards.notes) == 2


def test_other_expression_of_the_entry_is_no_duplicate(
    indexes: LookupIndexes,
) -> None:
    # 上る sense 1 is the same sense as 登る sense 1, but the
    # expression differs, so it is a new card.
    run_cards = RunCards()
    run("登る", indexes, [], run_cards=run_cards)
    result, front_end = run(
        "上る",
        indexes,
        [choose(ENTRY, NOBORU_ID), choose(SENSE, (1,))],
        run_cards=run_cards,
    )
    assert DUPLICATE not in kinds(front_end)
    assert resolved_of(result).user_input == "上る"


def test_without_run_cards_a_word_meets_the_deck_only(
    indexes: LookupIndexes,
) -> None:
    run("登る", indexes, [])
    _, front_end = run("登る", indexes, [])
    assert front_end.asked == []


def test_stripped_suffix_is_compared_as_the_stem(
    indexes: LookupIndexes,
) -> None:
    lookup = deck((105, "勉強", "べんきょう", "study"))
    decision = decision_of(
        resolve("勉強する", Choices(senses=(1,)), indexes, lookup)
    )
    assert decision.kind is DUPLICATE
    lookup = deck((105, "勉強する", "べんきょう", "study"))
    resolve_result = resolve("勉強する", Choices(senses=(1,)), indexes, lookup)
    assert resolved_of(resolve_result).user_input == "勉強"


def test_kana_input_is_compared_as_typed(indexes: LookupIndexes) -> None:
    sense_1 = "good(-tasting); nice; delicious; tasty"
    lookup = deck(
        (106, "美味しい", "おいしい", sense_1),
        (107, "おいしい", "おいしい", sense_1),
    )
    decision = decision_of(
        resolve("おいしい", Choices(senses=(1,)), indexes, lookup)
    )
    assert decision.option_values() == [107]


# ---------------------------------------------------------------------
# Regeneration
# ---------------------------------------------------------------------


def test_note_under_regeneration_is_ignored(indexes: LookupIndexes) -> None:
    lookup = deck((201, "登る", "のぼる", SENSE_1))
    result = resolve(
        "登る", Choices(), indexes, lookup, regenerating_note_id=201
    )
    assert resolved_of(result).meaning == SENSE_1


def test_other_note_still_raises_the_prompt(indexes: LookupIndexes) -> None:
    lookup = deck(
        (201, "登る", "のぼる", SENSE_1),
        (202, "登る", "のぼる", SENSE_1),
    )
    decision = decision_of(
        resolve("登る", Choices(), indexes, lookup, regenerating_note_id=201)
    )
    assert decision.option_values() == [202]


def test_resolve_word_passes_the_regenerating_note(
    indexes: LookupIndexes,
) -> None:
    lookup = deck((201, "登る", "のぼる", SENSE_1))
    result, front_end = run("登る", indexes, [], lookup, None, 201)
    assert front_end.asked == []
    assert resolved_of(result).entry_id == NOBORU_ID


# ---------------------------------------------------------------------
# HTML, multi-sense cards and own meanings
# ---------------------------------------------------------------------


def test_escaped_meaning_is_shown_as_plain_text(
    made_up: LookupIndexes,
) -> None:
    lookup = deck((302, "研開", "けんかい", "R&amp;D"))
    decision = decision_of(
        resolve("研開", Choices(senses=(1,)), made_up, lookup)
    )
    # The comparison matched the stored R&amp;D with the sense R&D,
    # and the prompt shows the plain text.
    assert decision.kind is DUPLICATE
    assert decision.options == (
        DuplicateOption(302, "研開", "けんかい", "R&D", this_run=False),
    )


def test_escaped_meaning_json_round_trip(made_up: LookupIndexes) -> None:
    lookup = deck((302, "研開", "けんかい", "R&amp;D"))
    result = resolve("研開", Choices(senses=(1,)), made_up, lookup)
    data = result.to_dict()
    assert data["decision"]["options"][0]["meaning"] == "R&D"
    text = json.dumps(data, ensure_ascii=False)
    assert "&amp;" not in text
    assert ResolveResult.from_dict(json.loads(text)) == result


@pytest.mark.parametrize(
    ("stored", "shown"),
    [
        ("&lt;b&gt;bold&lt;/b&gt;", "<b>bold</b>"),
        ("&quot;yes&quot; &amp; &#39;no&#39;", "\"yes\" & 'no'"),
        ("to climb; to hike", "to climb; to hike"),  # nothing to undo
    ],
)
def test_other_escapes_are_undone(
    indexes: LookupIndexes, stored: str, shown: str
) -> None:
    lookup = deck((303, "登る", "のぼる", stored))
    decision = decision_of(resolve("登る", Choices(), indexes, lookup))
    assert decision.options[0].meaning == shown  # type: ignore[union-attr]


def test_html_escaped_meaning_matches(made_up: LookupIndexes) -> None:
    lookup = deck((301, "研開", "けんかい", "R&amp;D"))
    decision = decision_of(
        resolve("研開", Choices(senses=(1,)), made_up, lookup)
    )
    assert decision.kind is DUPLICATE
    result = resolve("研開", Choices(senses=(2,)), made_up, lookup)
    assert resolved_of(result).meaning == "lab"


def test_new_senses_including_the_existing_sense(
    indexes: LookupIndexes,
) -> None:
    lookup = deck((302, "上る", "のぼる", SENSE_3))
    choices = Choices(entry_id=NOBORU_ID, senses=(1, 3))
    assert decision_of(resolve("上る", choices, indexes, lookup)).kind is (
        DUPLICATE
    )


def test_new_senses_not_including_the_existing_sense(
    indexes: LookupIndexes,
) -> None:
    lookup = deck((302, "上る", "のぼる", SENSE_3))
    choices = Choices(entry_id=NOBORU_ID, senses=(1, 2))
    # No duplicate, so the next decision is the sentence sense.
    assert decision_of(resolve("上る", choices, indexes, lookup)).kind is (
        SENTENCE
    )


@pytest.mark.parametrize(
    ("senses", "is_duplicate"),
    [((2,), True), ((5,), False), ((2, 5), True), ((1, 5), False)],
)
def test_existing_card_made_from_two_senses(
    indexes: LookupIndexes, senses: tuple[int, ...], is_duplicate: bool
) -> None:
    lookup = deck((303, "上る", "のぼる", f"{SENSE_2} / {SENSE_3}"))
    choices = Choices(entry_id=NOBORU_ID, senses=senses)
    result = resolve("上る", choices, indexes, lookup)
    asks_duplicate = (
        result.decision is not None and result.decision.kind is DUPLICATE
    )
    assert asks_duplicate is is_duplicate


@pytest.mark.parametrize(
    "lookup",
    [
        EMPTY_DECK,
        StubDeckMirror.from_rows([(304, "昇る", "のぼる", SENSE_4)]),
        StubDeckMirror.from_rows([(305, "昇る", "のぼる", "free text")]),
    ],
    ids=["no note", "sense note", "free text"],
)
def test_selection_order_does_not_change_the_card(
    indexes: LookupIndexes, lookup: StubDeckMirror
) -> None:
    def card(senses: tuple[int, ...]) -> tuple[ResolveResult, Resolved]:
        first = resolve("昇る", Choices(senses=senses), indexes, lookup)
        decided = Choices(
            senses=senses,
            duplicate=(
                None
                if first.status is not Status.NEEDS_DECISION
                or first.decision is None
                or first.decision.kind is not DUPLICATE
                else DuplicateChoice.CONTINUE
            ),
            sentence_sense=2,
        )
        final = resolve("昇る", decided, indexes, lookup)
        return first, resolved_of(final)

    first_24, card_24 = card((2, 4))
    first_42, card_42 = card((4, 2))
    assert first_24 == first_42
    assert card_24 == card_42
    assert card_24.meaning == f"{SENSE_2} / {SENSE_4}"


def test_partial_sense_text_counts_as_free_text(
    indexes: LookupIndexes,
) -> None:
    lookup = deck((306, "上る", "のぼる", "to ascend; to go up"))
    choices = Choices(entry_id=NOBORU_ID, senses=(5,))
    assert decision_of(resolve("上る", choices, indexes, lookup)).kind is (
        DUPLICATE
    )


@pytest.mark.parametrize(
    ("existing", "is_duplicate"),
    [
        ("to climb the ranks", True),  # the same typed text
        (SENSE_4, False),  # a sense of the entry
        (f"{SENSE_2} / {SENSE_4}", False),  # senses of the entry
        ("to go up in the world", True),  # other free text
    ],
)
def test_own_meaning(
    indexes: LookupIndexes, existing: str, is_duplicate: bool
) -> None:
    lookup = deck((401, "昇る", "のぼる", existing))
    result, front_end = run(
        "昇る",
        indexes,
        [Answer.own_meaning("to climb the ranks")]
        + ([Answer.continue_anyway()] if is_duplicate else []),
        lookup,
    )
    expected = [SENSE, DUPLICATE] if is_duplicate else [SENSE]
    assert kinds(front_end) == expected
    resolved = resolved_of(result)
    assert resolved.own_meaning is True
    assert resolved.meaning == "to climb the ranks"


def test_own_meaning_repeated_in_one_run(indexes: LookupIndexes) -> None:
    run_cards = RunCards()
    run(
        "昇る",
        indexes,
        [Answer.own_meaning("to rise up")],
        run_cards=run_cards,
    )
    _, front_end = run(
        "昇る",
        indexes,
        [Answer.own_meaning("to rise up"), Answer.skip()],
        run_cards=run_cards,
    )
    assert kinds(front_end) == [SENSE, DUPLICATE]


# ---------------------------------------------------------------------
# Skip, continue and back
# ---------------------------------------------------------------------


def test_skip_at_the_duplicate_stage(indexes: LookupIndexes) -> None:
    lookup = deck((501, "登る", "のぼる", SENSE_1))
    result, _ = run("登る", indexes, [Answer.skip()], lookup)
    assert result == ResolveResult.skipped(DUPLICATE)
    assert result.to_dict() == {"status": "skipped", "stage": "duplicate"}


def test_continue_resolves_a_one_sense_card(indexes: LookupIndexes) -> None:
    lookup = deck((501, "登る", "のぼる", SENSE_1))
    result, front_end = run(
        "登る", indexes, [Answer.continue_anyway()], lookup
    )
    assert kinds(front_end) == [DUPLICATE]
    assert resolved_of(result).meaning == SENSE_1


def test_continue_goes_on_to_the_sentence_sense(
    indexes: LookupIndexes,
) -> None:
    lookup = deck((502, "昇る", "のぼる", SENSE_4))
    result, front_end = run(
        "昇る",
        indexes,
        [
            choose(SENSE, (2, 4)),
            Answer.continue_anyway(),
            choose(SENTENCE, 4),
        ],
        lookup,
    )
    assert kinds(front_end) == [SENSE, DUPLICATE, SENTENCE]
    assert Extra.BACK in front_end.asked[1].extras
    resolved = resolved_of(result)
    assert resolved.meaning == f"{SENSE_2} / {SENSE_4}"
    assert resolved.sentence_meaning == SENSE_4


def test_duplicate_comes_before_the_sentence_sense(
    indexes: LookupIndexes,
) -> None:
    # Skipping at the duplicate prompt costs no sentence-sense question.
    lookup = deck((502, "昇る", "のぼる", SENSE_4))
    result, front_end = run(
        "昇る", indexes, [choose(SENSE, (2, 4)), Answer.skip()], lookup
    )
    assert kinds(front_end) == [SENSE, DUPLICATE]
    assert result == ResolveResult.skipped(DUPLICATE)


def test_back_returns_to_the_sense_prompt(indexes: LookupIndexes) -> None:
    lookup = deck((503, "昇る", "のぼる", SENSE_4))
    result, front_end = run(
        "昇る",
        indexes,
        [choose(SENSE, (4,)), Answer.back(), choose(SENSE, (2,))],
        lookup,
    )
    assert kinds(front_end) == [SENSE, DUPLICATE, SENSE]
    assert resolved_of(result).sense_numbers == (2,)


def test_back_skips_an_automatic_sense(made_up: LookupIndexes) -> None:
    # The user chose the entry; the sense was automatic. Back from the
    # duplicate prompt removes the entry and returns to its prompt.
    lookup = deck((504, "甲", "こう", "shell"))
    result, front_end = run(
        "甲",
        made_up,
        [choose(ENTRY, KOU_ID), Answer.back(), choose(ENTRY, KINOE_ID)],
        lookup,
    )
    assert kinds(front_end) == [ENTRY, DUPLICATE, ENTRY]
    assert resolved_of(result).entry_id == KINOE_ID


def test_back_is_absent_without_a_user_choice(indexes: LookupIndexes) -> None:
    lookup = deck((505, "登る", "のぼる", SENSE_1))
    decision = decision_of(resolve("登る", Choices(), indexes, lookup))
    assert Extra.BACK not in decision.extras
    with pytest.raises(ScriptError, match="'back' is not offered"):
        resolve_word(
            "登る", indexes, ScriptedFrontEnd([Answer.back()]), lookup
        )


def test_continue_is_offered_only_at_the_duplicate_prompt(
    indexes: LookupIndexes,
) -> None:
    lookup = deck((506, "昇る", "のぼる", SENSE_4))
    decisions = [
        decision_of(resolve("上る", Choices(), indexes, lookup)),
        decision_of(resolve("今日", Choices(), indexes, lookup)),
        decision_of(resolve("昇る", Choices(), indexes, lookup)),
        decision_of(resolve("昇る", Choices(senses=(4,)), indexes, lookup)),
        decision_of(resolve("昇る", Choices(senses=(2, 4)), indexes, lookup)),
        decision_of(
            resolve(
                "昇る",
                Choices(senses=(2, 4), duplicate=DuplicateChoice.CONTINUE),
                indexes,
                lookup,
            )
        ),
    ]
    assert [d.kind for d in decisions] == [
        ENTRY,
        READING,
        SENSE,
        DUPLICATE,
        DUPLICATE,
        SENTENCE,
    ]
    for decision in decisions:
        offered = Extra.CONTINUE in decision.extras
        assert offered is (decision.kind is DUPLICATE)
        assert (Extra.OWN_MEANING in decision.extras) is (
            decision.kind is SENSE
        )


def test_continue_is_refused_where_it_is_not_offered(
    indexes: LookupIndexes,
) -> None:
    with pytest.raises(ScriptError, match="'continue' is not offered"):
        resolve_word(
            "昇る",
            indexes,
            ScriptedFrontEnd([Answer.continue_anyway()]),
            EMPTY_DECK,
        )


def test_choosing_a_note_is_refused(indexes: LookupIndexes) -> None:
    lookup = deck((507, "登る", "のぼる", SENSE_1))
    with pytest.raises(ScriptError, match="skip or continue"):
        resolve_word(
            "登る",
            indexes,
            ScriptedFrontEnd([choose(DUPLICATE, 507)]),
            lookup,
        )


def test_core_refuses_a_choice_at_the_duplicate_prompt() -> None:
    decision = Decision(
        kind=DUPLICATE,
        options=(),
        allow_multiple=False,
        extras=(Extra.SKIP, Extra.CONTINUE),
    )
    with pytest.raises(AnswerError, match="skip or continue"):
        apply_answer(Choices(), decision, choose(DUPLICATE, 507))


def test_apply_continue() -> None:
    decision = Decision(
        kind=DUPLICATE,
        options=(),
        allow_multiple=False,
        extras=(Extra.SKIP, Extra.CONTINUE),
    )
    choices = Choices(senses=(4,))
    assert apply_answer(choices, decision, Answer.continue_anyway()) == (
        Choices(senses=(4,), duplicate=DuplicateChoice.CONTINUE)
    )
    assert apply_answer(choices, decision, Answer.skip()) == Choices(
        senses=(4,), skipped_at=DUPLICATE
    )


# ---------------------------------------------------------------------
# Choices that do not fit
# ---------------------------------------------------------------------


def test_stored_continue_without_a_duplicate_is_refused(
    indexes: LookupIndexes,
) -> None:
    choices = Choices(duplicate=DuplicateChoice.CONTINUE)
    with pytest.raises(InvalidChoicesError, match="no existing note"):
        resolve("登る", choices, indexes, EMPTY_DECK)


def test_sentence_sense_before_the_duplicate_is_refused(
    indexes: LookupIndexes,
) -> None:
    lookup = deck((601, "昇る", "のぼる", SENSE_4))
    choices = Choices(senses=(2, 4), sentence_sense=2)
    with pytest.raises(InvalidChoicesError, match="still open"):
        resolve("昇る", choices, indexes, lookup)


def test_continue_before_the_sense_is_refused(indexes: LookupIndexes) -> None:
    lookup = deck((601, "昇る", "のぼる", SENSE_4))
    choices = Choices(duplicate=DuplicateChoice.CONTINUE)
    with pytest.raises(InvalidChoicesError, match="still open"):
        resolve("昇る", choices, indexes, lookup)


def test_skip_marker_for_duplicate_when_none_is_asked(
    indexes: LookupIndexes,
) -> None:
    choices = Choices(skipped_at=DUPLICATE)
    with pytest.raises(InvalidChoicesError, match="skip marker"):
        resolve("登る", choices, indexes, EMPTY_DECK)


# ---------------------------------------------------------------------
# Choices and go_back with the duplicate choice
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("choices", "expected"),
    [
        (
            Choices(senses=(4,), duplicate=DuplicateChoice.CONTINUE),
            Choices(senses=(4,)),
        ),
        (
            Choices(
                senses=(2, 4),
                duplicate=DuplicateChoice.CONTINUE,
                sentence_sense=2,
            ),
            Choices(senses=(2, 4), duplicate=DuplicateChoice.CONTINUE),
        ),
        (Choices(duplicate=DuplicateChoice.CONTINUE), Choices()),
        (
            Choices(senses=(4,), skipped_at=DUPLICATE),
            Choices(senses=(4,)),
        ),
    ],
)
def test_go_back_in_the_new_order(choices: Choices, expected: Choices) -> None:
    assert go_back(choices) == expected


def test_choices_duplicate_field() -> None:
    choices = Choices(
        entry_id=NOBORU_ID,
        senses=(1, 3),
        duplicate=DuplicateChoice.CONTINUE,
    )
    assert choices.choice_for(DUPLICATE) is DuplicateChoice.CONTINUE
    assert choices.has_user_choice() is True
    assert choices.without(DUPLICATE) == Choices(
        entry_id=NOBORU_ID, senses=(1, 3)
    )
    data = choices.to_dict()
    assert data == {
        "entry_id": NOBORU_ID,
        "senses": [1, 3],
        "duplicate": "continue",
    }
    assert Choices.from_dict(data) == choices
    assert Choices(duplicate=DuplicateChoice.CONTINUE).has_user_choice()
    assert Choices().choice_for(DUPLICATE) is None


def test_unknown_duplicate_choice_is_refused() -> None:
    with pytest.raises(ValueError):
        Choices.from_dict({"duplicate": "skip"})


# ---------------------------------------------------------------------
# JSON
# ---------------------------------------------------------------------


def test_duplicate_decision_json_shape(indexes: LookupIndexes) -> None:
    # One note from the deck and one card made earlier in this run.
    lookup = deck((701, "昇る", "のぼる", SENSE_4))
    run_cards = RunCards()
    run(
        "昇る",
        indexes,
        [choose(SENSE, (4,)), Answer.continue_anyway()],
        lookup,
        run_cards,
    )
    pending = resolve(
        "昇る",
        Choices(senses=(4,)),
        indexes,
        combine_lookups(lookup, run_cards),
    )
    assert pending.to_dict() == {
        "status": "needs_decision",
        "decision": {
            "kind": "duplicate",
            "options": [
                {
                    "note_id": 701,
                    "expression": "昇る",
                    "reading": "のぼる",
                    "meaning": "to be promoted",
                    "this_run": False,
                },
                {
                    "note_id": None,
                    "expression": "昇る",
                    "reading": "のぼる",
                    "meaning": "to be promoted",
                    "this_run": True,
                },
            ],
            "allow_multiple": False,
            "extras": ["skip", "continue", "back"],
        },
    }


def test_duplicate_decision_round_trip(indexes: LookupIndexes) -> None:
    lookup = deck((701, "昇る", "のぼる", SENSE_4))
    result = resolve("昇る", Choices(senses=(4,)), indexes, lookup)
    data = result.to_dict()
    assert ResolveResult.from_dict(data) == result
    assert ResolveResult.from_dict(json.loads(json.dumps(data))) == result


def test_duplicate_option_round_trip() -> None:
    option = DuplicateOption(None, "登る", "のぼる", "x", this_run=True)
    assert DuplicateOption.from_dict(option.to_dict()) == option
    assert option.value is None


# ---------------------------------------------------------------------
# A gloss with " / " inside it (made-up entry)
# ---------------------------------------------------------------------

SLASH_ID = 9300004  # 双択 / そうたく: a gloss "either / or"
SLASH_SENSE_1 = "either / or; one of two"
SLASH_SENSE_2 = "both"


@pytest.fixture
def slash_word(tmp_path: Path) -> LookupIndexes:
    return build(
        tmp_path,
        [
            entry(
                str(SLASH_ID),
                ["双択"],
                ["そうたく"],
                [sense(["either / or", "one of two"]), sense(["both"])],
            )
        ],
    )


def test_sense_with_a_slash_in_a_gloss_resolves(
    slash_word: LookupIndexes,
) -> None:
    result = resolve("双択", Choices(senses=(1,)), slash_word, EMPTY_DECK)
    resolved = resolved_of(result)
    assert resolved.meaning == SLASH_SENSE_1
    assert resolved.sense_numbers == (1,)


def test_both_senses_with_a_slash_in_a_gloss_resolve(
    slash_word: LookupIndexes,
) -> None:
    choices = Choices(senses=(1, 2), sentence_sense=1)
    resolved = resolved_of(resolve("双択", choices, slash_word, EMPTY_DECK))
    assert resolved.meaning == f"{SLASH_SENSE_1} / {SLASH_SENSE_2}"


def test_slash_sense_against_another_sense_is_no_duplicate(
    slash_word: LookupIndexes,
) -> None:
    lookup = deck((801, "双択", "そうたく", SLASH_SENSE_2))
    result = resolve("双択", Choices(senses=(1,)), slash_word, lookup)
    assert resolved_of(result).sense_numbers == (1,)


def test_slash_sense_card_meets_the_same_sense_as_free_text(
    slash_word: LookupIndexes,
) -> None:
    # The stored note is split on " / ", so its "either" part is no
    # sense text: the note is free text and raises the prompt.
    lookup = deck((802, "双択", "そうたく", SLASH_SENSE_1))
    result = resolve("双択", Choices(senses=(2,)), slash_word, lookup)
    decision = decision_of(result)
    assert decision.kind is DUPLICATE
    assert decision.option_values() == [802]


def test_slash_sense_repeated_in_one_run(slash_word: LookupIndexes) -> None:
    run_cards = RunCards()
    first, _ = run(
        "双択", slash_word, [choose(SENSE, (1,))], run_cards=run_cards
    )
    assert resolved_of(first).meaning == SLASH_SENSE_1
    second, front_end = run(
        "双択",
        slash_word,
        [choose(SENSE, (1,)), Answer.skip()],
        run_cards=run_cards,
    )
    assert kinds(front_end) == [SENSE, DUPLICATE]
    assert second == ResolveResult.skipped(DUPLICATE)


# ---------------------------------------------------------------------
# Own meaning with spaces, stored in Choices
# ---------------------------------------------------------------------


def test_stored_own_meaning_reaches_run_cards_without_spaces(
    indexes: LookupIndexes,
) -> None:
    run_cards = RunCards()
    lookup = combine_lookups(EMPTY_DECK, run_cards)
    choices = Choices.from_dict({"own_meaning": " to climb up "})
    result = resolve("昇る", choices, indexes, lookup)
    run_cards.add(resolved_of(result))
    assert [note.meaning for note in run_cards.notes] == ["to climb up"]
