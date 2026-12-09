"""The shared code keeps to its side of the language boundary.

Japanese-specific code (and later other languages, such as Spanish)
stays apart from the code every language shares. Every module of the
core packages is parsed, and an import of a Japanese-specific module
that is not on the allowlist fails the test. The allowlist records
today's imports, so it shrinks as they are moved out; an entry that
no longer occurs fails the test too.

The scanner itself lives in tests/support/import_scan.py; its tests
on made-up source trees are further down in this file.
"""

from pathlib import Path

import pytest
from support.import_scan import (
    ImportFinding,
    boundary_problems,
    scan_core,
    scan_file,
)

SOURCE_ROOT = Path(__file__).resolve().parents[2] / "src"

# The Japanese-specific modules; each name covers its submodules.
# Later slices append jido.cards and the Japanese parts of
# jido.sentences.
JAPANESE_SPECIFIC = (
    "jido.kana",
    "jido.lookup",
)

# The packages that must stay language-neutral. A package in this
# list that does not exist yet is skipped.
#
# Not checked: jido.pipeline, jido.server, jido.cli and
# jido.settings. They wire the pieces together, so they may import
# both the shared and the language-specific side.
CORE_PACKAGES = (
    "jido.resolution",
    "jido.db",
    "jido.audio",
    "jido.export",
    "jido.runlog",
)

# Today's imports of Japanese-specific modules from the core:
# (core file, imported module) -> why the import is there.
ALLOWLIST = {
    ("jido/resolution/driver.py", "jido.lookup.index"): (
        "LookupIndexes: the driver passes the indexes to the resolver"
    ),
    ("jido/resolution/duplicates.py", "jido.lookup.jmdict"): (
        "Sense: the duplicate check compares a Meaning with JMdict senses"
    ),
    ("jido/resolution/resolver.py", "jido.lookup.chain"): (
        "find_word_matches: the resolver runs the lookup chain"
    ),
    ("jido/resolution/resolver.py", "jido.lookup.index"): (
        "LookupIndexes: the resolver takes the indexes"
    ),
    ("jido/resolution/resolver.py", "jido.lookup.matching"): (
        "Match, senses_for: the resolver chooses among matches and "
        "their senses"
    ),
    ("jido/resolution/resolver.py", "jido.lookup.ordering"): (
        "is_common_entry: the entry options show the common mark"
    ),
    ("jido/resolution/resolver.py", "jido.lookup.readings"): (
        "offered_readings: the resolver offers the kept readings"
    ),
}


# ---------------------------------------------------------------------
# The real tree
# ---------------------------------------------------------------------


def test_a_core_package_exists() -> None:
    # Guards against a wrong SOURCE_ROOT, which would skip every
    # package and pass with nothing scanned.
    assert (SOURCE_ROOT / "jido" / "resolution").is_dir()


def test_core_imports_only_allowlisted_japanese_modules() -> None:
    findings = scan_core(SOURCE_ROOT, CORE_PACKAGES, JAPANESE_SPECIFIC)
    problems = boundary_problems(findings, ALLOWLIST)
    assert not problems, "\n".join(problems)


# ---------------------------------------------------------------------
# The scanner on made-up source trees
# ---------------------------------------------------------------------

MADE_UP_JAPANESE = ("jido.kana", "jido.lookup")
MADE_UP_CORE = ("jido.resolution", "jido.db")


def write_module(root: Path, relative: str, source: str) -> Path:
    # Writes a module and an empty __init__.py in each package folder
    # on the way, as a real package has.
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    for folder in path.relative_to(root).parents:
        if folder != Path("."):
            (root / folder / "__init__.py").touch()
    path.write_text(source, encoding="utf-8")
    return path


def scan_source(tmp_path: Path, source: str) -> list[ImportFinding]:
    # One made-up core module, jido/resolution/sample.py.
    path = write_module(tmp_path, "jido/resolution/sample.py", source)
    return scan_file(path, tmp_path, MADE_UP_JAPANESE)


def found(findings: list[ImportFinding]) -> list[tuple[int, str, tuple]]:
    return [(item.line, item.module, item.names) for item in findings]


def test_scan_finds_a_plain_import(tmp_path: Path) -> None:
    findings = scan_source(tmp_path, "import jido.kana\n")
    assert found(findings) == [(1, "jido.kana", ())]
    assert findings[0].file == "jido/resolution/sample.py"


def test_scan_finds_a_plain_import_with_an_alias(tmp_path: Path) -> None:
    findings = scan_source(tmp_path, "import os, jido.lookup.chain as c\n")
    assert found(findings) == [(1, "jido.lookup.chain", ())]


def test_scan_finds_a_from_import(tmp_path: Path) -> None:
    source = "from jido.lookup.matching import Match\n"
    assert found(scan_source(tmp_path, source)) == [
        (1, "jido.lookup.matching", ("Match",))
    ]


def test_scan_finds_a_from_import_of_several_names(tmp_path: Path) -> None:
    source = (
        "from jido.lookup.matching import (\n    Match,\n    senses_for,\n)\n"
    )
    assert found(scan_source(tmp_path, source)) == [
        (1, "jido.lookup.matching", ("Match", "senses_for"))
    ]


def test_scan_finds_a_relative_import(tmp_path: Path) -> None:
    source = "from ..lookup import x\n"
    assert found(scan_source(tmp_path, source)) == [(1, "jido.lookup", ("x",))]


def test_scan_finds_a_relative_import_of_a_submodule(tmp_path: Path) -> None:
    source = "from ..lookup.index import LookupIndexes\n"
    assert found(scan_source(tmp_path, source)) == [
        (1, "jido.lookup.index", ("LookupIndexes",))
    ]


def test_scan_finds_a_module_imported_by_name(tmp_path: Path) -> None:
    # `from .. import kana` imports the module jido.kana itself.
    source = "from .. import kana, settings\nfrom jido import lookup\n"
    assert found(scan_source(tmp_path, source)) == [
        (1, "jido.kana", ("kana",)),
        (2, "jido.lookup", ("lookup",)),
    ]


def test_scan_finds_an_import_inside_a_function(tmp_path: Path) -> None:
    source = (
        "def convert(text: str) -> str:\n"
        "    from jido.kana import katakana_to_hiragana\n"
        "    return katakana_to_hiragana(text)\n"
    )
    assert found(scan_source(tmp_path, source)) == [
        (2, "jido.kana", ("katakana_to_hiragana",))
    ]


def test_scan_finds_an_import_under_type_checking(tmp_path: Path) -> None:
    source = (
        "from typing import TYPE_CHECKING\n"
        "\n"
        "if TYPE_CHECKING:\n"
        "    from ..lookup.jmdict import Sense\n"
    )
    assert found(scan_source(tmp_path, source)) == [
        (4, "jido.lookup.jmdict", ("Sense",))
    ]


def test_scan_ignores_shared_and_other_modules(tmp_path: Path) -> None:
    source = (
        "import os\n"
        "import jido\n"
        "import jido.lookups\n"  # not jido.lookup: another name
        "from . import duplicates\n"
        "from .decisions import Choices\n"
        "from ..settings import load\n"
        "from jido import kanas\n"
        "from kana import thing\n"  # a top-level module named kana
    )
    assert scan_source(tmp_path, source) == []


def test_scan_resolves_relative_imports_in_a_package_init(
    tmp_path: Path,
) -> None:
    # In __init__.py, `.` is the package itself, not its parent.
    path = write_module(
        tmp_path, "jido/resolution/__init__.py", "from ..kana import x\n"
    )
    findings = scan_file(path, tmp_path, MADE_UP_JAPANESE)
    assert found(findings) == [(1, "jido.kana", ("x",))]
    assert findings[0].file == "jido/resolution/__init__.py"


def test_scan_rejects_a_relative_import_above_the_top(
    tmp_path: Path,
) -> None:
    with pytest.raises(ValueError, match="above the top-level package"):
        scan_source(tmp_path, "from .... import kana\n")


def test_scan_reports_findings_in_line_order(tmp_path: Path) -> None:
    source = (
        "from jido.kana import a\n"
        "\n"
        "def f() -> None:\n"
        "    import jido.lookup\n"
        "\n"
        "from jido.lookup.chain import b\n"
    )
    lines = [finding.line for finding in scan_source(tmp_path, source)]
    assert lines == [1, 4, 6]


def test_scan_core_reads_every_file_of_a_package(tmp_path: Path) -> None:
    write_module(tmp_path, "jido/resolution/a.py", "import jido.kana\n")
    write_module(
        tmp_path, "jido/resolution/inner/b.py", "from ...lookup import c\n"
    )
    findings = scan_core(tmp_path, MADE_UP_CORE, MADE_UP_JAPANESE)
    assert [(item.file, item.module) for item in findings] == [
        ("jido/resolution/a.py", "jido.kana"),
        ("jido/resolution/inner/b.py", "jido.lookup"),
    ]


def test_scan_core_skips_a_missing_core_package(tmp_path: Path) -> None:
    # jido.db does not exist in this tree; that is no error.
    write_module(tmp_path, "jido/resolution/a.py", "import os\n")
    assert scan_core(tmp_path, MADE_UP_CORE, MADE_UP_JAPANESE) == []


def test_scan_core_leaves_packages_outside_the_core(tmp_path: Path) -> None:
    # A wiring package may import both sides.
    write_module(tmp_path, "jido/resolution/a.py", "import os\n")
    write_module(tmp_path, "jido/pipeline/run.py", "import jido.kana\n")
    write_module(tmp_path, "jido/lookup/chain.py", "from .. import kana\n")
    assert scan_core(tmp_path, MADE_UP_CORE, MADE_UP_JAPANESE) == []


# ---------------------------------------------------------------------
# Comparing the findings with the allowlist
# ---------------------------------------------------------------------

DRIVER = "jido/resolution/driver.py"


def finding(line: int, module: str) -> ImportFinding:
    return ImportFinding(DRIVER, line, module, ("Name",))


def test_clean_tree_passes() -> None:
    assert boundary_problems([], {}) == []


def test_allowlisted_imports_pass() -> None:
    findings = [finding(3, "jido.lookup.index"), finding(9, "jido.kana")]
    allowlist = {
        (DRIVER, "jido.lookup.index"): "reason",
        (DRIVER, "jido.kana"): "reason",
    }
    assert boundary_problems(findings, allowlist) == []


def test_one_entry_covers_several_imports_of_the_module() -> None:
    # The allowlist is keyed by file and module, not by line.
    findings = [finding(3, "jido.kana"), finding(40, "jido.kana")]
    allowlist = {(DRIVER, "jido.kana"): "reason"}
    assert boundary_problems(findings, allowlist) == []


def test_unlisted_import_fails() -> None:
    problems = boundary_problems([finding(7, "jido.kana")], {})
    assert problems == [
        "jido/resolution/driver.py:7 imports jido.kana (not on the allowlist)"
    ]


def test_entry_for_another_file_does_not_cover_the_import() -> None:
    allowlist = {("jido/resolution/resolver.py", "jido.kana"): "reason"}
    problems = boundary_problems([finding(7, "jido.kana")], allowlist)
    assert "jido/resolution/driver.py:7 imports jido.kana" in problems[0]


def test_entry_for_the_parent_package_does_not_cover_a_submodule() -> None:
    allowlist = {(DRIVER, "jido.lookup"): "reason"}
    problems = boundary_problems([finding(2, "jido.lookup.chain")], allowlist)
    assert any("imports jido.lookup.chain" in text for text in problems)


def test_stale_allowlist_entry_fails() -> None:
    allowlist = {(DRIVER, "jido.lookup.index"): "reason"}
    problems = boundary_problems([], allowlist)
    assert problems == [
        "jido/resolution/driver.py no longer imports jido.lookup.index: "
        "delete the allowlist entry"
    ]


def test_unlisted_and_stale_are_both_reported() -> None:
    allowlist = {(DRIVER, "jido.lookup.index"): "reason"}
    problems = boundary_problems([finding(5, "jido.kana")], allowlist)
    assert len(problems) == 2
    assert "imports jido.kana" in problems[0]
    assert "delete the allowlist entry" in problems[1]


def test_unlisted_import_in_a_made_up_tree_fails(tmp_path: Path) -> None:
    # The whole path: scan a tree, then compare with the allowlist.
    write_module(
        tmp_path,
        "jido/db/store.py",
        "import os\n\nfrom ..kana import katakana_to_hiragana\n",
    )
    findings = scan_core(tmp_path, MADE_UP_CORE, MADE_UP_JAPANESE)
    problems = boundary_problems(findings, {})
    assert problems == [
        "jido/db/store.py:3 imports jido.kana (not on the allowlist)"
    ]


def test_clean_made_up_tree_passes(tmp_path: Path) -> None:
    write_module(tmp_path, "jido/resolution/a.py", "from . import b\n")
    write_module(tmp_path, "jido/resolution/b.py", "import os\n")
    write_module(tmp_path, "jido/kana.py", "import unicodedata\n")
    findings = scan_core(tmp_path, MADE_UP_CORE, MADE_UP_JAPANESE)
    assert boundary_problems(findings, {}) == []
