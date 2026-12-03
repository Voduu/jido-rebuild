"""Smoke test: the jido package is installed and importable."""

import jido


def test_jido_package_imports() -> None:
    assert jido.__name__ == "jido"
