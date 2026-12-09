"""Find imports that cross the language boundary.

The shared (core) packages must not use Japanese-specific modules,
except for the imports an allowlist records. scan_core parses every
.py file of the core packages with `ast` and returns each import of
a Japanese-specific module; boundary_problems compares the findings
with the allowlist.

Every kind of import statement counts, wherever it stands: at the
top of a file, inside a function, or under `if TYPE_CHECKING`.
Relative imports are resolved to absolute module names first. A
dynamic import (importlib.import_module or __import__ with a string)
is not an import statement, so the scan does not see it.
"""

import ast
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

PACKAGE_FILE_NAME = "__init__.py"
MODULE_SEPARATOR = "."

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
    return name.rpartition(MODULE_SEPARATOR)[0]


def absolute_module(node: ast.ImportFrom, package: str, file: str) -> str:
    """Return the absolute module of a `from ... import` statement.

    A level of 1 means the containing package, each further level
    one package up. Raises ValueError for a relative import that
    goes above the top-level package, as Python itself would fail.
    """
    if node.level == 0:
        return node.module or ""
    package_parts = package.split(MODULE_SEPARATOR) if package else []
    levels_up = node.level - 1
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


def scan_core(
    source_root: Path,
    core_packages: Sequence[str],
    japanese_specific: Sequence[str],
) -> list[ImportFinding]:
    """Return the Japanese-specific imports of every core package.

    A core package that does not exist yet is skipped.
    """
    findings = []
    for package in core_packages:
        folder = package_folder(source_root, package)
        if not folder.is_dir():
            continue
        for path in sorted(folder.rglob("*.py")):
            findings += scan_file(path, source_root, japanese_specific)
    return findings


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
