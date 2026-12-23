"""Tests for the packaged template files and their loader."""

import hashlib
from importlib.resources import files

import pytest

from jido.export.template_files import (
    CARD1_BACK_FILE_NAME,
    CARD1_FRONT_FILE_NAME,
    CARD2_BACK_FILE_NAME,
    CARD2_FRONT_FILE_NAME,
    MODEL_CSS_FILE_NAME,
    TEMPLATE_FOLDER,
    load_template_text,
)

# SHA-1 of each shipped file. The four HTML files are the reference
# files at commit 65acd37, byte-for-byte (Task 98 survey). model_css.txt
# differs from the reference by removed rules that no template uses
# (Tasks 103 and 104); the reference file's SHA-1 is
# 1445457deb377d3cc7dfccb908afd4e2a9c0930f.
SHIPPED_SHA1 = {
    CARD1_FRONT_FILE_NAME: "5bf60a4a3a4e4e88e4597b098c6b4f66564ff873",
    CARD1_BACK_FILE_NAME: "2e51354ff60566ec2292fcfb2773ab092be98fd6",
    CARD2_FRONT_FILE_NAME: "8f326044d8bf1577b4929fc673cd1c1e4b0ffb94",
    CARD2_BACK_FILE_NAME: "a5a1cf4573c26861d91ef2254753ecc8d08d0767",
    MODEL_CSS_FILE_NAME: "a93e896a3bcc10a62d588435dc64f6a02eefb0b5",
}

ALL_FILE_NAMES = list(SHIPPED_SHA1)

EN_DASH = "\u2013"


def packaged_bytes(file_name: str) -> bytes:
    # Read through the package folder, never from ~/repos/jido.
    return files("jido").joinpath(TEMPLATE_FOLDER, file_name).read_bytes()


@pytest.mark.parametrize("file_name", ALL_FILE_NAMES)
def test_shipped_file_matches_its_sha1(file_name: str) -> None:
    digest = hashlib.sha1(packaged_bytes(file_name)).hexdigest()
    assert digest == SHIPPED_SHA1[file_name]


@pytest.mark.parametrize("file_name", ALL_FILE_NAMES)
def test_loaded_text_equals_the_file_bytes_decoded(file_name: str) -> None:
    expected = packaged_bytes(file_name).decode("utf-8")
    assert load_template_text(file_name) == expected


@pytest.mark.parametrize(
    "file_name", [CARD1_FRONT_FILE_NAME, MODEL_CSS_FILE_NAME]
)
def test_file_without_a_final_newline_comes_back_without_one(
    file_name: str,
) -> None:
    # The reference files end without a newline; the loader adds none.
    assert not load_template_text(file_name).endswith("\n")


def test_file_with_a_final_newline_keeps_it() -> None:
    # The loader strips nothing.
    assert load_template_text(CARD1_BACK_FILE_NAME).endswith("\n")


def test_css_keeps_its_en_dash() -> None:
    # The comment "(1–4)" holds U+2013, so the file is read as UTF-8.
    assert EN_DASH in load_template_text(MODEL_CSS_FILE_NAME)


def test_unknown_file_name_raises_file_not_found() -> None:
    with pytest.raises(FileNotFoundError):
        load_template_text("card3_front.html")
