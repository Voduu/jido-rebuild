"""Tests for the duplicate check in duplicates.py (design doc 4.6).

These call find_duplicates and the lookups directly. The senses come
from the のぼる entry of the pinned extract (1352570), whose sense
texts are:

1 "to ascend; to go up; to climb"
2 "to ascend (as a natural process, e.g. the Sun); to rise"
3 "to go to (the capital)"
4 "to be promoted"

Made-up Sense objects cover glosses the extract lacks: a gloss with
"; " inside it, a gloss with "&", and two senses with the same text.
The prompt itself (resolve and resolve_word) is tested in
test_duplicate_prompt.py.
"""

from collections.abc import Sequence

import pytest
from support.stub_deck_mirror import EMPTY_DECK, StubDeckMirror

from jido.lookup.jmdict import Dictionary, Sense
from jido.resolution.decisions import Resolved, SenseNumbers
from jido.resolution.duplicates import (
    CombinedLookup,
    ExistingNote,
    RunCards,
    combine_lookups,
    find_duplicates,
    notes_matching,
    senses_in_meaning,
    stored_meaning,
)

NOBORU_ID = "1352570"

SENSE_1 = "to ascend; to go up; to climb"
SENSE_2 = "to ascend (as a natural process, e.g. the Sun); to rise"
SENSE_3 = "to go to (the capital)"
SENSE_4 = "to be promoted"


@pytest.fixture
def noboru_senses(jmdict_extract: Dictionary) -> tuple[Sense, ...]:
    return jmdict_extract.entry(NOBORU_ID).senses


def made_up_sense(number: int, glosses: tuple[str, ...]) -> Sense:
    return Sense(
        number=number,
        part_of_speech=("n",),
        applies_to_kanji=("*",),
        applies_to_kana=("*",),
        misc=(),
        glosses=glosses,
    )


def deck_note(note_id: int, meaning: str) -> ExistingNote:
    return ExistingNote(note_id, "上る", "のぼる", meaning, this_run=False)


def check(
    new: SenseNumbers | str,
    senses: Sequence[Sense],
    notes: list[ExistingNote],
    regenerating_note_id: int | None = None,
) -> list[int | None]:
    """Return the note ids find_duplicates gives for 上る / のぼる.

    `new` is the new card's selected sense numbers, or its own
    meaning when it is a text.
    """
    if isinstance(new, str):
        found = find_duplicates(
            "上る",
            "のぼる",
            senses,
            StubDeckMirror(notes),
            regenerating_note_id,
            own_meaning=new,
        )
    else:
        found = find_duplicates(
            "上る",
            "のぼる",
            senses,
            StubDeckMirror(notes),
            regenerating_note_id,
            selected_senses=new,
        )
    return [note.note_id for note in found]


# ---------------------------------------------------------------------
# senses_in_meaning
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("meaning", "expected"),
    [
        (SENSE_1, {1}),
        (SENSE_4, {4}),
        (f"{SENSE_2} / {SENSE_4}", {2, 4}),
        (f"{SENSE_4} / {SENSE_2}", {2, 4}),  # order does not matter
        (f"{SENSE_1} / {SENSE_2} / {SENSE_3}", {1, 2, 3}),
        (f"{SENSE_1} / {SENSE_1}", {1}),
    ],
)
def test_meaning_made_of_senses(
    noboru_senses: tuple[Sense, ...], meaning: str, expected: set[int]
) -> None:
    assert senses_in_meaning(meaning, noboru_senses) == frozenset(expected)


@pytest.mark.parametrize(
    "meaning",
    [
        "to climb (a mountain)",  # free text
        "to ascend; to go up",  # only part of sense 1
        "to ascend",
        "to ascend; to go up; to climb; to rise",  # more than sense 1
        f"{SENSE_1}; {SENSE_4}",  # senses joined the old way
        f"{SENSE_1} / to climb",  # one part is free text
        f"{SENSE_1} /{SENSE_4}",  # the separator needs both spaces
        f"{SENSE_1}/{SENSE_4}",
        f"{SENSE_1} / ",  # an empty part
        "",
        "TO BE PROMOTED",  # exact comparison
        f" {SENSE_4}",  # a part is not stripped
    ],
)
def test_free_text_meaning(
    noboru_senses: tuple[Sense, ...], meaning: str
) -> None:
    assert senses_in_meaning(meaning, noboru_senses) is None


def test_sense_with_semicolon_inside_a_gloss_reads_as_one_sense() -> None:
    senses = [
        made_up_sense(1, ("dress shirt; button-up", "shirt")),
        made_up_sense(2, ("undershirt",)),
    ]
    assert senses_in_meaning(
        "dress shirt; button-up; shirt", senses
    ) == frozenset({1})
    assert senses_in_meaning(
        "dress shirt; button-up; shirt / undershirt", senses
    ) == frozenset({1, 2})
    # Splitting on "; " would have broken sense 1 into parts.
    assert senses_in_meaning("dress shirt", senses) is None


def test_part_equal_to_two_sense_texts_counts_as_both() -> None:
    senses = [
        made_up_sense(1, ("to open",)),
        made_up_sense(2, ("to open",)),
        made_up_sense(3, ("to bloom",)),
    ]
    assert senses_in_meaning("to open", senses) == frozenset({1, 2})


def test_no_senses_make_every_meaning_free_text() -> None:
    assert senses_in_meaning(SENSE_1, []) is None


# ---------------------------------------------------------------------
# stored_meaning
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("meaning", "expected"),
    [
        ("R&amp;D", "R&D"),
        ("&lt;b&gt;", "<b>"),
        ("&quot;yes&quot;", '"yes"'),
        ("  to be promoted\n", "to be promoted"),
        (" R&amp;D ", "R&D"),
        ("R&D", "R&D"),  # already plain
        ("to be promoted", "to be promoted"),
    ],
)
def test_stored_meaning_is_unescaped_and_stripped(
    meaning: str, expected: str
) -> None:
    note = deck_note(1, meaning)
    assert stored_meaning(note) == expected


# ---------------------------------------------------------------------
# find_duplicates: cards made from senses
# ---------------------------------------------------------------------


def test_same_sense_is_a_duplicate(noboru_senses: tuple[Sense, ...]) -> None:
    assert check((1,), noboru_senses, [deck_note(101, SENSE_1)]) == [101]


def test_other_sense_is_not_a_duplicate(
    noboru_senses: tuple[Sense, ...],
) -> None:
    assert check((2,), noboru_senses, [deck_note(101, SENSE_4)]) == []


def test_free_text_is_a_duplicate(noboru_senses: tuple[Sense, ...]) -> None:
    notes = [deck_note(102, "to climb (a mountain)")]
    assert check((2,), noboru_senses, notes) == [102]


def test_partial_sense_text_is_free_text(
    noboru_senses: tuple[Sense, ...],
) -> None:
    # "to ascend; to go up" is not a whole sense, so the check cannot
    # tell, even for a new card made from sense 3.
    notes = [deck_note(103, "to ascend; to go up")]
    assert check((3,), noboru_senses, notes) == [103]


def test_new_card_with_several_senses_sharing_one(
    noboru_senses: tuple[Sense, ...],
) -> None:
    notes = [deck_note(104, SENSE_3)]
    assert check((1, 3), noboru_senses, notes) == [104]


def test_new_card_with_several_senses_sharing_none(
    noboru_senses: tuple[Sense, ...],
) -> None:
    notes = [deck_note(104, SENSE_3)]
    assert check((1, 2), noboru_senses, notes) == []


def test_existing_card_with_two_senses(
    noboru_senses: tuple[Sense, ...],
) -> None:
    notes = [deck_note(105, f"{SENSE_2} / {SENSE_4}")]
    assert check((4,), noboru_senses, notes) == [105]
    assert check((2,), noboru_senses, notes) == [105]
    assert check((1,), noboru_senses, notes) == []
    assert check((1, 3), noboru_senses, notes) == []


def test_html_escaped_existing_meaning_matches() -> None:
    senses = [made_up_sense(1, ("R&D",)), made_up_sense(2, ("lab",))]
    assert check((1,), senses, [deck_note(106, "R&amp;D")]) == [106]
    assert check((2,), senses, [deck_note(106, "R&amp;D")]) == []


def test_whitespace_around_existing_meaning_is_ignored(
    noboru_senses: tuple[Sense, ...],
) -> None:
    notes = [deck_note(107, f"  {SENSE_4}\n")]
    assert check((4,), noboru_senses, notes) == [107]
    assert check((2,), noboru_senses, notes) == []


def test_several_notes_keep_their_order(
    noboru_senses: tuple[Sense, ...],
) -> None:
    notes = [
        deck_note(201, "free text"),
        deck_note(202, SENSE_3),
        deck_note(203, SENSE_1),
        deck_note(204, f"{SENSE_1} / {SENSE_4}"),
    ]
    assert check((1,), noboru_senses, notes) == [201, 203, 204]


def test_new_card_with_two_senses_of_the_same_text() -> None:
    # Sense 1 and sense 2 share a text, so a note holding that text
    # is read as both, and a new card with sense 2 meets it.
    senses = [
        made_up_sense(1, ("to open",)),
        made_up_sense(2, ("to open",)),
        made_up_sense(3, ("to bloom",)),
    ]
    assert check((2,), senses, [deck_note(108, "to open")]) == [108]
    assert check((3,), senses, [deck_note(108, "to open")]) == []


# A made-up entry whose first sense has a gloss with " / " inside it.
SLASH_SENSES = [
    made_up_sense(1, ("either / or", "one of two")),
    made_up_sense(2, ("both",)),
]
SLASH_SENSE_1 = "either / or; one of two"


def test_new_card_with_a_slash_in_a_gloss() -> None:
    # The new card's senses come from their numbers, so the " / "
    # inside the gloss is never split.
    assert check((1,), SLASH_SENSES, [deck_note(109, "both")]) == []
    assert check((2,), SLASH_SENSES, [deck_note(109, "both")]) == [109]
    assert check((1, 2), SLASH_SENSES, [deck_note(109, "both")]) == [109]


def test_existing_meaning_with_a_slash_in_a_gloss_is_free_text() -> None:
    # Only the text of an existing note is stored, so it is split on
    # " / ": "either" is no sense text, so the note is free text and
    # raises the prompt for every new card of the word.
    assert senses_in_meaning(SLASH_SENSE_1, SLASH_SENSES) is None
    note = deck_note(110, SLASH_SENSE_1)
    assert check((1,), SLASH_SENSES, [note]) == [110]
    assert check((2,), SLASH_SENSES, [note]) == [110]


@pytest.mark.parametrize(
    ("selected", "message"),
    [
        ((99,), "sense 99 is not a sense of the entry"),
        ((1, 99), "sense 99 is not a sense of the entry"),
        ((), "selected senses or an own meaning"),
    ],
)
def test_selected_senses_must_belong_to_the_entry(
    noboru_senses: tuple[Sense, ...], selected: SenseNumbers, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        check(selected, noboru_senses, [])


def test_senses_and_own_meaning_together_are_an_error(
    noboru_senses: tuple[Sense, ...],
) -> None:
    with pytest.raises(ValueError, match="selected senses or an own"):
        find_duplicates(
            "上る",
            "のぼる",
            noboru_senses,
            EMPTY_DECK,
            None,
            selected_senses=(1,),
            own_meaning="mine",
        )


# ---------------------------------------------------------------------
# find_duplicates: own meaning
# ---------------------------------------------------------------------


def test_own_meaning_equal_to_existing_is_a_duplicate(
    noboru_senses: tuple[Sense, ...],
) -> None:
    notes = [deck_note(301, "to climb (a mountain)")]
    assert check("to climb (a mountain)", noboru_senses, notes) == [301]


def test_own_meaning_against_entry_senses_is_not_a_duplicate(
    noboru_senses: tuple[Sense, ...],
) -> None:
    notes = [deck_note(302, SENSE_1), deck_note(303, f"{SENSE_2} / {SENSE_4}")]
    assert check("to climb (a mountain)", noboru_senses, notes) == []


def test_own_meaning_against_other_free_text_is_a_duplicate(
    noboru_senses: tuple[Sense, ...],
) -> None:
    notes = [deck_note(304, "to go uphill")]
    assert check("to climb (a mountain)", noboru_senses, notes) == [304]


def test_own_meaning_equal_to_a_sense_text(
    noboru_senses: tuple[Sense, ...],
) -> None:
    # The typed text is the sense identity, so it matches the same
    # text, even when that text is a sense of the entry.
    notes = [deck_note(305, SENSE_4), deck_note(306, SENSE_1)]
    assert check(SENSE_4, noboru_senses, notes) == [305]


def test_own_meaning_compared_without_outer_spaces(
    noboru_senses: tuple[Sense, ...],
) -> None:
    notes = [deck_note(307, "to climb &amp; descend ")]
    assert check(" to climb & descend", noboru_senses, notes) == [307]


# ---------------------------------------------------------------------
# find_duplicates: regeneration
# ---------------------------------------------------------------------


def test_note_under_regeneration_is_not_its_own_duplicate(
    noboru_senses: tuple[Sense, ...],
) -> None:
    notes = [deck_note(401, SENSE_1)]
    assert check((1,), noboru_senses, notes, regenerating_note_id=401) == []


def test_other_note_still_counts_during_regeneration(
    noboru_senses: tuple[Sense, ...],
) -> None:
    notes = [deck_note(401, SENSE_1), deck_note(402, SENSE_1)]
    assert check((1,), noboru_senses, notes, regenerating_note_id=401) == [402]


def test_regenerating_an_unknown_note_changes_nothing(
    noboru_senses: tuple[Sense, ...],
) -> None:
    notes = [deck_note(401, SENSE_1)]
    assert check((1,), noboru_senses, notes, regenerating_note_id=999) == [401]


def test_run_cards_stay_during_regeneration(
    noboru_senses: tuple[Sense, ...],
) -> None:
    run_note = ExistingNote(None, "上る", "のぼる", SENSE_1, this_run=True)
    assert check(
        (1,), noboru_senses, [run_note], regenerating_note_id=401
    ) == [None]


# ---------------------------------------------------------------------
# Matching expression and reading
# ---------------------------------------------------------------------


def test_expression_and_reading_must_both_be_equal(
    noboru_senses: tuple[Sense, ...],
) -> None:
    notes = [
        ExistingNote(1, "登る", "のぼる", SENSE_1, this_run=False),
        ExistingNote(2, "上る", "あがる", SENSE_1, this_run=False),
        ExistingNote(3, "上る", "ノボル", SENSE_1, this_run=False),
        ExistingNote(4, "上る ", "のぼる", SENSE_1, this_run=False),
        ExistingNote(5, "上る", "のぼる", SENSE_1, this_run=False),
    ]
    assert check((1,), noboru_senses, notes) == [5]


def test_notes_matching_is_exact() -> None:
    notes = [
        ExistingNote(1, "開く", "ひらく", "x", this_run=False),
        ExistingNote(2, "開く", "あく", "x", this_run=False),
        ExistingNote(3, "開く", "ひらく", "y", this_run=False),
    ]
    assert [n.note_id for n in notes_matching(notes, "開く", "ひらく")] == [
        1,
        3,
    ]
    assert notes_matching(notes, "開", "ひらく") == ()


def test_empty_deck_has_no_duplicates(
    noboru_senses: tuple[Sense, ...],
) -> None:
    found = find_duplicates(
        "上る",
        "のぼる",
        noboru_senses,
        EMPTY_DECK,
        None,
        selected_senses=(1,),
    )
    assert found == ()


# ---------------------------------------------------------------------
# ExistingNote, RunCards and combined lookups
# ---------------------------------------------------------------------


@pytest.mark.parametrize(("note_id", "this_run"), [(None, False), (5, True)])
def test_existing_note_id_must_fit_this_run(
    note_id: int | None, this_run: bool
) -> None:
    with pytest.raises(ValueError, match="note id"):
        ExistingNote(note_id, "上る", "のぼる", "x", this_run=this_run)


def resolved(expression: str, reading: str, meaning: str) -> Resolved:
    return Resolved(
        user_input=expression,
        entry_id=1352570,
        reading=reading,
        meaning=meaning,
        sentence_meaning=meaning,
        sense_numbers=(1,),
        own_meaning=False,
    )


def test_run_cards_start_empty() -> None:
    assert RunCards().matching("上る", "のぼる") == ()


def test_run_cards_remember_resolved_cards() -> None:
    run_cards = RunCards()
    run_cards.add(resolved("上る", "のぼる", SENSE_1))
    run_cards.add(resolved("上る", "あがる", "to rise"))
    run_cards.add(resolved("上る", "のぼる", SENSE_3))
    assert run_cards.matching("上る", "のぼる") == (
        ExistingNote(None, "上る", "のぼる", SENSE_1, this_run=True),
        ExistingNote(None, "上る", "のぼる", SENSE_3, this_run=True),
    )
    assert run_cards.matching("登る", "のぼる") == ()


def test_combined_lookup_asks_each_in_order() -> None:
    deck = StubDeckMirror([deck_note(1, SENSE_1)])
    run_cards = RunCards()
    run_cards.add(resolved("上る", "のぼる", SENSE_3))
    combined = combine_lookups(deck, run_cards)
    assert isinstance(combined, CombinedLookup)
    assert [note.note_id for note in combined.matching("上る", "のぼる")] == [
        1,
        None,
    ]
    assert combined.matching("上る", "あがる") == ()


def test_combined_lookup_sees_cards_added_later() -> None:
    run_cards = RunCards()
    combined = combine_lookups(EMPTY_DECK, run_cards)
    assert combined.matching("上る", "のぼる") == ()
    run_cards.add(resolved("上る", "のぼる", SENSE_1))
    assert len(combined.matching("上る", "のぼる")) == 1


def test_combining_nothing_finds_nothing() -> None:
    assert combine_lookups().matching("上る", "のぼる") == ()


def test_stub_deck_mirror_from_rows() -> None:
    deck = StubDeckMirror.from_rows(
        [(1, "上る", "のぼる", SENSE_1), (2, "上る", "あがる", "to rise")]
    )
    assert deck.matching("上る", "のぼる") == (deck_note(1, SENSE_1),)
