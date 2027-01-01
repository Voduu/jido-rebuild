r"""Cut the pinned JMdict test extract from the full dictionary file.

Tests run against a small extract of the JMdict-simplified English
file, so a dictionary refresh never changes a test result (design doc
4.5). This script reads the full file, checks that it is the pinned
release, keeps every entry that has one of the words in WORDS as a
written form or a reading, and writes those entries in the source
file's order.

The full file lives in the data folder ($JIDO_DATA_DIR, with ./data
as the development default) and is never committed. The version
number alone does not identify a file (4.5), so the script checks the
dictDate and the entry count and stops when either differs.
Re-pinning to a new file is a deliberate step: change the two
constants below, run the script, and update the notice file.

Usage:
    python scripts/cut_jmdict_extract.py \
        "${JIDO_DATA_DIR:-./data}/dictionaries/jmdict.json"
    python scripts/cut_jmdict_extract.py FULL_FILE OUTPUT_FILE
"""

import argparse
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

# The pinned source file (design doc 4.5).
EXPECTED_DICT_DATE = "2026-11-23"
EXPECTED_ENTRY_COUNT = 219205

# The script sits in <project>/scripts/, so the project root is one
# folder up. The default output path does not depend on the cwd.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_PATH = (
    PROJECT_ROOT / "tests" / "fixtures" / "jmdict-extract.json"
)

# The top-level keys copied unchanged from the source file. The
# entries themselves go under "words", which holds only kept entries.
COPIED_TOP_LEVEL_KEYS = (
    "version",
    "languages",
    "commonOnly",
    "dictDate",
    "dictRevisions",
    "tags",
)
ENTRIES_KEY = "words"

# Each word is a lookup key the tests need in the extract, with the
# golden example it supports (design doc 14.1 and 14.3, slice 1). A
# suffix case types "<stem>する" or "<stem>な", which matches no entry;
# the extract needs the stem's entry, so the stem is listed here and
# the typed form goes to NOT_PRESENT.
WORDS: tuple[str, ...] = (
    "登る",  # alternate written form; also the word repeated in one run
    "昇る",  # restricted senses (senses 2 and 4 only)
    # 上る has several entries. The extract keeps source order, which
    # puts the あがる entry first; the entry prompt's ordering rule
    # (design doc 4.2) moves the のぼる entry to the top when the
    # prompt is built.
    "上る",
    "ご来光",  # kanji and kana mixed alternate form
    # 開く has two entries, 1202440 (ひらく) and 1586270 (あく), so
    # the entry prompt offers two choices. The first entry also lists
    # the katakana variant ヒラく, which the entry prompt hides (4.2),
    # so the prompt shows one reading per entry. One entry with
    # several readings comes from 今日 and 明日 below.
    "開く",
    "今日",  # reading restriction: きょう omits the こんにち sense
    "明日",  # reading restriction: あした omits the あす sense
    "勉強",  # stem of 勉強する: suffix fallback with a vs code
    "学校",  # stem of 学校する: suffix fallback, stem lacks a vs code
    "ルート",  # kana-only word, furigana not applicable
    "おいしい",  # usually-kana word typed in kana (美味しい entry)
    "ゴミ箱",  # missing from Kanjium, pitch from the ごみ箱 row
    "ごみ箱",  # the spelling that supplies ゴミ箱's pitch
    # Kana input that finds no match: each entry has kanji forms and
    # no uk sense (4.2). どうし is also the 12-entry homophone case
    # that the index and ordering tests use.
    "にごす",  # kana input, no match (濁す)
    "うそをつく",  # kana input, no match (嘘をつく)
    "どうし",  # kana input, no match; 12 entries share the reading
    "のぼる",  # kana input, no match (上る, 登る)
    "友好的",  # adj-na typed without な; stem of 友好的な (4.2)
    # Pitch lookup (design doc 7, rule R1u). Every entry that has one
    # of these spellings is kept, so the extract gives the same count
    # of entries per spelling as the full file, which step 4 of the
    # lookup checks.
    "これ",  # pronoun (此れ row) and interjection (empty-reading row)
    "それ",  # pronoun (其れ row) and interjection (empty-reading row)
    "ああ",  # 於乎 read ああ takes the 嗚呼 row, not the ああ row
    "あしらう",  # one owner: 遇う takes the empty-reading row (step 4)
    "ビール",  # two owners: 麦酒 gets no row from ビール
    "は",  # eleven owners: 羽 read は gets no row from は
)

# Words that must have no entry at all. The no-match example has no
# entry, and a typed suffix form must miss the first lookup so that
# the suffix fallback runs (4.2).
NOT_PRESENT: tuple[str, ...] = (
    "世界文化遺産",  # no-match word
    "友好的な",  # suffix fallback: な stripped, stem has adj-na
    "勉強する",  # suffix fallback: する stripped, stem has a vs code
    "学校する",  # suffix fallback: stem lacks a vs code, no match
)

# Exit codes. 1 is left out because Python exits with 1 when the
# script crashes on an error it does not catch, so 1 always means
# "the script crashed". 2 is left out because argparse exits with 2
# on a usage error. A caller must be able to tell these apart.
EXIT_SUCCESS = 0
EXIT_NOT_PRESENT_FOUND = 3
EXIT_WORD_MISSING = 4
# The input file cannot be read or does not have the JMdict-simplified
# shape, or the output file cannot be written. Kept apart from
# EXIT_SOURCE_MISMATCH so a mistyped path or a broken download never
# looks like another release.
EXIT_FILE_ERROR = 5
# The file's dictDate or entry count differs from the pinned values.
EXIT_SOURCE_MISMATCH = 6

# The JSON layout of the extract. One space per level keeps the diff
# of a re-pinned extract readable without making the file large.
OUTPUT_INDENT = 1


def parse_arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    """Read the full-file path and the optional output path.

    With argv None, argparse reads the command line (sys.argv).
    """
    parser = argparse.ArgumentParser(
        description="Cut the pinned JMdict test extract."
    )
    parser.add_argument(
        "full_file",
        type=Path,
        help="path of the full JMdict-simplified English JSON file",
    )
    parser.add_argument(
        "output_file",
        type=Path,
        nargs="?",
        default=DEFAULT_OUTPUT_PATH,
        help="path of the extract to write (default: %(default)s)",
    )
    return parser.parse_args(argv)


def load_dictionary(path: Path) -> object:
    """Read and parse the full dictionary file.

    Raise OSError when the file cannot be read, and ValueError when it
    is not valid UTF-8 or not valid JSON. The result is whatever the
    JSON holds; find_shape_problem checks it.
    """
    with path.open(encoding="utf-8") as source:
        return json.load(source)


def find_shape_problem(dictionary: object) -> str | None:
    """Return why the parsed file is not a JMdict-simplified file.

    The file must be a JSON object whose "words" value is a list.
    Return None when it is.
    """
    if not isinstance(dictionary, dict):
        found = type(dictionary).__name__
        return f"the top level is a {found}, expected a JSON object"
    entries = dictionary.get(ENTRIES_KEY)
    if not isinstance(entries, list):
        found = type(entries).__name__
        return f'the "{ENTRIES_KEY}" value is a {found}, expected a list'
    return None


def describe_file_error(error: Exception) -> str:
    """Return a one-line reason for a failed file operation.

    An OSError's own text repeats the path, which the caller prints
    already, so only its reason (strerror) is used when it has one.
    """
    if isinstance(error, OSError) and error.strerror:
        return error.strerror
    return str(error)


def print_file_error(path: Path, reason: str) -> None:
    """Print one line to stderr that names the path and the reason."""
    print(f"{path}: {reason}", file=sys.stderr)


def find_source_mismatches(dictionary: dict[str, Any]) -> list[str]:
    """Return a message for each way the file differs from the pin.

    An empty list means the file is the pinned release.
    """
    mismatches = []
    dict_date = dictionary.get("dictDate")
    if dict_date != EXPECTED_DICT_DATE:
        mismatches.append(
            f"dictDate is {dict_date!r}, expected {EXPECTED_DICT_DATE!r}"
        )
    entry_count = len(dictionary.get(ENTRIES_KEY, []))
    if entry_count != EXPECTED_ENTRY_COUNT:
        mismatches.append(
            f"entry count is {entry_count}, expected {EXPECTED_ENTRY_COUNT}"
        )
    return mismatches


def entry_forms(entry: dict[str, Any]) -> set[str]:
    """Return every kanji text and kana text of one entry.

    These are the strings the lookup index maps to the entry (4.2).
    """
    kanji_texts = {kanji["text"] for kanji in entry["kanji"]}
    kana_texts = {kana["text"] for kana in entry["kana"]}
    return kanji_texts | kana_texts


def find_present_words(
    entries: list[dict[str, Any]], words: tuple[str, ...]
) -> dict[str, list[str]]:
    """Return the ids of the entries that contain each given word.

    Only words with at least one entry appear in the result. The
    words are in sorted order and each word's ids in source order, so
    the report is the same on every run.
    """
    present: dict[str, list[str]] = {}
    for entry in entries:
        # A set's order can change between runs (Python randomises
        # string hashes), so the forms are walked in sorted order.
        for word in sorted(entry_forms(entry) & set(words)):
            present.setdefault(word, []).append(entry["id"])
    # Sorting the forms inside one entry is not enough: a word found
    # in a later entry may sort before one found earlier.
    return {word: present[word] for word in sorted(present)}


def select_entries(
    entries: list[dict[str, Any]], words: tuple[str, ...]
) -> tuple[list[dict[str, Any]], dict[str, list[str]]]:
    """Keep the entries that contain a word, in the source order.

    Return the kept entries and, for each word, the ids of the
    entries it matched. A word that matched nothing has an empty
    list. The source order is kept because the entry prompt falls
    back to dictionary order (4.2).
    """
    matches: dict[str, list[str]] = {word: [] for word in words}
    kept = []
    for entry in entries:
        matched_words = entry_forms(entry) & set(words)
        if not matched_words:
            continue
        kept.append(entry)
        for word in matched_words:
            matches[word].append(entry["id"])
    return kept, matches


def build_extract(
    dictionary: dict[str, object], kept: list[dict[str, object]]
) -> dict[str, object]:
    """Return the extract: copied top-level keys and kept entries."""
    extract = {key: dictionary[key] for key in COPIED_TOP_LEVEL_KEYS}
    extract[ENTRIES_KEY] = kept
    return extract


def temporary_path_for(path: Path) -> Path:
    """Return the temporary file's path, in the output's folder.

    The same folder keeps os.replace() a rename on one file system.
    The process id keeps two runs from sharing one temporary file.
    """
    return path.with_name(f".{path.name}.{os.getpid()}.tmp")


def write_extract(extract: dict[str, object], path: Path) -> None:
    """Write the extract as UTF-8 JSON ending in a newline.

    The text goes to a temporary file first, which then replaces the
    output file in one step. A failed write or replace removes the
    temporary file and leaves an existing output file unchanged.
    Raise OSError when the folder or a file cannot be written.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(extract, ensure_ascii=False, indent=OUTPUT_INDENT)
    temporary_path = temporary_path_for(path)
    try:
        temporary_path.write_text(text + "\n", encoding="utf-8")
        os.replace(temporary_path, path)
    except BaseException:
        # BaseException also covers Ctrl-C, so an interrupted run
        # leaves no temporary file behind. The error is re-raised.
        temporary_path.unlink(missing_ok=True)
        raise


def print_match_table(matches: dict[str, list[str]]) -> None:
    """Print each word's entry count and entry ids."""
    word_width = max(len(word) for word in matches)
    print(f"{'word':<{word_width}}  entries  ids")
    for word, entry_ids in matches.items():
        ids_text = ", ".join(entry_ids)
        print(f"{word:<{word_width}}  {len(entry_ids):>7}  {ids_text}")


def find_missing_words(matches: dict[str, list[str]]) -> list[str]:
    """Return the words that matched no entry, in WORDS order."""
    return [word for word, entry_ids in matches.items() if not entry_ids]


def main(argv: Sequence[str] | None = None) -> int:
    """Cut the extract and return the exit code.

    With argv None, the arguments come from the command line. Every
    check runs before the output file is written, and the write
    replaces the output in one step, so a failed run never replaces
    a good extract.
    """
    arguments = parse_arguments(argv)
    try:
        dictionary = load_dictionary(arguments.full_file)
    except (OSError, ValueError) as error:
        # ValueError covers invalid JSON (json.JSONDecodeError) and
        # invalid UTF-8 (UnicodeDecodeError).
        print_file_error(arguments.full_file, describe_file_error(error))
        return EXIT_FILE_ERROR

    shape_problem = find_shape_problem(dictionary)
    if shape_problem is not None:
        print_file_error(arguments.full_file, shape_problem)
        return EXIT_FILE_ERROR

    mismatches = find_source_mismatches(dictionary)
    if mismatches:
        print(
            f"{arguments.full_file} is not the pinned JMdict file:",
            file=sys.stderr,
        )
        for mismatch in mismatches:
            print(f"  {mismatch}", file=sys.stderr)
        print(
            "To re-pin, change EXPECTED_DICT_DATE and "
            "EXPECTED_ENTRY_COUNT in this script.",
            file=sys.stderr,
        )
        return EXIT_SOURCE_MISMATCH

    entries = dictionary[ENTRIES_KEY]
    present = find_present_words(entries, NOT_PRESENT)
    if present:
        for word, entry_ids in present.items():
            print(
                f"{word} must match no entry, but matches "
                f"{', '.join(entry_ids)}",
                file=sys.stderr,
            )
        return EXIT_NOT_PRESENT_FOUND

    kept, matches = select_entries(entries, WORDS)
    print_match_table(matches)

    # A golden word without an entry would leave a hole in the
    # extract, so the run stops instead of writing it.
    missing = find_missing_words(matches)
    if missing:
        for word in missing:
            print(f"{word} matches no entry", file=sys.stderr)
        print(
            "The extract was not written. Check WORDS against this file.",
            file=sys.stderr,
        )
        return EXIT_WORD_MISSING

    extract = build_extract(dictionary, kept)
    try:
        write_extract(extract, arguments.output_file)
    except OSError as error:
        print_file_error(arguments.output_file, describe_file_error(error))
        return EXIT_FILE_ERROR
    print(f"Wrote {len(kept)} entries to {arguments.output_file}")
    return EXIT_SUCCESS


if __name__ == "__main__":
    sys.exit(main())
