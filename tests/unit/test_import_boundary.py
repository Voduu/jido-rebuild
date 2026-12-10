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
    classification_problems,
    group_overlap_problems,
    module_exists,
    scan_core,
    scan_file,
    top_level_names,
)

# This file is tests/unit/test_import_boundary.py: parents[0] is
# tests/unit, parents[1] is tests, parents[2] is the repository.
REPO_ROOT = Path(__file__).resolve().parents[2]
SOURCE_ROOT = REPO_ROOT / "src"
ROOT_PACKAGE = "jido"

# Every top-level name under src/jido/ belongs to exactly one of the
# four groups below; test_every_top_level_name_is_classified fails
# for a name in none of them, and test_no_name_is_in_two_groups for
# a name in more than one.

# The Japanese-specific modules; each name covers its submodules.
# A later slice appends the Japanese parts of jido.sentences.
JAPANESE_SPECIFIC = (
    "jido.kana",
    "jido.lookup",
    "jido.cards",
)

# The packages that must stay language-neutral. Each is scanned,
# whether it is a folder or a single module file.
CORE_PACKAGES = (
    "jido.resolution",
    "jido.db",
    "jido.audio",
    "jido.export",
    "jido.runlog",
    # The settings loader reads jido.toml. It is shared code, so it
    # must not import Japanese-specific modules.
    "jido.settings",
)

# Not scanned: these wire the pieces together, so they may import
# both the shared and the language-specific side.
WIRING_MODULES = (
    "jido.pipeline",
    "jido.server",
    "jido.cli",
)

# Not scanned: folders of data files, not Python code.
OTHER_MODULES = (
    "jido.prompts",
    "jido.templates",
)

# The names from the layout in design doc 11.10 that do not exist
# yet. A name listed here may be missing. Once it exists,
# test_every_top_level_name_is_classified fails until the name is
# removed from this list; the package is scanned either way.
# jido.sentences has no group yet (its Japanese parts are split off
# in slice 3 or 7), so when it lands it fails as unclassified until
# that is decided.
NOT_YET_BUILT = (
    "jido.sentences",  # slices 3 and 7
    "jido.prompts",  # slice 3
    "jido.audio",  # slice 4
    "jido.export",  # slice 5
    "jido.templates",  # slice 5
    "jido.db",  # slice 6
    "jido.runlog",  # slice 6
    "jido.pipeline",  # slice 6
    "jido.server",  # slice 6
    "jido.cli",  # slice 8
)

# The four groups by name, for the overlap check. NOT_YET_BUILT is
# not one of them: its names belong to a group as well, by design.
GROUPS = {
    "CORE_PACKAGES": CORE_PACKAGES,
    "JAPANESE_SPECIFIC": JAPANESE_SPECIFIC,
    "WIRING_MODULES": WIRING_MODULES,
    "OTHER_MODULES": OTHER_MODULES,
}

CLASSIFIED = (
    *CORE_PACKAGES,
    *JAPANESE_SPECIFIC,
    *WIRING_MODULES,
    *OTHER_MODULES,
)

# Today's imports of Japanese-specific modules from the core:
# (core file, imported module) -> why the import is there.
#
# An entry is keyed by the module the import statement names. An
# entry for a package also covers its submodules imported by name:
# `from ..lookup import chain` is recorded as jido.lookup, so an
# entry (file, "jido.lookup") would allow it, and any other
# submodule taken that way. `from ..lookup.chain import x` is
# recorded as jido.lookup.chain and needs that entry. See the
# docstring of tests/support/import_scan.py.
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


def test_every_top_level_name_is_classified() -> None:
    # Catches a new package that no group lists, and a listed name
    # that is a typo or was renamed (it would be skipped otherwise).
    problems = classification_problems(
        SOURCE_ROOT, ROOT_PACKAGE, CLASSIFIED, NOT_YET_BUILT
    )
    assert not problems, "\n".join(problems)


def test_no_name_is_in_two_groups() -> None:
    problems = group_overlap_problems(GROUPS)
    assert not problems, "\n".join(problems)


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


def test_scan_core_reads_a_core_module_written_as_one_file(
    tmp_path: Path,
) -> None:
    # jido/db.py instead of jido/db/: the file is the whole package.
    write_module(tmp_path, "jido/db.py", "from .kana import x\n")
    findings = scan_core(tmp_path, MADE_UP_CORE, MADE_UP_JAPANESE)
    assert [(item.file, item.line, item.module) for item in findings] == [
        ("jido/db.py", 1, "jido.kana")
    ]


def test_scan_core_reads_both_a_module_file_and_a_folder(
    tmp_path: Path,
) -> None:
    # Python would import only the folder, but a stray file next to
    # it is still code in the core, so both are scanned.
    write_module(tmp_path, "jido/db.py", "import jido.kana\n")
    write_module(tmp_path, "jido/db/store.py", "import jido.lookup\n")
    findings = scan_core(tmp_path, MADE_UP_CORE, MADE_UP_JAPANESE)
    assert [(item.file, item.module) for item in findings] == [
        ("jido/db.py", "jido.kana"),
        ("jido/db/store.py", "jido.lookup"),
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


def test_settings_loader_is_scanned_as_core(tmp_path: Path) -> None:
    # Uses the real groups: the settings loader is shared code, so a
    # settings.py that imports jido.kana is a leak.
    write_module(
        tmp_path,
        "jido/settings.py",
        "from .kana import katakana_to_hiragana\n",
    )
    findings = scan_core(tmp_path, CORE_PACKAGES, JAPANESE_SPECIFIC)
    assert boundary_problems(findings, {}) == [
        "jido/settings.py:1 imports jido.kana (not on the allowlist)"
    ]


# ---------------------------------------------------------------------
# Classifying the top-level names on made-up source trees
# ---------------------------------------------------------------------

MADE_UP_ROOT = "jido"
MADE_UP_CLASSIFIED = (
    "jido.resolution",
    "jido.db",
    "jido.kana",
    "jido.lookup",
    "jido.pipeline",
    "jido.prompts",
)
MADE_UP_NOT_YET_BUILT = ("jido.db", "jido.pipeline", "jido.prompts")


def write_classified_tree(root: Path) -> None:
    # Every classified name that is not in MADE_UP_NOT_YET_BUILT.
    write_module(root, "jido/__init__.py", "")
    write_module(root, "jido/resolution/a.py", "import os\n")
    write_module(root, "jido/kana.py", "import unicodedata\n")
    write_module(root, "jido/lookup/chain.py", "from .. import kana\n")


def classify(
    root: Path,
    classified: tuple[str, ...] = MADE_UP_CLASSIFIED,
    not_yet_built: tuple[str, ...] = MADE_UP_NOT_YET_BUILT,
) -> list[str]:
    return classification_problems(
        root, MADE_UP_ROOT, classified, not_yet_built
    )


def unclassified_message(name: str) -> str:
    return (
        f"{name} is not classified: add it to CORE_PACKAGES, "
        "JAPANESE_SPECIFIC, WIRING_MODULES or OTHER_MODULES"
    )


def still_listed_message(name: str) -> str:
    return f"{name} now exists: remove it from NOT_YET_BUILT"


def test_top_level_names_lists_folders_and_module_files(
    tmp_path: Path,
) -> None:
    write_classified_tree(tmp_path)
    assert top_level_names(tmp_path, MADE_UP_ROOT) == [
        "jido.kana",
        "jido.lookup",
        "jido.resolution",
    ]


def test_top_level_names_ignores_init_bytecode_and_other_files(
    tmp_path: Path,
) -> None:
    write_classified_tree(tmp_path)
    (tmp_path / "jido" / "__pycache__").mkdir()
    (tmp_path / "jido" / "__pycache__" / "kana.cpython-312.pyc").touch()
    (tmp_path / "jido" / "py.typed").touch()
    (tmp_path / "jido" / "notes.txt").touch()
    assert top_level_names(tmp_path, MADE_UP_ROOT) == [
        "jido.kana",
        "jido.lookup",
        "jido.resolution",
    ]


def test_top_level_names_counts_a_folder_without_init(
    tmp_path: Path,
) -> None:
    # A data folder such as prompts/ holds no Python, but it is still
    # a name under jido/ that needs a group.
    write_classified_tree(tmp_path)
    (tmp_path / "jido" / "prompts").mkdir()
    (tmp_path / "jido" / "prompts" / "system_prompt.txt").touch()
    assert "jido.prompts" in top_level_names(tmp_path, MADE_UP_ROOT)


def test_top_level_names_ignores_hidden_names(tmp_path: Path) -> None:
    # Tool folders such as .mypy_cache are not modules.
    write_classified_tree(tmp_path)
    (tmp_path / "jido" / ".mypy_cache" / "3.12").mkdir(parents=True)
    (tmp_path / "jido" / ".hidden.py").touch()
    assert top_level_names(tmp_path, MADE_UP_ROOT) == [
        "jido.kana",
        "jido.lookup",
        "jido.resolution",
    ]


def test_hidden_folder_is_not_a_classification_problem(
    tmp_path: Path,
) -> None:
    write_classified_tree(tmp_path)
    (tmp_path / "jido" / ".mypy_cache").mkdir()
    assert classify(tmp_path) == []


def test_classified_tree_passes(tmp_path: Path) -> None:
    write_classified_tree(tmp_path)
    assert classify(tmp_path) == []


def test_new_unclassified_package_fails(tmp_path: Path) -> None:
    write_classified_tree(tmp_path)
    write_module(tmp_path, "jido/cards/furigana.py", "import jido.kana\n")
    assert classify(tmp_path) == [unclassified_message("jido.cards")]


def test_new_unclassified_module_file_fails(tmp_path: Path) -> None:
    write_classified_tree(tmp_path)
    write_module(tmp_path, "jido/runlog.py", "from .kana import x\n")
    assert classify(tmp_path) == [unclassified_message("jido.runlog")]


def test_new_unclassified_data_folder_fails(tmp_path: Path) -> None:
    write_classified_tree(tmp_path)
    (tmp_path / "jido" / "templates").mkdir()
    assert classify(tmp_path) == [unclassified_message("jido.templates")]


def test_typo_in_a_core_name_fails(tmp_path: Path) -> None:
    # The folder is resolution/, but the list says resolutions.
    write_classified_tree(tmp_path)
    classified = tuple(
        "jido.resolutions" if name == "jido.resolution" else name
        for name in MADE_UP_CLASSIFIED
    )
    problems = classify(tmp_path, classified=classified)
    assert problems == [
        unclassified_message("jido.resolution"),
        "jido.resolutions is listed but does not exist: fix the typo "
        "or the rename, or add it to NOT_YET_BUILT if it is not built "
        "yet",
    ]


def test_rename_of_a_built_package_fails(tmp_path: Path) -> None:
    # jido.db was planned, then built as jido/database/: the old name
    # is still in NOT_YET_BUILT, so it passes, but the new folder has
    # no group.
    write_classified_tree(tmp_path)
    write_module(tmp_path, "jido/database/store.py", "import os\n")
    assert classify(tmp_path) == [unclassified_message("jido.database")]


def test_missing_name_in_any_group_fails(tmp_path: Path) -> None:
    # The check is not only for core names: a wiring name with a
    # typo fails the same way.
    write_classified_tree(tmp_path)
    classified = (*MADE_UP_CLASSIFIED, "jido.pipelines")
    problems = classify(tmp_path, classified=classified)
    assert len(problems) == 1
    assert problems[0].startswith("jido.pipelines is listed but does not")


def test_missing_not_yet_built_name_is_skipped(tmp_path: Path) -> None:
    # jido.db is in MADE_UP_CORE and MADE_UP_NOT_YET_BUILT, and its
    # folder does not exist: no problem, and nothing to scan.
    write_classified_tree(tmp_path)
    assert classify(tmp_path) == []
    assert scan_core(tmp_path, MADE_UP_CORE, MADE_UP_JAPANESE) == []


def test_existing_not_yet_built_name_fails(tmp_path: Path) -> None:
    # jido.db has been built but is still in NOT_YET_BUILT.
    write_classified_tree(tmp_path)
    write_module(tmp_path, "jido/db/store.py", "import os\n")
    assert classify(tmp_path) == [still_listed_message("jido.db")]


def test_existing_not_yet_built_module_file_fails(tmp_path: Path) -> None:
    write_classified_tree(tmp_path)
    write_module(tmp_path, "jido/db.py", "import os\n")
    assert classify(tmp_path) == [still_listed_message("jido.db")]


def test_existing_not_yet_built_data_folder_fails(tmp_path: Path) -> None:
    # A data folder counts as built too.
    write_classified_tree(tmp_path)
    (tmp_path / "jido" / "prompts").mkdir()
    assert classify(tmp_path) == [still_listed_message("jido.prompts")]


def test_every_existing_not_yet_built_name_is_reported(
    tmp_path: Path,
) -> None:
    write_classified_tree(tmp_path)
    write_module(tmp_path, "jido/pipeline.py", "import os\n")
    write_module(tmp_path, "jido/db/store.py", "import os\n")
    assert classify(tmp_path) == [
        still_listed_message("jido.db"),
        still_listed_message("jido.pipeline"),
    ]


def test_existing_not_yet_built_name_is_scanned(tmp_path: Path) -> None:
    # jido.db has been built but is still in NOT_YET_BUILT: the
    # classification check reports it, and it is still scanned like
    # any core package.
    write_classified_tree(tmp_path)
    write_module(tmp_path, "jido/db/store.py", "from ..kana import x\n")
    assert classify(tmp_path) == [still_listed_message("jido.db")]
    findings = scan_core(tmp_path, MADE_UP_CORE, MADE_UP_JAPANESE)
    assert boundary_problems(findings, {}) == [
        "jido/db/store.py:1 imports jido.kana (not on the allowlist)"
    ]


def test_existing_not_yet_built_module_file_is_scanned(
    tmp_path: Path,
) -> None:
    write_classified_tree(tmp_path)
    write_module(tmp_path, "jido/db.py", "import jido.lookup.chain\n")
    assert classify(tmp_path) == [still_listed_message("jido.db")]
    findings = scan_core(tmp_path, MADE_UP_CORE, MADE_UP_JAPANESE)
    assert [(item.file, item.module) for item in findings] == [
        ("jido/db.py", "jido.lookup.chain")
    ]


def test_classified_name_may_be_a_single_module_file(
    tmp_path: Path,
) -> None:
    # jido.kana is a file, jido.lookup a folder; both exist.
    write_classified_tree(tmp_path)
    assert classify(tmp_path) == []
    assert module_exists(tmp_path, "jido.kana")
    assert module_exists(tmp_path, "jido.lookup")
    assert not module_exists(tmp_path, "jido.db")


def write_bytecode_only_folder(root: Path, name: str) -> None:
    # What a checkout leaves behind of a package that exists only on
    # another branch: git removes the .py files, but not the ignored
    # bytecode.
    bytecode = root / "jido" / name / "__pycache__"
    bytecode.mkdir(parents=True)
    (bytecode / "__init__.cpython-312.pyc").touch()
    (bytecode / "store.cpython-312.pyc").touch()


def test_bytecode_only_folder_is_not_a_top_level_name(
    tmp_path: Path,
) -> None:
    write_classified_tree(tmp_path)
    write_bytecode_only_folder(tmp_path, "db")
    assert top_level_names(tmp_path, MADE_UP_ROOT) == [
        "jido.kana",
        "jido.lookup",
        "jido.resolution",
    ]


def test_bytecode_only_folder_does_not_exist(tmp_path: Path) -> None:
    write_classified_tree(tmp_path)
    write_bytecode_only_folder(tmp_path, "db")
    assert not module_exists(tmp_path, "jido.db")


def test_bytecode_only_not_yet_built_folder_passes(tmp_path: Path) -> None:
    # jido.db is in MADE_UP_NOT_YET_BUILT: no "now exists" problem and
    # no "not classified" problem.
    assert "jido.db" in MADE_UP_NOT_YET_BUILT
    write_classified_tree(tmp_path)
    write_bytecode_only_folder(tmp_path, "db")
    assert classify(tmp_path) == []


def test_bytecode_only_unlisted_folder_passes(tmp_path: Path) -> None:
    # A package renamed on another branch leaves its old name behind
    # as bytecode; that name is in no group and is not reported.
    write_classified_tree(tmp_path)
    write_bytecode_only_folder(tmp_path, "old_name")
    assert classify(tmp_path) == []


def test_bytecode_only_listed_folder_is_missing(tmp_path: Path) -> None:
    # A classified name that is not marked as not yet built, with
    # only bytecode left, is reported as missing like an absent one.
    write_bytecode_only_folder(tmp_path, "resolution")
    write_module(tmp_path, "jido/__init__.py", "")
    write_module(tmp_path, "jido/kana.py", "import unicodedata\n")
    write_module(tmp_path, "jido/lookup/chain.py", "from .. import kana\n")
    problems = classify(tmp_path)
    assert len(problems) == 1
    assert problems[0].startswith(
        "jido.resolution is listed but does not exist"
    )


def test_bytecode_only_folder_is_not_scanned(tmp_path: Path) -> None:
    write_classified_tree(tmp_path)
    write_bytecode_only_folder(tmp_path, "db")
    assert scan_core(tmp_path, MADE_UP_CORE, MADE_UP_JAPANESE) == []


def test_data_folder_without_init_still_counts(tmp_path: Path) -> None:
    write_classified_tree(tmp_path)
    (tmp_path / "jido" / "prompts").mkdir()
    (tmp_path / "jido" / "prompts" / "system_prompt.txt").touch()
    assert "jido.prompts" in top_level_names(tmp_path, MADE_UP_ROOT)
    assert module_exists(tmp_path, "jido.prompts")
    assert classify(tmp_path) == [still_listed_message("jido.prompts")]


def test_data_folder_with_bytecode_still_counts(tmp_path: Path) -> None:
    # Bytecode next to a real file does not hide the folder.
    write_classified_tree(tmp_path)
    write_bytecode_only_folder(tmp_path, "prompts")
    (tmp_path / "jido" / "prompts" / "system_prompt.txt").touch()
    assert "jido.prompts" in top_level_names(tmp_path, MADE_UP_ROOT)
    assert module_exists(tmp_path, "jido.prompts")


def test_package_with_init_and_bytecode_counts(tmp_path: Path) -> None:
    write_classified_tree(tmp_path)
    write_bytecode_only_folder(tmp_path, "db")
    write_module(tmp_path, "jido/db/__init__.py", "")
    assert "jido.db" in top_level_names(tmp_path, MADE_UP_ROOT)
    assert module_exists(tmp_path, "jido.db")
    assert classify(tmp_path) == [still_listed_message("jido.db")]


def write_bytecode(folder: Path) -> None:
    # A __pycache__ with one bytecode file, inside the given folder.
    bytecode = folder / "__pycache__"
    bytecode.mkdir(parents=True)
    (bytecode / "module.cpython-312.pyc").touch()


def test_subfolder_with_only_bytecode_does_not_count(
    tmp_path: Path,
) -> None:
    # db/sub/__pycache__ and nothing else.
    write_classified_tree(tmp_path)
    write_bytecode(tmp_path / "jido" / "db" / "sub")
    assert not module_exists(tmp_path, "jido.db")
    assert "jido.db" not in top_level_names(tmp_path, MADE_UP_ROOT)
    assert classify(tmp_path) == []


def test_two_levels_of_bytecode_only_folders_do_not_count(
    tmp_path: Path,
) -> None:
    # db/a/b/__pycache__ and nothing else.
    write_classified_tree(tmp_path)
    write_bytecode(tmp_path / "jido" / "db" / "a" / "b")
    assert not module_exists(tmp_path, "jido.db")
    assert "jido.db" not in top_level_names(tmp_path, MADE_UP_ROOT)
    assert classify(tmp_path) == []


def test_bytecode_at_every_level_does_not_count(tmp_path: Path) -> None:
    # db/__pycache__, db/a/__pycache__ and db/a/b/__pycache__.
    write_classified_tree(tmp_path)
    write_bytecode(tmp_path / "jido" / "db")
    write_bytecode(tmp_path / "jido" / "db" / "a")
    write_bytecode(tmp_path / "jido" / "db" / "a" / "b")
    assert not module_exists(tmp_path, "jido.db")
    assert classify(tmp_path) == []


def test_subpackage_with_init_counts(tmp_path: Path) -> None:
    # db/sub/__init__.py.
    write_classified_tree(tmp_path)
    write_module(tmp_path, "jido/db/sub/__init__.py", "")
    assert module_exists(tmp_path, "jido.db")
    assert "jido.db" in top_level_names(tmp_path, MADE_UP_ROOT)
    assert classify(tmp_path) == [still_listed_message("jido.db")]


def test_bytecode_subfolder_beside_a_file_counts(tmp_path: Path) -> None:
    # db/sub/__pycache__ plus db/notes.txt.
    write_classified_tree(tmp_path)
    write_bytecode(tmp_path / "jido" / "db" / "sub")
    (tmp_path / "jido" / "db" / "notes.txt").touch()
    assert module_exists(tmp_path, "jido.db")
    assert "jido.db" in top_level_names(tmp_path, MADE_UP_ROOT)
    assert classify(tmp_path) == [still_listed_message("jido.db")]


def test_bytecode_subfolder_beside_a_data_subfolder_counts(
    tmp_path: Path,
) -> None:
    # db/sub/__pycache__ plus db/other/data.json.
    write_classified_tree(tmp_path)
    write_bytecode(tmp_path / "jido" / "db" / "sub")
    (tmp_path / "jido" / "db" / "other").mkdir()
    (tmp_path / "jido" / "db" / "other" / "data.json").touch()
    assert module_exists(tmp_path, "jido.db")
    assert "jido.db" in top_level_names(tmp_path, MADE_UP_ROOT)
    assert classify(tmp_path) == [still_listed_message("jido.db")]


def test_empty_subfolder_makes_the_folder_count(tmp_path: Path) -> None:
    # Follows from the rule: an empty folder counts, so db/sub (empty)
    # is an entry that counts, and db counts.
    write_classified_tree(tmp_path)
    (tmp_path / "jido" / "db" / "sub").mkdir(parents=True)
    assert module_exists(tmp_path, "jido.db")


def test_hidden_file_beside_bytecode_counts(tmp_path: Path) -> None:
    # Hidden files are not treated specially.
    write_classified_tree(tmp_path)
    write_bytecode(tmp_path / "jido" / "db")
    (tmp_path / "jido" / "db" / ".DS_Store").touch()
    assert module_exists(tmp_path, "jido.db")


def test_empty_folder_counts(tmp_path: Path) -> None:
    # Records the behavior from before the bytecode rule: an empty
    # folder counts as an existing name.
    write_classified_tree(tmp_path)
    (tmp_path / "jido" / "db").mkdir()
    assert "jido.db" in top_level_names(tmp_path, MADE_UP_ROOT)
    assert module_exists(tmp_path, "jido.db")
    assert classify(tmp_path) == [still_listed_message("jido.db")]


def test_empty_unlisted_folder_is_not_classified(tmp_path: Path) -> None:
    write_classified_tree(tmp_path)
    (tmp_path / "jido" / "extra").mkdir()
    assert classify(tmp_path) == [unclassified_message("jido.extra")]


def test_unclassified_and_missing_are_both_reported(
    tmp_path: Path,
) -> None:
    write_classified_tree(tmp_path)
    write_module(tmp_path, "jido/extra.py", "import os\n")
    classified = (*MADE_UP_CLASSIFIED, "jido.missing")
    problems = classify(tmp_path, classified=classified)
    assert problems[0] == unclassified_message("jido.extra")
    assert problems[1].startswith("jido.missing is listed but does not")
    assert len(problems) == 2


# ---------------------------------------------------------------------
# Checking that the groups do not overlap
# ---------------------------------------------------------------------

MADE_UP_GROUPS = {
    "CORE_PACKAGES": ("jido.resolution", "jido.db"),
    "JAPANESE_SPECIFIC": ("jido.kana", "jido.lookup"),
    "WIRING_MODULES": ("jido.pipeline",),
    "OTHER_MODULES": ("jido.prompts",),
}


def with_extra(group: str, name: str) -> dict[str, tuple[str, ...]]:
    # MADE_UP_GROUPS with one more name appended to one group.
    groups = dict(MADE_UP_GROUPS)
    groups[group] = (*groups[group], name)
    return groups


def test_separate_groups_pass() -> None:
    assert group_overlap_problems(MADE_UP_GROUPS) == []


def test_name_in_two_groups_fails() -> None:
    groups = with_extra("JAPANESE_SPECIFIC", "jido.db")
    assert group_overlap_problems(groups) == [
        "jido.db is listed in CORE_PACKAGES and JAPANESE_SPECIFIC: "
        "keep it in one group"
    ]


def test_name_in_three_groups_names_every_group() -> None:
    groups = with_extra("WIRING_MODULES", "jido.kana")
    groups["OTHER_MODULES"] = (*groups["OTHER_MODULES"], "jido.kana")
    assert group_overlap_problems(groups) == [
        "jido.kana is listed in JAPANESE_SPECIFIC, WIRING_MODULES and "
        "OTHER_MODULES: keep it in one group"
    ]


def test_every_overlapping_name_is_reported_in_order() -> None:
    groups = with_extra("WIRING_MODULES", "jido.resolution")
    groups["OTHER_MODULES"] = (*groups["OTHER_MODULES"], "jido.db")
    problems = group_overlap_problems(groups)
    assert [problem.split()[0] for problem in problems] == [
        "jido.db",
        "jido.resolution",
    ]


def test_name_in_one_group_and_not_yet_built_passes(
    tmp_path: Path,
) -> None:
    # jido.db is in CORE_PACKAGES and in MADE_UP_NOT_YET_BUILT. The
    # not-yet-built list is not a group, so it is not compared, and
    # the classification check accepts the missing folder.
    assert "jido.db" in MADE_UP_NOT_YET_BUILT
    assert group_overlap_problems(MADE_UP_GROUPS) == []
    write_classified_tree(tmp_path)
    assert classify(tmp_path) == []


def test_real_not_yet_built_names_also_have_a_group() -> None:
    # The real lists rely on the same rule: every NOT_YET_BUILT name
    # except jido.sentences is in a group as well.
    assert set(NOT_YET_BUILT) - set(CLASSIFIED) == {"jido.sentences"}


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
