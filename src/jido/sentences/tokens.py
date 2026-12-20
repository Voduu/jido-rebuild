"""Tokenizing Japanese text with fugashi and UniDic (design doc 6.6).

The vocabulary checker splits each generated sentence into words with
fugashi and the UniDic dictionary (6.6 item 1). This module only
turns the tagger's output into plain `Token` values; the checker
decides which tokens to skip and how to match them.

Two of the matching rules of 6.6 are applied here, because every
user of a token needs them: the UniDic lemma is cut at its first
hyphen (`引く-他動詞` becomes 引く, `ゲーム-game` becomes ゲーム), and
the reading (`lForm`, in katakana) is converted to hiragana so that
it compares with the readings of the deck.

UniDic versions can tokenize the same text differently (6.6,
"Tokenizer versions"), so the dictionary version is pinned in
pyproject.toml through the unidic package.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol

import fugashi

from ..kana import katakana_to_hiragana

# UniDic marks the dictionary-form variant of a lemma after a hyphen
# (引く-他動詞, ゲーム-game); the part before it is the lemma itself.
LEMMA_VARIANT_SEPARATOR = "-"


class TaggedNode(Protocol):
    """One node of the tagger's output: a surface and its features.

    `feature` is UniDic's named tuple. Fields are read by name with a
    default, because an unknown word has None in most of them, and a
    fake tagger in the tests carries only the fields it needs.
    """

    surface: str
    feature: object


class Tagger(Protocol):
    """Anything that turns text into tagged nodes, like fugashi's."""

    def __call__(self, text: str) -> Iterable[TaggedNode]:
        """Return the nodes of the text, in order."""
        ...


@dataclass(frozen=True)
class Token:
    """One word of a tokenized text, with the fields the checker uses.

    `lemma` is the UniDic lemma cut at its first hyphen, or the
    surface when UniDic gives none. `orth_base` is the written
    dictionary form (ひく for the surface ひく, whose lemma is
    引く). `reading` is the dictionary-form reading in hiragana.
    `pos1` and `pos2` are the first two part-of-speech levels (動詞,
    一般). Every field is a string, empty when UniDic gives no value.
    """

    surface: str
    lemma: str
    orth_base: str
    reading: str
    pos1: str
    pos2: str


def make_tagger() -> fugashi.Tagger:
    """Return a fugashi tagger with the installed UniDic dictionary."""
    return fugashi.Tagger()


def tokenize(tagger: Tagger, text: str) -> list[Token]:
    """Return every token of the text in order, with no filtering.

    Empty text, or text of only whitespace, gives an empty list.
    """
    return [to_token(node) for node in tagger(text)]


def to_token(node: TaggedNode) -> Token:
    """Return the Token for one node of the tagger's output."""
    feature = node.feature
    return Token(
        surface=node.surface,
        lemma=cut_lemma(feature_field(feature, "lemma"), node.surface),
        orth_base=feature_field(feature, "orthBase"),
        reading=katakana_to_hiragana(feature_field(feature, "lForm")),
        pos1=feature_field(feature, "pos1"),
        pos2=feature_field(feature, "pos2"),
    )


def feature_field(feature: object, name: str) -> str:
    """Return a UniDic feature field, or "" when it is missing or None.

    An unknown word (a half-width katakana word, a number in digits)
    has the fields, but with None in lemma, orthBase and lForm.
    """
    value = getattr(feature, name, "")
    return value or ""


def cut_lemma(lemma: str, surface: str) -> str:
    """Return the lemma before its first hyphen, or else the surface.

    The surface is used when the lemma is empty, and also when the
    cut leaves nothing (a lemma that starts with a hyphen).
    """
    cut = lemma.split(LEMMA_VARIANT_SEPARATOR, 1)[0]
    return cut or surface
