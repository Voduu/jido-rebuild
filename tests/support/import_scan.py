"""Find imports that cross the language boundary.

The shared (core) packages must not use Japanese-specific modules,
except for the imports an allowlist records. scan_core parses every
.py file of the core packages with `ast` and returns each import of
a Japanese-specific module; boundary_problems compares the findings
with the allowlist.

Every kind of import statement counts, wherever it stands: at the
top of a file, inside a function, or under `if TYPE_CHECKING`.
Relative imports are resolved to absolute module names first.

What the scan does not see:

- A dynamic import (importlib.import_module or __import__ with a
  string) is not an import statement.
- A use through attribute access. After `import jido`, which is
  allowed because jido is the shared root, a call such as
  `jido.lookup.chain.find_word_matches(...)` works whenever another
  module has already imported jido.lookup.chain. Only import
  statements are read, so that call is not reported.
- `src/jido/__init__.py` is not scanned. If it imports a
  Japanese-specific module, a core file that uses `import jido`
  plus attribute access reaches that module unseen.
- `.pyi` stub files are not scanned; only `.py` files are read.
- A package-level allowlist entry covers its submodules imported
  by name (see "How an import is recorded" below).

How an import is recorded: `from jido.lookup import chain` (or
`from ..lookup import chain`) is recorded as jido.lookup, the module
it names, and not as jido.lookup.chain. The names after `import` are
only checked one by one when the module itself is not
Japanese-specific (as in `from jido import kana`). So an allowlist
entry for a package, such as jido.lookup, also covers every
submodule imported by name from it, while `from jido.lookup.chain
import x` and `import jido.lookup.chain` need their own entry for
jido.lookup.chain.

A core package may be a folder (jido/db/) or a single module file
(jido/db.py); scan_core reads both. classification_problems checks
that every top-level name under jido/ is assigned to a group, that
every name a group lists exists, unless it is not built yet, and
that no name marked as not built yet exists. group_overlap_problems
checks that no name is in more than one group.
"""

import ast
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

PACKAGE_FILE_NAME = "__init__.py"
BYTECODE_FOLDER_NAME = "__pycache__"
# Names that start with a dot are tool folders (.mypy_cache) or
# hidden files, never modules.
HIDDEN_NAME_PREFIX = "."
MODULE_SUFFIX = ".py"
MODULE_SEPARATOR = "."

# ast.ImportFrom.level: 0 for an absolute import, 1 for `from .`
# (the containing package), 2 for `from ..`, and so on.
ABSOLUTE_IMPORT_LEVEL = 0
CONTAINING_PACKAGE_LEVEL = 1

# The key of an allowlist entry: (core file, imported module).
AllowlistKey = tuple[str, str]


@dataclass(frozen=True, slots=True)
class ImportFinding:
    """One import of a Japanese-specific module in a core file.

    `file` is the path relative to the source root, such as
    "jido/resolution/driver.py". `names` holds the names a
    `from ... import` takes; it is empty for `import x`, which takes
    the whole module.
    """

    file: str
    line: int
    module: str
    names: tuple[str, ...]

    @property
    def allowlist_key(self) -> AllowlistKey:
        """Return the (file, module) pair the allowlist uses."""
        return (self.file, self.module)


def is_within(module: str, packages: Iterable[str]) -> bool:
    """Return True when the module is one of the packages or below.

    "jido.lookup.matching" is within "jido.lookup", but
    "jido.lookups" is not.
    """
    return any(
        module == package or module.startswith(package + MODULE_SEPARATOR)
        for package in packages
    )


def module_name(path: Path, source_root: Path) -> str:
    """Return the dotted module name of a file under the source root.

    The `__init__.py` of a package is named after the package.
    """
    parts = list(path.relative_to(source_root).with_suffix("").parts)
    if path.name == PACKAGE_FILE_NAME:
        parts.pop()
    return MODULE_SEPARATOR.join(parts)


def containing_package(path: Path, source_root: Path) -> str:
    """Return the package a relative import in the file starts from.

    For a package's `__init__.py` that is the package itself; for
    any other file it is the package that holds the file.
    """
    name = module_name(path, source_root)
    if path.name == PACKAGE_FILE_NAME:
        return name
    parent, _separator, _last_part = name.rpartition(MODULE_SEPARATOR)
    return parent


def absolute_module(node: ast.ImportFrom, package: str, file: str) -> str:
    """Return the absolute module of a `from ... import` statement.

    A level of 1 means the containing package, each further level
    one package up. Raises ValueError for a relative import that
    goes above the top-level package, as Python itself would fail.
    """
    if node.level == ABSOLUTE_IMPORT_LEVEL:
        return node.module or ""
    package_parts = package.split(MODULE_SEPARATOR) if package else []
    levels_up = node.level - CONTAINING_PACKAGE_LEVEL
    if levels_up >= len(package_parts):
        message = (
            f"{file}:{node.lineno}: relative import goes above the "
            "top-level package"
        )
        raise ValueError(message)
    base_parts = package_parts[: len(package_parts) - levels_up]
    if node.module:
        base_parts.append(node.module)
    return MODULE_SEPARATOR.join(base_parts)


def from_import_findings(
    node: ast.ImportFrom,
    module: str,
    file: str,
    japanese_specific: Sequence[str],
) -> list[ImportFinding]:
    """Return the findings of one `from ... import` statement.

    `from jido.lookup.matching import Match` imports from the module
    itself. `from jido import kana` imports a submodule by name, so
    each name is checked as `module.name` as well.

    When the module itself is Japanese-specific, the names are not
    checked one by one: `from jido.lookup import chain` is recorded
    as jido.lookup only (see the module docstring).
    """
    names = tuple(alias.name for alias in node.names)
    if is_within(module, japanese_specific):
        return [ImportFinding(file, node.lineno, module, names)]
    findings = []
    for name in names:
        submodule = f"{module}{MODULE_SEPARATOR}{name}"
        if is_within(submodule, japanese_specific):
            findings.append(
                ImportFinding(file, node.lineno, submodule, (name,))
            )
    return findings


def scan_file(
    path: Path, source_root: Path, japanese_specific: Sequence[str]
) -> list[ImportFinding]:
    """Return every Japanese-specific import in one file."""
    file = path.relative_to(source_root).as_posix()
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=file)
    package = containing_package(path, source_root)
    findings = []
    # ast.walk visits every node, so imports inside functions and
    # under `if TYPE_CHECKING` are found as well.
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if is_within(alias.name, japanese_specific):
                    findings.append(
                        ImportFinding(file, node.lineno, alias.name, ())
                    )
        elif isinstance(node, ast.ImportFrom):
            module = absolute_module(node, package, file)
            findings += from_import_findings(
                node, module, file, japanese_specific
            )
    return sorted(findings, key=lambda finding: finding.line)


def package_folder(source_root: Path, package: str) -> Path:
    """Return the folder of a dotted package name."""
    return source_root.joinpath(*package.split(MODULE_SEPARATOR))


def module_file(source_root: Path, package: str) -> Path:
    """Return the single-file form of a dotted name (jido/db.py)."""
    folder = package_folder(source_root, package)
    return folder.with_name(folder.name + MODULE_SUFFIX)


def package_files(source_root: Path, package: str) -> list[Path]:
    """Return every .py file of a package, in a stable order.

    The module file comes first, then the folder's files. A package
    that does not exist has no files.
    """
    files = []
    single_file = module_file(source_root, package)
    if single_file.is_file():
        files.append(single_file)
    folder = package_folder(source_root, package)
    if folder.is_dir():
        files += sorted(folder.rglob("*" + MODULE_SUFFIX))
    return files


def folder_counts(folder: Path) -> bool:
    """Return True when the folder counts as a package or data folder.

    A folder does not count when it has at least one entry and every
    entry is either `__pycache__` or a subfolder that does not count
    by this same rule. Git ignores bytecode, so a checkout to a branch
    without the package removes its .py files and leaves those
    folders behind, in subpackages too. An empty folder still counts,
    as it did before this rule. Hidden files are not treated
    specially: one beside `__pycache__` makes the folder count.
    """
    if not folder.is_dir():
        return False
    entries = list(folder.iterdir())
    if not entries:
        return True
    # The folder counts as soon as one entry is something other than
    # bytecode or a subfolder that itself does not count.
    for entry in entries:
        if entry.name == BYTECODE_FOLDER_NAME:
            continue
        if entry.is_dir() and not folder_counts(entry):
            continue
        return True
    return False


def module_exists(source_root: Path, name: str) -> bool:
    """Return True when the name exists as a folder or a .py file.

    The folder must count by folder_counts.
    """
    return (
        folder_counts(package_folder(source_root, name))
        or module_file(source_root, name).is_file()
    )


def scan_core(
    source_root: Path,
    core_packages: Sequence[str],
    japanese_specific: Sequence[str],
) -> list[ImportFinding]:
    """Return the Japanese-specific imports of every core package.

    A core package is read whether it is a folder, a single module
    file, or both. A core package that does not exist is skipped;
    classification_problems decides whether that is allowed.
    """
    findings = []
    for package in core_packages:
        for path in package_files(source_root, package):
            findings += scan_file(path, source_root, japanese_specific)
    return findings


def top_level_names(source_root: Path, root_package: str) -> list[str]:
    """Return the dotted name of everything directly under the root.

    A folder counts whether or not it holds an `__init__.py`, since a
    data folder such as prompts/ needs a group too, but it must count
    by folder_counts, so a folder left with only `__pycache__` is
    skipped. A file counts only when it is a .py module.
    `__init__.py` and `__pycache__` belong to the root package itself
    and are left out, and so is every hidden name (one that starts
    with a dot).
    """
    names = []
    for entry in package_folder(source_root, root_package).iterdir():
        if entry.name in (PACKAGE_FILE_NAME, BYTECODE_FOLDER_NAME):
            continue
        if entry.name.startswith(HIDDEN_NAME_PREFIX):
            continue
        if entry.is_dir():
            if folder_counts(entry):
                names.append(f"{root_package}{MODULE_SEPARATOR}{entry.name}")
        elif entry.suffix == MODULE_SUFFIX:
            names.append(f"{root_package}{MODULE_SEPARATOR}{entry.stem}")
    return sorted(names)


def classification_problems(
    source_root: Path,
    root_package: str,
    classified: Iterable[str],
    not_yet_built: Iterable[str],
) -> list[str]:
    """Return a message for each classification problem.

    Three problems are reported, in this order, each list sorted:

    - a top-level name under the root that no group lists;
    - a name a group lists that does not exist and is not marked as
      not yet built (a typo, or a package that was renamed);
    - a name marked as not yet built that exists, so the mark is
      out of date. scan_core still reads that package.
    """
    classified = set(classified)
    not_yet_built = set(not_yet_built)
    problems = [
        f"{name} is not classified: add it to CORE_PACKAGES, "
        "JAPANESE_SPECIFIC, WIRING_MODULES or OTHER_MODULES"
        for name in top_level_names(source_root, root_package)
        if name not in classified
    ]
    for name in sorted(classified - not_yet_built):
        if not module_exists(source_root, name):
            problems.append(
                f"{name} is listed but does not exist: fix the typo or "
                "the rename, or add it to NOT_YET_BUILT if it is not "
                "built yet"
            )
    for name in sorted(not_yet_built):
        if module_exists(source_root, name):
            problems.append(f"{name} now exists: remove it from NOT_YET_BUILT")
    return problems


def group_overlap_problems(
    groups: Mapping[str, Sequence[str]],
) -> list[str]:
    """Return a message for each name listed in more than one group.

    `groups` maps a group's name (such as "CORE_PACKAGES") to its
    module names. The message names the groups in the order of the
    mapping; the names are reported in sorted order.
    """
    groups_of_name: dict[str, list[str]] = {}
    for group, names in groups.items():
        for name in names:
            groups_of_name.setdefault(name, []).append(group)
    problems = []
    for name in sorted(groups_of_name):
        group_names = groups_of_name[name]
        if len(group_names) > 1:
            problems.append(
                f"{name} is listed in {join_group_names(group_names)}: "
                "keep it in one group"
            )
    return problems


def join_group_names(group_names: Sequence[str]) -> str:
    """Join names as "A and B" or "A, B and C"."""
    *leading, last = group_names
    return f"{', '.join(leading)} and {last}"


def boundary_problems(
    findings: Sequence[ImportFinding],
    allowlist: Mapping[AllowlistKey, str],
) -> list[str]:
    """Return a message for each problem; an empty list passes.

    A problem is an import that is not on the allowlist, or an
    allowlist entry that no longer occurs (so the list shrinks as
    the leaks are removed).
    """
    problems = [
        f"{finding.file}:{finding.line} imports {finding.module} "
        "(not on the allowlist)"
        for finding in findings
        if finding.allowlist_key not in allowlist
    ]
    found_keys = {finding.allowlist_key for finding in findings}
    for file, module in allowlist:
        if (file, module) not in found_keys:
            problems.append(
                f"{file} no longer imports {module}: delete the "
                "allowlist entry"
            )
    return problems
