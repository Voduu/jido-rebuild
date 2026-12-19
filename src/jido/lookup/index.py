"""The two lookup indexes built from the dictionary at startup.

The written-form index maps every kanji text and every kana text to
the entries that contain it (design doc 4.2). The kana index maps
every kana text to all entries that contain it; the first lookup
uses it for kana input.

Matching is exact: a query is a lookup of the typed string in the
index (design doc 4.2). No Unicode normalization or other folding is
applied, to the keys or to the queries. The keys are the texts the
file stores, so a query finds an entry only when it equals one of
those texts code point for code point. Callers that later compare the
typed form with an entry's texts (reading and sense restrictions)
therefore compare the same strings that the file stores.

This module does not apply the rules for kana input (the `uk` tag),
sense filtering or any fallback.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from .jmdict import Dictionary, Entry

NO_ENTRIES: tuple[Entry, ...] = ()


@dataclass(frozen=True, slots=True)
class LookupIndexes:
    """The written-form index and the kana index.

    The keys of both mappings are the texts exactly as the file
    stores them, without normalization.
    """

    written_form: Mapping[str, tuple[Entry, ...]]
    kana: Mapping[str, tuple[Entry, ...]]

    def find_written_form(self, text: str) -> tuple[Entry, ...]:
        """Return the entries with this kanji or kana text.

        The match is exact: the query is not normalized, and it must
        equal a stored text code point for code point.
        """
        return self.written_form.get(text, NO_ENTRIES)

    def find_kana(self, text: str) -> tuple[Entry, ...]:
        """Return the entries with this kana text.

        The match is exact: the query is not normalized, and it must
        equal a stored text code point for code point.
        """
        return self.kana.get(text, NO_ENTRIES)


def build_indexes(dictionary: Dictionary) -> LookupIndexes:
    """Build both indexes from the dictionary's entries."""
    written_form_index = index_by_texts(dictionary.entries, include_kanji=True)
    kana_index = index_by_texts(dictionary.entries, include_kanji=False)
    return LookupIndexes(written_form=written_form_index, kana=kana_index)


def index_by_texts(
    entries: Iterable[Entry], include_kanji: bool
) -> dict[str, tuple[Entry, ...]]:
    """Map each text, as stored, to the entries that contain it.

    Kana texts are always indexed, and kanji texts only when
    `include_kanji` is true. The entries of a result keep the order
    of `entries`. An entry appears once per text, even when it lists
    the same text twice.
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
    """Return the entry's distinct texts in the order it lists them.

    Removing repeated texts here is what keeps an entry from appearing
    twice in one index result.
    """
    texts: list[str] = []
    if include_kanji:
        texts.extend(form.text for form in entry.kanji)
    texts.extend(form.text for form in entry.kana)
    return list(dict.fromkeys(texts))
