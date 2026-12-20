"""Tests for the tokenizer wrapper (design doc 6.6).

The first group uses a fake tagger made of SimpleNamespace nodes, so
each rule is tested on exactly the fields it reads. The second group
uses the real fugashi tagger with UniDic 3.1.0 (pinned in
pyproject.toml), with the values of the tokenizer survey.
"""

from types import SimpleNamespace

import fugashi
import pytest
import unidic

from jido.sentences.tokens import (
    Token,
    cut_lemma,
    feature_field,
    make_tagger,
    tokenize,
)

# --- a fake tagger ----------------------------------------------------


def node(surface: str, **features: object) -> SimpleNamespace:
    return SimpleNamespace(
        surface=surface, feature=SimpleNamespace(**features)
    )


def full_node(
    surface: str,
    lemma: object = "",
    orth_base: object = "",
    l_form: object = "",
    pos1: object = "名詞",
    pos2: object = "普通名詞",
) -> SimpleNamespace:
    return node(
        surface,
        lemma=lemma,
        orthBase=orth_base,
        lForm=l_form,
        pos1=pos1,
        pos2=pos2,
    )


class FakeTagger:
    """Returns the given nodes for any text and records the text."""

    def __init__(self, *nodes: SimpleNamespace) -> None:
        self.nodes = list(nodes)
        self.texts: list[str] = []

    def __call__(self, text: str) -> list[SimpleNamespace]:
        self.texts.append(text)
        return self.nodes


def only_token(*nodes: SimpleNamespace) -> Token:
    tokens = tokenize(FakeTagger(*nodes), "text")
    assert len(tokens) == 1
    return tokens[0]


def test_fake_node_becomes_a_token_with_every_field() -> None:
    token = only_token(
        full_node("食べ", "食べる", "食べる", "タベル", "動詞", "一般")
    )
    assert token == Token(
        surface="食べ",
        lemma="食べる",
        orth_base="食べる",
        reading="たべる",
        pos1="動詞",
        pos2="一般",
    )


def test_tokenize_passes_the_text_to_the_tagger() -> None:
    tagger = FakeTagger()
    tokenize(tagger, "風邪をひく")
    assert tagger.texts == ["風邪をひく"]


# The hyphen cut.


@pytest.mark.parametrize(
    ("lemma", "expected"),
    [
        pytest.param("引く-他動詞", "引く", id="verb variant"),
        pytest.param("ゲーム-game", "ゲーム", id="loanword origin"),
        pytest.param("a-b-c", "a", id="cut at the first hyphen"),
        pytest.param("勉強", "勉強", id="no hyphen"),
        pytest.param("引く-", "引く", id="trailing hyphen"),
    ],
)
def test_lemma_is_cut_at_the_first_hyphen(lemma: str, expected: str) -> None:
    assert only_token(full_node("ひく", lemma=lemma)).lemma == expected


def test_lemma_starting_with_a_hyphen_falls_back_to_the_surface() -> None:
    assert only_token(full_node("ひく", lemma="-x")).lemma == "ひく"


def test_full_width_hyphen_is_not_cut() -> None:
    # Only the ASCII hyphen-minus separates UniDic's variant.
    assert only_token(full_node("x", lemma="Ａ－Ｂ")).lemma == "Ａ－Ｂ"


# The fallback of an empty lemma.


@pytest.mark.parametrize(
    "lemma",
    [pytest.param("", id="empty"), pytest.param(None, id="none")],
)
def test_empty_lemma_falls_back_to_the_surface(lemma: object) -> None:
    assert only_token(full_node("ｱｲｳ", lemma=lemma)).lemma == "ｱｲｳ"


def test_missing_lemma_falls_back_to_the_surface() -> None:
    token = only_token(node("ｱｲｳ", pos1="名詞", pos2="普通名詞"))
    assert token.lemma == "ｱｲｳ"


# The reading in hiragana.


@pytest.mark.parametrize(
    ("l_form", "expected"),
    [
        pytest.param("タベル", "たべる", id="katakana"),
        pytest.param("ニゴス", "にごす", id="another verb"),
        pytest.param("ベンキョウ", "べんきょう", id="small kana"),
        pytest.param("ゲーム", "げーむ", id="long vowel mark kept"),
        pytest.param("ヴァイオリン", "ゔぁいおりん", id="vu"),
        pytest.param("たべる", "たべる", id="already hiragana"),
    ],
)
def test_katakana_l_form_comes_out_in_hiragana(
    l_form: str, expected: str
) -> None:
    assert only_token(full_node("x", l_form=l_form)).reading == expected


def test_asterisk_l_form_is_kept_as_is() -> None:
    # UniDic writes * for 〜; the wrapper does not judge the value.
    assert only_token(full_node("〜", l_form="*")).reading == "*"


# Missing fields.


def test_missing_orth_base_and_l_form_are_empty() -> None:
    token = only_token(node("x", lemma="x", pos1="名詞", pos2="普通名詞"))
    assert token.orth_base == ""
    assert token.reading == ""


def test_none_orth_base_and_l_form_are_empty() -> None:
    # An unknown word in UniDic has the fields, set to None.
    token = only_token(full_node("123", None, None, None, "名詞", "数詞"))
    assert token == Token("123", "123", "", "", "名詞", "数詞")


def test_missing_pos_fields_are_empty() -> None:
    token = only_token(node("x"))
    assert token == Token("x", "x", "", "", "", "")


def test_orth_base_is_kept_as_written() -> None:
    token = only_token(
        full_node("ひく", lemma="引く-他動詞", orth_base="ひく")
    )
    assert token.orth_base == "ひく"
    assert token.lemma == "引く"


# Order, count and empty text.


def test_tokens_keep_the_tagger_order() -> None:
    nodes = [
        full_node("風邪", "風邪", "風邪", "カゼ"),
        full_node("を", "を", "を", "ヲ", "助詞", "格助詞"),
        full_node("ひく", "引く-他動詞", "ひく", "ヒク", "動詞", "一般"),
    ]
    tokens = tokenize(FakeTagger(*nodes), "風邪をひく")
    assert [token.surface for token in tokens] == ["風邪", "を", "ひく"]


def test_no_token_is_filtered_out() -> None:
    # Particles, auxiliaries and punctuation are the checker's job.
    nodes = [
        full_node("を", "を", "を", "ヲ", "助詞", "格助詞"),
        full_node("た", "た", "た", "タ", "助動詞", "*"),
        full_node("。", "。", "。", "", "補助記号", "句点"),
    ]
    assert len(tokenize(FakeTagger(*nodes), "text")) == 3


def test_repeated_tokens_are_all_kept() -> None:
    same = full_node("ぴ", "ぴっ", "ぴ", "ピッ", "副詞", "*")
    assert len(tokenize(FakeTagger(same, same, same), "text")) == 3


def test_empty_text_gives_an_empty_list() -> None:
    assert tokenize(FakeTagger(), "") == []


def test_tokenize_returns_a_list() -> None:
    assert isinstance(tokenize(FakeTagger(full_node("x")), "x"), list)


# The helpers.


def test_feature_field_reads_a_present_value() -> None:
    assert feature_field(SimpleNamespace(pos1="動詞"), "pos1") == "動詞"


@pytest.mark.parametrize(
    "feature",
    [
        pytest.param(SimpleNamespace(), id="missing"),
        pytest.param(SimpleNamespace(pos1=None), id="none"),
        pytest.param(SimpleNamespace(pos1=""), id="empty"),
    ],
)
def test_feature_field_is_empty_without_a_value(feature: object) -> None:
    assert feature_field(feature, "pos1") == ""


def test_cut_lemma_falls_back_only_when_nothing_is_left() -> None:
    assert cut_lemma("", "surface") == "surface"
    assert cut_lemma("-", "surface") == "surface"
    assert cut_lemma("引く-他動詞", "surface") == "引く"


def test_token_is_frozen() -> None:
    token = Token("a", "a", "a", "a", "名詞", "普通名詞")
    with pytest.raises(AttributeError):
        token.lemma = "b"  # type: ignore[misc]


# --- the real tagger -------------------------------------------------


@pytest.fixture(scope="module")
def tagger() -> fugashi.Tagger:
    return make_tagger()


def test_make_tagger_uses_unidic_3_1_0(tagger: fugashi.Tagger) -> None:
    version_file = f"{unidic.DICDIR}/version"
    with open(version_file, encoding="utf-8") as handle:
        assert handle.read().strip() == "unidic-3.1.0+2021-08-31"


def test_real_tabetai(tagger: fugashi.Tagger) -> None:
    tokens = tokenize(tagger, "食べたい")
    assert tokens == [
        Token("食べ", "食べる", "食べる", "たべる", "動詞", "一般"),
        Token("たい", "たい", "たい", "たい", "助動詞", "*"),
    ]


def test_real_omoikitte(tagger: fugashi.Tagger) -> None:
    tokens = tokenize(tagger, "思い切って")
    assert [token.surface for token in tokens] == ["思い切っ", "て"]
    assert tokens[0].lemma == "思い切る"
    assert tokens[0].reading == "おもいきる"
    assert tokens[0].pos1 == "動詞"
    assert tokens[1].pos1 == "助詞"


def test_real_kaze_wo_hiku(tagger: fugashi.Tagger) -> None:
    tokens = tokenize(tagger, "風邪をひく")
    assert [token.surface for token in tokens] == ["風邪", "を", "ひく"]
    last = tokens[-1]
    assert last.lemma == "引く"
    assert last.orth_base == "ひく"
    assert last.reading == "ひく"
    assert last.pos1 == "動詞"


def test_real_nigoshita(tagger: fugashi.Tagger) -> None:
    tokens = tokenize(tagger, "濁した")
    assert [token.surface for token in tokens] == ["濁し", "た"]
    assert tokens[0].lemma == "濁す"
    assert tokens[0].reading == "にごす"
    assert tokens[1].pos1 == "助動詞"


def test_real_nigosu_in_kana_splits_in_two(tagger: fugashi.Tagger) -> None:
    # Design 6.6 ("Tokenizer versions"): にごす in kana is read as
    # に + ごす, which is why the kanji spelling 濁す is typed.
    tokens = tokenize(tagger, "にごす")
    assert [token.surface for token in tokens] == ["に", "ごす"]
    assert tokens[0].lemma == "だ"
    assert tokens[1].pos1 == "副詞"


def test_real_game_lemma_is_cut(tagger: fugashi.Tagger) -> None:
    tokens = tokenize(tagger, "ゲーム")
    assert tokens == [
        Token("ゲーム", "ゲーム", "ゲーム", "げーむ", "名詞", "普通名詞")
    ]


def test_real_unknown_word_falls_back_to_the_surface(
    tagger: fugashi.Tagger,
) -> None:
    # Half-width katakana is unknown to UniDic, which leaves the
    # lemma, orthBase and lForm as None.
    tokens = tokenize(tagger, "ｱｲｳ")
    assert tokens == [Token("ｱｲｳ", "ｱｲｳ", "", "", "名詞", "普通名詞")]


@pytest.mark.parametrize("text", ["", "   "])
def test_real_empty_text_gives_an_empty_list(
    tagger: fugashi.Tagger, text: str
) -> None:
    assert tokenize(tagger, text) == []


def test_real_japanese_surfaces_rebuild_the_text(
    tagger: fugashi.Tagger,
) -> None:
    text = "晩ご飯を食べたいです。"
    assert "".join(token.surface for token in tokenize(tagger, text)) == text
