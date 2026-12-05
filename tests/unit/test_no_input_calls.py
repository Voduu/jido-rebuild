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
    """Return the line numbers of every call to input()."""
    tree = ast.parse(source, filename=filename)
    lines = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        function = node.func
        named_input = isinstance(function, ast.Name) and function.id == "input"
        builtins_input = (
            isinstance(function, ast.Attribute)
            and function.attr == "input"
            and isinstance(function.value, ast.Name)
            and function.value.id == "builtins"
        )
        if named_input or builtins_input:
            lines.append(node.lineno)
    return lines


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
