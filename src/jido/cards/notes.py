"""Part-of-speech labels for the Notes field (design doc 5.1).

The Notes field starts with the part-of-speech labels of the chosen
senses in Japanese, joined by a full-width slash (一段動詞／他動詞).
The kanji info block that follows them (section 9) is built
elsewhere.

The labels come from the reference (jisho.py, format_speech_parts),
which keyed them by Jisho's English wording. Here they are keyed by
the JMdict part-of-speech codes that the lookup stores on each
sense. A code without a label is left out of the field.
"""

from collections.abc import Iterable, Mapping
from types import MappingProxyType

from ..lookup.jmdict import Sense

# The separator between labels: FULLWIDTH SOLIDUS (U+FF0F), as in
# the reference.
LABEL_SEPARATOR = "／"

# JMdict part-of-speech code -> Japanese label. The label texts are
# the reference's. The comment above each group gives the Jisho
# wording the reference matched; the groups keep its order.
PART_OF_SPEECH_LABELS: Mapping[str, str] = MappingProxyType(
    {
        # "Suru verb": Jisho's wording for vs. The reference matched
        # the exact text, so vs-i and vs-s (Jisho: "Suru verb -
        # included", "Suru verb - special class") had no label.
        "vs": "する動詞",
        # "Ichidan verb", exact text: v1 only, not v1-s or vz.
        "v1": "一段動詞",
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
        # "I-adjective (keiyoushi)": Jisho's wording for adj-i, not
        # adj-ix (Jisho: "I-adjective (keiyoushi) - yoi/ii class").
        "adj-i": "い形容詞",
        # "Adverb (fukushi)": adv, not adv-to.
        "adv": "副詞",
        # "Counter".
        "ctr": "助数詞",
        # "Prefix": pref, not n-pref ("Noun, used as a prefix").
        "pref": "接頭語",
        # "Noun, used as a suffix": n-suf, not suf ("Suffix").
        "n-suf": "接尾語",
        # "Expressions (phrases, clauses, etc.)".
        "exp": "表現",
    }
)


def labels_for_senses(senses: Iterable[Sense]) -> str:
    """Return the Notes labels of the chosen senses, joined by ／.

    The labels follow the senses in the order given, and the codes
    in each sense in their dictionary order. A code without a label
    is skipped, and a label already taken is not repeated (several
    codes share one label, such as the godan codes, and two senses
    often share their codes). No senses, or no labeled codes, give
    an empty string; a card with its own meaning passes no senses.
    """
    labels: list[str] = []
    for sense in senses:
        for code in sense.part_of_speech:
            label = PART_OF_SPEECH_LABELS.get(code)
            if label is not None and label not in labels:
                labels.append(label)
    return LABEL_SEPARATOR.join(labels)
