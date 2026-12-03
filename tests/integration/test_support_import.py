"""Check that a test can import a helper from tests/support."""

from support.example_helper import HELPER_GREETING, describe_helper


def test_support_helper_is_importable() -> None:
    assert describe_helper() == HELPER_GREETING
