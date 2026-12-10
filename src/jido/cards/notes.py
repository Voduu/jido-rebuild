"""Part-of-speech labels for the Notes field (design doc 5.1).

The Notes field starts with the part-of-speech labels of the chosen
senses in Japanese, joined by a full-width slash (一段動詞／他動詞).
The kanji info block that follows them (section 9) is built
elsewhere.

The labels and their order come from the reference (jisho.py,
format_speech_parts), which keyed them by Jisho's English wording.
Here they are keyed by the JMdict part-of-speech codes that the
lookup stores on each sense. A code without a label is left out of
the field.
"""

from collections.abc import Iterable, Mapping
from types import MappingProxyType

from ..lookup.jmdict import Sense

# The separator between labels: FULLWIDTH SOLIDUS (U+FF0F), as in
# the reference.
LABEL_SEPARATOR = "\uff0f"

# The order the labels appear in, whatever the order of the senses
# and of their codes. It is the order of the reference.
LABEL_ORDER: tuple[str, ...] = (
    "する動詞",
    "一段動詞",
    "五段動詞",
    "他動詞",
    "自動詞",
    "な形容詞",
    "い形容詞",
    "副詞",
    "助数詞",
    "接頭語",
    "接尾語",
    "表現",
)

# JMdict part-of-speech code -> Japanese label. The label texts are
# the reference's. The comment above each group gives the Jisho
# wording the reference matched, and which close codes were added
# on top of it.
PART_OF_SPEECH_LABELS: Mapping[str, str] = MappingProxyType(
    {
        # "Suru verb": Jisho's wording for vs. The reference matched
        # the exact text; vs-i, vs-s and vs-c are added here.
        "vs": "する動詞",
        "vs-i": "する動詞",
        "vs-s": "する動詞",
        "vs-c": "する動詞",
        # "Ichidan verb": v1; v1-s (kureru) and vz (zuru) are added.
        "v1": "一段動詞",
        "v1-s": "一段動詞",
        "vz": "一段動詞",
        # Any wording that starts with "Godan verb": every v5 code.
        "v5aru": "五段動詞",
        "v5b": "五段動詞",
        "v5g": "五段動詞",
        "v5k": "五段動詞",
        "v5k-s": "五段動詞",
        "v5m": "五段動詞",
        "v5n": "五段動詞",
        "v5r": "五段動詞",
        "v5r-i": "五段動詞",
        "v5s": "五段動詞",
        "v5t": "五段動詞",
        "v5u": "五段動詞",
        "v5u-s": "五段動詞",
        "v5uru": "五段動詞",
        # "Transitive verb" and "Intransitive verb".
        "vt": "他動詞",
        "vi": "自動詞",
        # "Na-adjective (keiyodoshi)": Jisho's wording for adj-na.
        "adj-na": "な形容詞",
        # "I-adjective (keiyoushi)": Jisho's wording for adj-i;
        # adj-ix (the yoi/ii class) is added.
        "adj-i": "い形容詞",
        "adj-ix": "い形容詞",
        # "Adverb (fukushi)": adv; adv-to is added.
        "adv": "副詞",
        "adv-to": "副詞",
        # "Counter".
        "ctr": "助数詞",
        # "Prefix": pref; n-pref (noun used as a prefix) is added.
        "pref": "接頭語",
        "n-pref": "接頭語",
        # "Noun, used as a suffix": n-suf; suf is added.
        "n-suf": "接尾語",
        "suf": "接尾語",
        # "Expressions (phrases, clauses, etc.)".
        "exp": "表現",
    }
)

# The codes that have no label on purpose. Every code found on a
# sense is in the table above or in this set; a code in neither is
# new (after a JMdict refresh) and needs a decision. The check is
# the full-dictionary test (tests/integration).
NO_LABEL_CODES: frozenset[str] = frozenset(
    {
        # Nouns, pronouns, numbers and other word classes.
        "n",
        "pn",
        "num",
        "int",
        "prt",
        "conj",
        "cop",
        "unc",
        # Noun and adjective uses.
        "adj-no",
        "adj-f",
        "adj-t",
        "adj-pn",
        "adj-ku",
        "adj-shiku",
        "adj-nari",
        # Auxiliaries.
        "aux",
        "aux-v",
        "aux-adj",
        # Irregular and unspecified verbs.
        "vk",
        "vn",
        "vr",
        "v-unspec",
        # Archaic yodan verbs.
        "v4b",
        "v4g",
        "v4h",
        "v4k",
        "v4m",
        "v4r",
        "v4s",
        "v4t",
        # Archaic nidan verbs.
        "v2a-s",
        "v2b-k",
        "v2d-s",
        "v2g-k",
        "v2g-s",
        "v2h-k",
        "v2h-s",
        "v2k-k",
        "v2k-s",
        "v2m-s",
        "v2n-s",
        "v2r-k",
        "v2r-s",
        "v2s-s",
        "v2t-k",
        "v2t-s",
        "v2w-s",
        "v2y-k",
        "v2y-s",
        "v2z-s",
    }
)


def labels_for_senses(senses: Iterable[Sense]) -> str:
    """Return the Notes labels of the chosen senses, joined by ／.

    The labels of every code of every sense are collected; a code
    without a label is skipped. Each label appears once, in the
    order of LABEL_ORDER, so neither the order of the senses nor
    the order of the codes matters. No senses, or no labeled codes,
    give an empty string; a card with its own meaning passes no
    senses.
    """
    labels = {
        PART_OF_SPEECH_LABELS[code]
        for sense in senses
        for code in sense.part_of_speech
        if code in PART_OF_SPEECH_LABELS
    }
    ordered = sorted(labels, key=LABEL_ORDER.index)
    return LABEL_SEPARATOR.join(ordered)
