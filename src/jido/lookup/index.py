"""The two lookup indexes built from the dictionary at startup.

The written-form index maps every kanji text and every kana text to
the entries that contain it (design doc 4.2). The kana index maps
every kana text to all entries that contain it, for the kana fallback.

Keys are compared in Unicode NFC form. Each text is normalized with
NFC when the indexes are built, and each query is normalized the same
way when it is looked up. Otherwise a match is exact. When two
different texts normalize to the same key, their entries merge into
one result, each entry once, in file order. The entries and their
texts stay exactly as the file stores them: normalization applies to
lookup keys only, because the card shows exactly what the user typed
(design doc 4.2, Typed form).

This module does not apply the rules for kana input (the `uk` tag),
sense filtering or any fallback.
"""

import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from .jmdict import Dictionary, Entry

NO_ENTRIES: tuple[Entry, ...] = ()

# The Unicode normalization form used for every lookup key. NFC
# turns a CJK compatibility ideograph (U+FA10) into its unified
# ideograph (U+585A), and か followed by the combining voiced mark
# (U+3099) into が.
KEY_NORMALIZATION_FORM = "NFC"


def lookup_key(text: str) -> str:
    """Return the index key for a text: its NFC form."""
    return unicodedata.normalize(KEY_NORMALIZATION_FORM, text)


@dataclass(frozen=True, slots=True)
class LookupIndexes:
    """The written-form index and the kana index.

    The keys of both mappings are in NFC form. Use the find methods,
    which normalize the query, rather than reading the mappings with
    an unnormalized text.
    """

    written_form: Mapping[str, tuple[Entry, ...]]
    kana: Mapping[str, tuple[Entry, ...]]

    def find_written_form(self, text: str) -> tuple[Entry, ...]:
        """Return the entries with this kanji or kana text.

        The query and the texts are compared in NFC form.
        """
        return self.written_form.get(lookup_key(text), NO_ENTRIES)

    def find_kana(self, text: str) -> tuple[Entry, ...]:
        """Return the entries with this kana text.

        The query and the texts are compared in NFC form.
        """
        return self.kana.get(lookup_key(text), NO_ENTRIES)


def build_indexes(dictionary: Dictionary) -> LookupIndexes:
    """Build both indexes from the dictionary's entries."""
    written_form_index = index_by_texts(dictionary.entries, include_kanji=True)
    kana_index = index_by_texts(dictionary.entries, include_kanji=False)
    return LookupIndexes(written_form=written_form_index, kana=kana_index)


def index_by_texts(
    entries: Iterable[Entry], include_kanji: bool
) -> dict[str, tuple[Entry, ...]]:
    """Map the NFC key of each text to the entries that contain it.

    Kana texts are always indexed, and kanji texts only when
    `include_kanji` is true. The entries of a result keep the order
    of `entries`. An entry appears once per key, even when it lists
    the same text twice or lists two texts with the same NFC form.
    Entries whose different texts share an NFC form merge into one
    result.
    """
    entries_by_key: dict[str, list[Entry]] = {}
    for entry in entries:
        for key in entry_keys(entry, include_kanji):
            entries_by_key.setdefault(key, []).append(entry)
    return {
        key: tuple(matching_entries)
        for key, matching_entries in entries_by_key.items()
    }


def entry_keys(entry: Entry, include_kanji: bool) -> list[str]:
    """Return the entry's distinct NFC keys in the order it lists them.

    Removing repeated keys here is what keeps an entry from appearing
    twice in one index result.
    """
    texts: list[str] = []
    if include_kanji:
        texts.extend(form.text for form in entry.kanji)
    texts.extend(form.text for form in entry.kana)
    keys = [lookup_key(text) for text in texts]
    return list(dict.fromkeys(keys))
