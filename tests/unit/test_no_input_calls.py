"""The core never calls input() (design doc 4.4, CLAUDE.md).

Every module under src/jido is parsed, and any call to input() fails
the test. A front end that reads from the keyboard lives in the CLI
package (slice 8), which gets its own exemption when it exists.
"""

import ast
from pathlib import Path

import pytest

SOURCE_ROOT = Path(__file__).resolve().parents[2] / "src" / "jido"


def input_calls(source: str, filename: str) -> list[int]:
    """Return the line numbers of every use of input().

    Reported: a call to input() or to a name bound to it by
    `from builtins import input [as name]`, the line of that import
    itself, and a call to `<module>.input()` where the module name is
    builtins or an alias bound by `import builtins as name`. Imports
    anywhere in the file count, also inside a function.
    """
    tree = ast.parse(source, filename=filename)
    input_names, builtins_names, import_lines = input_bindings(tree)
    lines = set(import_lines)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        function = node.func
        named_input = (
            isinstance(function, ast.Name) and function.id in input_names
        )
        builtins_input = (
            isinstance(function, ast.Attribute)
            and function.attr == "input"
            and isinstance(function.value, ast.Name)
            and function.value.id in builtins_names
        )
        if named_input or builtins_input:
            lines.add(node.lineno)
    return sorted(lines)


def input_bindings(tree: ast.AST) -> tuple[set[str], set[str], list[int]]:
    """Return the names bound to input and to builtins, and imports.

    The first set holds the names that call input() (input itself and
    every alias from `from builtins import input as name`), the second
    the names of the builtins module, and the list the line of every
    `from builtins import input`.
    """
    input_names = {"input"}
    builtins_names = {"builtins"}
    import_lines = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            # A relative import (level > 0) is a module of this
            # package, not the builtins module.
            if node.module != "builtins" or node.level != 0:
                continue
            for alias in node.names:
                if alias.name == "input":
                    input_names.add(alias.asname or alias.name)
                    import_lines.append(node.lineno)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "builtins":
                    builtins_names.add(alias.asname or alias.name)
    return input_names, builtins_names, import_lines


def source_files() -> list[Path]:
    return sorted(SOURCE_ROOT.rglob("*.py"))


def test_source_files_are_found() -> None:
    names = {
        path.relative_to(SOURCE_ROOT).as_posix() for path in source_files()
    }
    assert "resolution/resolver.py" in names
    assert "lookup/chain.py" in names


@pytest.mark.parametrize(
    "path",
    source_files(),
    ids=lambda path: path.relative_to(SOURCE_ROOT).as_posix(),
)
def test_module_never_calls_input(path: Path) -> None:
    source = path.read_text(encoding="utf-8")
    assert input_calls(source, str(path)) == []


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("answer = input()", [1]),
        ("x = 1\nanswer = input('Choose: ')", [2]),
        ("import builtins\nbuiltins.input()", [2]),
        ("def f():\n    return input()", [2]),
        ("values = [input() for _ in range(2)]", [1]),
        ("# input()\ntext = 'input()'", []),  # comment and string
        ("def input_word(): pass\ninput_word()", []),
        ("reader.input()", []),  # a method of another object
        ("input_text = 1", []),
    ],
)
def test_input_calls_finder(source: str, expected: list[int]) -> None:
    assert input_calls(source, "<test>") == expected


# Sources that reach input() through an import. The import line of
# `from builtins import input` is reported too, because the name can
# be passed on and called elsewhere without a call the scan sees.
ALIASED_SOURCES = [
    pytest.param(
        "from builtins import input as ask\nanswer = ask()",
        [1, 2],
        id="from-import-as",
    ),
    pytest.param(
        "from builtins import input\nanswer = input('Choose: ')",
        [1, 2],
        id="from-import",
    ),
    pytest.param(
        "from builtins import len, input as ask\n\n\ndef f():\n"
        "    return ask()",
        [1, 5],
        id="from-import-among-others",
    ),
    pytest.param(
        "from builtins import input as ask\nreader = ask",
        [1],
        id="from-import-never-called",
    ),
    pytest.param(
        "import builtins\nanswer = builtins.input('Choose: ')",
        [2],
        id="import-builtins",
    ),
    pytest.param(
        "import builtins as b\nanswer = b.input()",
        [2],
        id="import-builtins-as",
    ),
    pytest.param(
        "import os, builtins as b\n\n\ndef f():\n    return b.input()",
        [5],
        id="import-builtins-as-among-others",
    ),
    pytest.param(
        "def f():\n    import builtins as b\n    return b.input()",
        [3],
        id="import-inside-a-function",
    ),
]


@pytest.mark.parametrize(("source", "expected"), ALIASED_SOURCES)
def test_input_calls_finder_follows_imports(
    source: str, expected: list[int]
) -> None:
    assert input_calls(source, "<test>") == expected


CLEAN_MODULE = """\
\"\"\"A module that reads no input.\"\"\"

import builtins
import os as b
from builtins import len as size
from sys import stdin as input_stream


def count(words: list[str]) -> int:
    reader = b.path
    ask = builtins.print
    ask(reader)
    return size(words) + len(input_stream.name)
"""


def test_input_calls_finder_passes_a_clean_module() -> None:
    assert input_calls(CLEAN_MODULE, "<test>") == []


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        # An alias of another module named b does not count.
        ("import os as b\nb.input()", []),
        # A from-import of another module's input does not count.
        ("from reader import input as ask\nask()", []),
        # A relative import of input does not count either.
        ("from .builtins import input as ask\nask()", []),
    ],
)
def test_input_calls_finder_ignores_other_modules(
    source: str, expected: list[int]
) -> None:
    assert input_calls(source, "<test>") == expected
