"""Tests for resolve() and go_back() (design doc 4.2, 4.3 and 4.4).

These call resolve() directly with hand-built Choices. The full
loop through a scripted front end is in test_driver.py.

Words from the pinned extract: 登る, 昇る, 上る, ご来光, 開く, 今日,
明日, どうし, 勉強する, 美味しい, ルート, 世界文化遺産. Made-up files
(tests/support/made_up_jmdict) cover a word with an entry decision
followed by a reading decision, which the extract lacks.
"""

from pathlib import Path

import pytest
from support.made_up_jmdict import build, entry, reading, sense
from support.stub_deck_mirror import EMPTY_DECK

from jido.lookup.index import LookupIndexes
from jido.lookup.matching import find_matches
from jido.resolution import resolver
from jido.resolution.decisions import (
    Choices,
    Decision,
    DecisionKind,
    EntryOption,
    Extra,
    ReadingOption,
    Resolved,
    ResolveResult,
    SenseOption,
    Status,
)
from jido.resolution.resolver import InvalidChoicesError, go_back
from jido.resolution.resolver import resolve as resolve_with_lookup

NOBORU_ID = 1352570
AGARU_ID = 1352290
HIRAKU_ID = 1202440
AKU_ID = 1586270
BENKYOU_ID = 1512670
OISHII_ID = 1486650
DOUSHI_IDS = [
    1451380,  # 動詞
    1452400,  # 同士
    1452410,  # 同志
    1452440,  # 同氏
    1898260,  # 同市
    1452450,  # 同紙
    1452460,  # 同視
    1452470,  # 同誌
    1770590,  # 道士
    1770950,  # 導師
    1898250,  # 瞳子
    2831068,  # 瞠視
]

# Made-up ids.
KOU_ID = 9200001  # 甲: こう and かぶと, two senses each
KINOE_ID = 9200002  # 甲: きのえ, one sense


def resolve(
    word: str, choices: Choices, indexes: LookupIndexes
) -> ResolveResult:
    """Resolve against an empty deck, so no duplicate prompt appears.

    The duplicate check has its own tests in test_duplicates.py.
    """
    return resolve_with_lookup(word, choices, indexes, EMPTY_DECK)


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


def decision_of(result: ResolveResult) -> Decision:
    assert result.status is Status.NEEDS_DECISION
    assert result.decision is not None
    return result.decision


def resolved_of(result: ResolveResult) -> Resolved:
    assert result.status is Status.RESOLVED
    assert result.resolved is not None
    return result.resolved


def sense_numbers(decision: Decision) -> list[object]:
    return decision.option_values()


# ---------------------------------------------------------------------
# Golden examples (design doc 14.1)
# ---------------------------------------------------------------------


def test_noboru_alternate_form_resolves_without_a_prompt(
    indexes: LookupIndexes,
) -> None:
    resolved = resolved_of(resolve("登る", Choices(), indexes))
    assert resolved == Resolved(
        user_input="登る",
        entry_id=NOBORU_ID,
        reading="のぼる",
        meaning="to ascend; to go up; to climb",
        sentence_meaning="to ascend; to go up; to climb",
        sense_numbers=(1,),
        own_meaning=False,
    )


def test_noboru_restricted_senses_two_and_four(indexes: LookupIndexes) -> None:
    decision = decision_of(resolve("昇る", Choices(), indexes))
    assert decision.kind is DecisionKind.SENSE
    assert decision.options == (
        SenseOption(
            2,
            ("to ascend (as a natural process, e.g. the Sun)", "to rise"),
        ),
        SenseOption(4, ("to be promoted",)),
    )
    assert decision.allow_multiple is True
    assert decision.extras == (Extra.SKIP, Extra.OWN_MEANING)


def test_ue_ru_lists_noboru_first(indexes: LookupIndexes) -> None:
    decision = decision_of(resolve("上る", Choices(), indexes))
    assert decision.kind is DecisionKind.ENTRY
    assert decision.allow_multiple is False
    assert decision.extras == (Extra.SKIP,)
    assert decision.options == (
        EntryOption(
            entry_id=NOBORU_ID,
            written_forms=("上る", "登る", "昇る"),
            readings=("のぼる",),
            first_gloss="to ascend",
            common=True,
        ),
        EntryOption(
            entry_id=AGARU_ID,
            written_forms=("上がる", "上る", "騰がる", "上ル"),
            readings=("あがる",),  # アガる is hidden
            first_gloss="to rise",
            common=True,
        ),
    )


def test_ue_ru_noboru_lists_seven_senses_without_four(
    indexes: LookupIndexes,
) -> None:
    decision = decision_of(
        resolve("上る", Choices(entry_id=NOBORU_ID), indexes)
    )
    assert decision.kind is DecisionKind.SENSE
    assert sense_numbers(decision) == [1, 2, 3, 5, 6, 7, 8]


def test_noboru_typed_as_shou_ru_offers_sense_four(
    indexes: LookupIndexes,
) -> None:
    # Sense 4 applies only to 昇る.
    decision = decision_of(resolve("昇る", Choices(), indexes))
    assert 4 in sense_numbers(decision)


def test_goraikou_mixed_alternate_form(indexes: LookupIndexes) -> None:
    resolved = resolved_of(resolve("ご来光", Choices(), indexes))
    assert resolved.user_input == "ご来光"
    assert resolved.entry_id == 1694160
    assert resolved.reading == "ごらいこう"
    assert resolved.sense_numbers == (1,)


def test_hiraku_offers_hiraku_and_aku(indexes: LookupIndexes) -> None:
    decision = decision_of(resolve("開く", Choices(), indexes))
    assert decision.kind is DecisionKind.ENTRY
    assert [
        (option.entry_id, option.readings)  # type: ignore[union-attr]
        for option in decision.options
    ] == [(HIRAKU_ID, ("ひらく",)), (AKU_ID, ("あく",))]


@pytest.mark.parametrize(
    ("entry_id", "reading"), [(HIRAKU_ID, "ひらく"), (AKU_ID, "あく")]
)
def test_hiraku_after_the_entry_goes_to_senses(
    indexes: LookupIndexes, entry_id: int, reading: str
) -> None:
    choices = Choices(entry_id=entry_id)
    decision = decision_of(resolve("開く", choices, indexes))
    # Each entry has one reading, so the reading is automatic.
    assert decision.kind is DecisionKind.SENSE
    resolved = resolved_of(
        resolve("開く", Choices(entry_id=entry_id, senses=(1,)), indexes)
    )
    assert resolved.reading == reading


def test_kyou_offers_four_readings(indexes: LookupIndexes) -> None:
    decision = decision_of(resolve("今日", Choices(), indexes))
    assert decision.kind is DecisionKind.READING
    assert decision.options == (
        ReadingOption("きょう"),
        ReadingOption("こんにち"),
        ReadingOption("こんち"),
        ReadingOption("こんじつ"),
    )
    assert decision.extras == (Extra.SKIP,)


def test_kyou_with_kyou_omits_these_days(indexes: LookupIndexes) -> None:
    resolved = resolved_of(resolve("今日", Choices(reading="きょう"), indexes))
    assert resolved.sense_numbers == (1,)
    assert resolved.meaning == "today; this day"


def test_kyou_with_konnichi_offers_both_senses(indexes: LookupIndexes) -> None:
    decision = decision_of(
        resolve("今日", Choices(reading="こんにち"), indexes)
    )
    assert decision.kind is DecisionKind.SENSE
    assert sense_numbers(decision) == [1, 2]


def test_ashita_with_ashita_omits_near_future(indexes: LookupIndexes) -> None:
    resolved = resolved_of(resolve("明日", Choices(reading="あした"), indexes))
    assert resolved.sense_numbers == (1,)
    assert resolved.meaning == "tomorrow"


def test_ashita_with_asu_offers_both_senses(indexes: LookupIndexes) -> None:
    decision = decision_of(resolve("明日", Choices(reading="あす"), indexes))
    assert sense_numbers(decision) == [1, 2]


def test_doushi_offers_twelve_entries(indexes: LookupIndexes) -> None:
    decision = decision_of(resolve("どうし", Choices(), indexes))
    assert decision.kind is DecisionKind.ENTRY
    assert decision.option_values() == DOUSHI_IDS
    second = decision.options[1]
    assert second == EntryOption(
        entry_id=1452400,
        written_forms=("同士",),
        readings=("どうし",),  # どし is not the typed kana
        first_gloss="fellow",
        common=True,
    )


def test_benkyou_suru_gives_the_stem(indexes: LookupIndexes) -> None:
    decision = decision_of(resolve("勉強する", Choices(), indexes))
    assert decision.kind is DecisionKind.SENSE
    assert sense_numbers(decision) == [1, 2, 3, 4]
    resolved = resolved_of(resolve("勉強する", Choices(senses=(1,)), indexes))
    assert resolved.user_input == "勉強"
    assert resolved.entry_id == BENKYOU_ID
    assert resolved.meaning == "study"


def test_word_with_no_match(indexes: LookupIndexes) -> None:
    result = resolve("世界文化遺産", Choices(), indexes)
    assert result == ResolveResult.no_match("世界文化遺産")


def test_oishii_typed_in_kana_keeps_the_kana(indexes: LookupIndexes) -> None:
    resolved = resolved_of(resolve("おいしい", Choices(senses=(1,)), indexes))
    assert resolved.user_input == "おいしい"
    assert resolved.entry_id == OISHII_ID
    assert resolved.reading == "おいしい"


def test_oishii_in_kanji_hides_oishii_in_katakana(
    indexes: LookupIndexes,
) -> None:
    # Without the rule, おいしい and オイシイ would raise a reading
    # decision. With it, the word goes straight to the senses.
    decision = decision_of(resolve("美味しい", Choices(), indexes))
    assert decision.kind is DecisionKind.SENSE


# ---------------------------------------------------------------------
# Several senses and the sentence sense
# ---------------------------------------------------------------------


def test_two_senses_ask_for_the_sentence_sense(indexes: LookupIndexes) -> None:
    decision = decision_of(resolve("昇る", Choices(senses=(2, 4)), indexes))
    assert decision.kind is DecisionKind.SENSE_FOR_SENTENCE
    assert decision.allow_multiple is False
    assert decision.extras == (Extra.SKIP, Extra.BACK)
    assert decision.options == (
        SenseOption(
            2,
            ("to ascend (as a natural process, e.g. the Sun)", "to rise"),
        ),
        SenseOption(4, ("to be promoted",)),
    )


def test_one_sense_asks_no_sentence_sense(indexes: LookupIndexes) -> None:
    resolved = resolved_of(resolve("昇る", Choices(senses=(4,)), indexes))
    assert resolved.meaning == "to be promoted"
    assert resolved.sentence_meaning == "to be promoted"
    assert resolved.sense_numbers == (4,)


def test_multi_sense_meaning_joins_senses(indexes: LookupIndexes) -> None:
    resolved = resolved_of(
        resolve("昇る", Choices(senses=(2, 4), sentence_sense=4), indexes)
    )
    # Glosses joined by "; ", senses by " / " (task 10).
    assert resolved.meaning == (
        "to ascend (as a natural process, e.g. the Sun); to rise / "
        "to be promoted"
    )
    assert resolved.sentence_meaning == "to be promoted"
    assert resolved.sense_numbers == (2, 4)
    assert resolved.own_meaning is False


def test_senses_given_out_of_order_keep_dictionary_order(
    indexes: LookupIndexes,
) -> None:
    resolved = resolved_of(
        resolve("昇る", Choices(senses=(4, 2), sentence_sense=2), indexes)
    )
    assert resolved.sense_numbers == (2, 4)
    assert resolved.meaning.startswith("to ascend")
    assert resolved.sentence_meaning == (
        "to ascend (as a natural process, e.g. the Sun); to rise"
    )


def test_sentence_sense_lists_only_selected_senses(
    indexes: LookupIndexes,
) -> None:
    choices = Choices(entry_id=NOBORU_ID, senses=(1, 3, 8))
    decision = decision_of(resolve("上る", choices, indexes))
    assert decision.option_values() == [1, 3, 8]


# ---------------------------------------------------------------------
# Own meaning and skip
# ---------------------------------------------------------------------


def test_own_meaning_ends_the_resolution(indexes: LookupIndexes) -> None:
    resolved = resolved_of(
        resolve("昇る", Choices(own_meaning="to climb the ranks"), indexes)
    )
    assert resolved == Resolved(
        user_input="昇る",
        entry_id=NOBORU_ID,
        reading="のぼる",
        meaning="to climb the ranks",
        sentence_meaning="to climb the ranks",
        sense_numbers=(),
        own_meaning=True,
    )


@pytest.mark.parametrize(
    ("word", "choices", "stage"),
    [
        ("上る", Choices(), DecisionKind.ENTRY),
        ("今日", Choices(), DecisionKind.READING),
        ("昇る", Choices(), DecisionKind.SENSE),
        ("昇る", Choices(senses=(2, 4)), DecisionKind.SENSE_FOR_SENTENCE),
    ],
)
def test_skip_marker_gives_skipped_with_the_stage(
    indexes: LookupIndexes,
    word: str,
    choices: Choices,
    stage: DecisionKind,
) -> None:
    # The decision really is the next one.
    assert decision_of(resolve(word, choices, indexes)).kind is stage
    skipped = Choices(
        entry_id=choices.entry_id,
        reading=choices.reading,
        senses=choices.senses,
        skipped_at=stage,
    )
    assert resolve(word, skipped, indexes) == ResolveResult.skipped(stage)


# ---------------------------------------------------------------------
# Extras
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("word", "choices", "expected"),
    [
        ("上る", Choices(), (Extra.SKIP,)),
        ("今日", Choices(), (Extra.SKIP,)),
        ("昇る", Choices(), (Extra.SKIP, Extra.OWN_MEANING)),
        (
            "上る",
            Choices(entry_id=NOBORU_ID),
            (Extra.SKIP, Extra.OWN_MEANING, Extra.BACK),
        ),
        (
            "今日",
            Choices(reading="こんにち"),
            (Extra.SKIP, Extra.OWN_MEANING, Extra.BACK),
        ),
        ("昇る", Choices(senses=(2, 4)), (Extra.SKIP, Extra.BACK)),
    ],
)
def test_extras(
    indexes: LookupIndexes,
    word: str,
    choices: Choices,
    expected: tuple[Extra, ...],
) -> None:
    assert decision_of(resolve(word, choices, indexes)).extras == expected


# ---------------------------------------------------------------------
# Entry decision followed by a reading decision (made-up file)
# ---------------------------------------------------------------------


def test_entry_then_reading_then_sense(made_up: LookupIndexes) -> None:
    decision = decision_of(resolve("甲", Choices(), made_up))
    assert decision.kind is DecisionKind.ENTRY
    assert decision.options[0] == EntryOption(
        entry_id=KOU_ID,
        written_forms=("甲",),
        readings=("こう", "かぶと"),
        first_gloss="shell",
        common=True,
    )
    decision = decision_of(resolve("甲", Choices(entry_id=KOU_ID), made_up))
    assert decision.kind is DecisionKind.READING
    assert decision.option_values() == ["こう", "かぶと"]
    assert decision.extras == (Extra.SKIP, Extra.BACK)
    decision = decision_of(
        resolve("甲", Choices(entry_id=KOU_ID, reading="かぶと"), made_up)
    )
    assert decision.kind is DecisionKind.SENSE
    assert decision.option_values() == [1, 3]


def test_other_entry_resolves_after_the_entry(made_up: LookupIndexes) -> None:
    resolved = resolved_of(resolve("甲", Choices(entry_id=KINOE_ID), made_up))
    assert resolved.reading == "きのえ"
    assert resolved.meaning == "first sign of the calendar"


# ---------------------------------------------------------------------
# Choices that do not fit
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("word", "choices", "message"),
    [
        # Not among the options.
        ("上る", Choices(entry_id=1), "not among the entries"),
        ("今日", Choices(reading="あした"), "not among"),
        ("昇る", Choices(senses=(1,)), "sense 1 is not among"),
        ("昇る", Choices(senses=(2, 4), sentence_sense=1), "not among"),
        # Stored for an automatic decision.
        ("登る", Choices(entry_id=NOBORU_ID), "chosen automatically"),
        ("登る", Choices(reading="のぼる"), "chosen automatically"),
        ("登る", Choices(senses=(1,)), "chosen automatically"),
        ("昇る", Choices(senses=(4,), sentence_sense=4), "automatically"),
        ("登る", Choices(own_meaning="mine"), "chosen automatically"),
        # A later choice while an earlier decision is open.
        ("上る", Choices(senses=(1,)), "still open"),
        ("今日", Choices(senses=(1,)), "still open"),
        ("昇る", Choices(sentence_sense=2), "still open"),
        # Impossible shapes.
        ("昇る", Choices(senses=(2,), own_meaning="mine"), "both"),
        ("昇る", Choices(senses=()), "no sense number"),
        ("昇る", Choices(senses=(2, 2)), "repeat"),
        ("昇る", Choices(own_meaning="   "), "blank"),
        ("昇る", Choices(own_meaning="mine", sentence_sense=2), "no sentence"),
        # A skip marker for a decision that is not next.
        ("上る", Choices(skipped_at=DecisionKind.READING), "skip marker"),
        ("登る", Choices(skipped_at=DecisionKind.SENSE), "skip marker"),
        (
            "昇る",
            Choices(senses=(2, 4), skipped_at=DecisionKind.SENSE),
            "skip marker",
        ),
        (
            "昇る",
            Choices(own_meaning="mine", skipped_at=DecisionKind.SENSE),
            "skip marker",
        ),
        # A choice for a word that matched nothing.
        ("世界文化遺産", Choices(reading="せかい"), "matched nothing"),
        (
            "世界文化遺産",
            Choices(skipped_at=DecisionKind.ENTRY),
            "matched nothing",
        ),
    ],
)
def test_choices_that_do_not_fit_are_refused(
    indexes: LookupIndexes, word: str, choices: Choices, message: str
) -> None:
    with pytest.raises(InvalidChoicesError, match=message):
        resolve(word, choices, indexes)


def test_invalid_choices_error_is_a_value_error() -> None:
    assert issubclass(InvalidChoicesError, ValueError)


# ---------------------------------------------------------------------
# go_back
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("choices", "expected"),
    [
        (Choices(), Choices()),
        (Choices(entry_id=1), Choices()),
        (Choices(reading="よみ"), Choices()),
        (Choices(entry_id=1, reading="よみ"), Choices(entry_id=1)),
        (
            Choices(entry_id=1, reading="よみ", senses=(1, 2)),
            Choices(entry_id=1, reading="よみ"),
        ),
        (
            Choices(reading="よみ", own_meaning="mine"),
            Choices(reading="よみ"),
        ),
        (
            Choices(entry_id=1, senses=(1, 2), sentence_sense=2),
            Choices(entry_id=1, senses=(1, 2)),
        ),
        (
            Choices(senses=(1, 2), skipped_at=DecisionKind.SENSE_FOR_SENTENCE),
            Choices(senses=(1, 2)),
        ),
        (Choices(skipped_at=DecisionKind.ENTRY), Choices()),
    ],
)
def test_go_back_removes_the_latest_user_choice(
    choices: Choices, expected: Choices
) -> None:
    assert go_back(choices) == expected


def test_go_back_leaves_automatic_choices_alone(
    indexes: LookupIndexes,
) -> None:
    # 昇る: the entry and the reading are automatic and never stored.
    # Going back from the sentence sense removes the senses next, not
    # a reading or an entry.
    choices = Choices(senses=(2, 4))
    assert go_back(choices) == Choices()
    decision = decision_of(resolve("昇る", go_back(choices), indexes))
    assert decision.kind is DecisionKind.SENSE


def test_go_back_twice_from_the_sense_decision(made_up: LookupIndexes) -> None:
    choices = Choices(entry_id=KOU_ID, reading="こう")
    once = go_back(choices)
    assert decision_of(resolve("甲", once, made_up)).kind is (
        DecisionKind.READING
    )
    twice = go_back(once)
    assert decision_of(resolve("甲", twice, made_up)).kind is (
        DecisionKind.ENTRY
    )
    assert go_back(twice) == Choices()


def test_go_back_returns_new_choices(indexes: LookupIndexes) -> None:
    choices = Choices(entry_id=1, reading="よみ")
    go_back(choices)
    assert choices == Choices(entry_id=1, reading="よみ")


# ---------------------------------------------------------------------
# Matches with no reading to offer
# ---------------------------------------------------------------------

# Made-up ids for kanji spellings that no reading can be offered for.
YOROI_ID = 9300001  # 甲 and 鎧: よろい applies to 鎧 only (restr)
TSUBAME_ID = 9300002  # 乙 and 鳦: the one sense is for 鳦 (stagk)
KOU_ONLY_ID = 9300003  # 甲 / こう: a normal entry
OTSU_ONLY_ID = 9300004  # 乙 / おつ: a normal entry


def restricted_entries() -> list[dict[str, object]]:
    """Return the two entries whose 甲 and 乙 offer no reading."""
    return [
        entry(
            str(YOROI_ID),
            ["甲", "鎧"],
            [reading("よろい", applies_to_kanji=["鎧"])],
            [sense(["armour"])],
        ),
        entry(
            str(TSUBAME_ID),
            ["乙", "鳦"],
            ["おつ"],
            [sense(["swallow (bird)"], kanji=["鳦"])],
        ),
    ]


@pytest.fixture
def restricted_only(tmp_path: Path) -> LookupIndexes:
    return build(tmp_path, restricted_entries())


@pytest.fixture
def restricted_among_others(tmp_path: Path) -> LookupIndexes:
    return build(
        tmp_path,
        [
            *restricted_entries(),
            entry(str(KOU_ONLY_ID), ["甲"], ["こう"], [sense(["first"])]),
            entry(str(OTSU_ONLY_ID), ["乙"], ["おつ"], [sense(["second"])]),
        ],
    )


@pytest.mark.parametrize("word", ["甲", "乙"])
def test_only_match_with_no_reading_is_no_match(
    restricted_only: LookupIndexes, word: str
) -> None:
    assert resolve(word, Choices(), restricted_only) == (
        ResolveResult.no_match(word)
    )


@pytest.mark.parametrize(
    ("word", "entry_id", "meaning"),
    [("甲", KOU_ONLY_ID, "first"), ("乙", OTSU_ONLY_ID, "second")],
)
def test_match_with_no_reading_is_left_out_of_the_entries(
    restricted_among_others: LookupIndexes,
    word: str,
    entry_id: int,
    meaning: str,
) -> None:
    # The restricted entry is not offered, so the other entry is the
    # only one and is chosen without an entry prompt.
    resolved = resolved_of(resolve(word, Choices(), restricted_among_others))
    assert resolved.entry_id == entry_id
    assert resolved.meaning == meaning


@pytest.mark.parametrize("word", ["甲", "乙"])
def test_restricted_spellings_resolve_their_own_entry(
    restricted_only: LookupIndexes, word: str
) -> None:
    # The other spelling of each entry still resolves.
    other = {"甲": "鎧", "乙": "鳦"}[word]
    resolved = resolved_of(resolve(other, Choices(), restricted_only))
    assert resolved.entry_id in {YOROI_ID, TSUBAME_ID}


def unfiltered_chain(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make the resolver use the first lookup without the chain filter.

    This reaches the resolver's own safeguard, which the chain filter
    otherwise keeps a match from ever needing.
    """
    monkeypatch.setattr(resolver, "find_word_matches", find_matches)


@pytest.mark.parametrize("word", ["甲", "乙"])
def test_safeguard_only_match_with_no_reading_is_no_match(
    restricted_only: LookupIndexes,
    monkeypatch: pytest.MonkeyPatch,
    word: str,
) -> None:
    unfiltered_chain(monkeypatch)
    assert resolve(word, Choices(), restricted_only) == (
        ResolveResult.no_match(word)
    )


@pytest.mark.parametrize(
    ("word", "entry_id"), [("甲", KOU_ONLY_ID), ("乙", OTSU_ONLY_ID)]
)
def test_safeguard_drops_a_match_with_no_reading(
    restricted_among_others: LookupIndexes,
    monkeypatch: pytest.MonkeyPatch,
    word: str,
    entry_id: int,
) -> None:
    unfiltered_chain(monkeypatch)
    resolved = resolved_of(resolve(word, Choices(), restricted_among_others))
    assert resolved.entry_id == entry_id


def test_safeguard_with_a_stored_choice_refuses_the_choices(
    restricted_only: LookupIndexes, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A word left with no match takes no choices, as for any word
    # that matched nothing.
    unfiltered_chain(monkeypatch)
    with pytest.raises(InvalidChoicesError, match="matched nothing"):
        resolve("甲", Choices(entry_id=YOROI_ID), restricted_only)


# ---------------------------------------------------------------------
# Own meaning with spaces around it, stored in Choices
# ---------------------------------------------------------------------


def test_stored_own_meaning_is_resolved_without_spaces(
    indexes: LookupIndexes,
) -> None:
    choices = Choices.from_dict({"own_meaning": "  to rise in rank \n"})
    resolved = resolved_of(resolve("昇る", choices, indexes))
    assert resolved.meaning == "to rise in rank"
    assert resolved.sentence_meaning == "to rise in rank"


def test_directly_built_own_meaning_is_resolved_without_spaces(
    indexes: LookupIndexes,
) -> None:
    resolved = resolved_of(
        resolve("昇る", Choices(own_meaning="\tto rise "), indexes)
    )
    assert resolved.meaning == "to rise"


@pytest.mark.parametrize("blank", ["", " ", "\t\n", "　"])
def test_stored_blank_own_meaning_is_refused(
    indexes: LookupIndexes, blank: str
) -> None:
    with pytest.raises(InvalidChoicesError, match="blank"):
        resolve("昇る", Choices.from_dict({"own_meaning": blank}), indexes)
