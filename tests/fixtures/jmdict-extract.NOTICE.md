# JMdict test extract

`jmdict-extract.json` is a small extract of the JMdict-simplified
English JSON file. The lookup tests run against it instead of the full
file, so a dictionary refresh never changes a test result (design doc
4.5). The full file is about 118 MB and is never committed.

## Source

| Item | Value |
|---|---|
| Source file | JMdict-simplified English JSON (`jmdict-eng-3.6.2.json`) |
| Release | 3.6.2 |
| dictDate | 2026-11-23 |
| Entries in the source file | 219,205 |
| Entries in the extract | 50 |

The release number alone does not identify a file: an earlier download
labeled 3.6.2 has dictDate 2026-10-26 and 218,963 entries. The script
below therefore checks the dictDate and the entry count.

## Contents

The extract keeps the source file's top-level keys `version`,
`languages`, `commonOnly`, `dictDate`, `dictRevisions` and `tags`
unchanged (the full `tags` table). Its `words` list holds every entry
that has one of the words in the script's `WORDS` constant as a kanji
or kana `text` value, in the order of the source file. The words come
from the golden examples (design doc 14.1 and 14.3, slice 1) and the
pitch lookup cases (design doc 7, rule R1u).

## Regenerating

With the full file in the data folder (`$JIDO_DATA_DIR`, with `./data`
as the development default), run from the project root:

    python scripts/cut_jmdict_extract.py \
        "${JIDO_DATA_DIR:-./data}/jmdict-eng-3.6.2.json"

The output goes to `tests/fixtures/jmdict-extract.json` by default. A
second argument names another output path. The script stops without
writing the extract, and with a nonzero exit code, in these cases:

| Exit code | Reason |
|---|---|
| 3 | A word in its `NOT_PRESENT` constant (the no-match word 世界文化遺産 and the typed suffix forms 友好的な, 勉強する and 学校する) is a written form in the full file. |
| 4 | A word in its `WORDS` constant matches no entry in the full file. Each missing word is printed. |
| 5 | The full file does not exist or cannot be read; it is not valid UTF-8 or not valid JSON; its top level is not a JSON object, or its `words` value is missing or not a list; or the output file cannot be written. One line names the path and the reason. The script writes to a temporary file and then replaces the output, so an existing extract keeps its old content. |
| 6 | The file's dictDate or entry count differs from the pinned values. |

Code 5 checks only the file's outer shape. Other malformed content
is not checked: a missing `version`, `languages`, `commonOnly`,
`dictRevisions` or `tags` key, or an entry that is not an object or
lacks its `kanji` or `kana` list, stops the script with a traceback
and exit code 1 before the extract is written. (A missing `dictDate`
gives code 6.)

Exit code 1 means the script crashed on an unexpected error: Python
exits with 1 and prints a traceback. Exit code 2 is argparse's code
for a usage error, such as no path on the command line. A path that
does not exist gives code 5. The same source file always gives a
byte-identical extract.

To re-pin to a newer file, change `EXPECTED_DICT_DATE` and
`EXPECTED_ENTRY_COUNT` in the script, run it, and update this notice.

## Attribution

JMdict (Electronic Dictionary Research and Development Group), used
under the EDRDG license. JMdict-simplified (scriptin) provides the
JSON conversion used for lookup.

EDRDG licence: <https://www.edrdg.org/edrdg/licence.html>
