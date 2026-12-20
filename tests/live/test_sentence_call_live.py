r"""Hand-run live test of the sentence call (design doc 14.6).

It makes one real Anthropic call with the prompt, word, model and
max_tokens of scripts/save_api_replies.py and checks the shape of the
reply. Run it when the prompt or the model changes:

    pytest -m live tests/live/test_sentence_call_live.py -v

The module is marked `live`, so a plain `pytest` leaves it out (the
marker is excluded in pyproject.toml's addopts). It skips when
ANTHROPIC_API_KEY is not set, and when known_grammar.txt is not in
the data folder ($JIDO_DATA_DIR, with the data folder at the
repository root as the default, whatever folder pytest runs from).
The call costs money.
"""

import importlib.util
import os
from pathlib import Path
from types import ModuleType

import pytest

from jido.sentences.call import generate_reply, make_client
from jido.sentences.reply import first_text, parse_reply

pytestmark = pytest.mark.live

# This file is tests/live/, two folders below the root.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "save_api_replies.py"
DATA_DIR_VARIABLE = "JIDO_DATA_DIR"
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
API_KEY_VARIABLE = "ANTHROPIC_API_KEY"


def load_script() -> ModuleType:
    # The script holds the request constants, so the test and the
    # fixtures use the same prompt, word, model and max_tokens.
    spec = importlib.util.spec_from_file_location(
        "save_api_replies", SCRIPT_PATH
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SAVE = load_script()


def data_dir() -> Path:
    # $JIDO_DATA_DIR keeps its meaning as given (a relative value is
    # still relative to the current folder, as for the script).
    return Path(os.environ.get(DATA_DIR_VARIABLE, DEFAULT_DATA_DIR))


def test_real_reply_has_the_expected_shape() -> None:
    # The skips live in the test, not at import: a plain pytest
    # deselects the module by its marker and never runs this.
    api_key = os.environ.get(API_KEY_VARIABLE, "").strip()
    if not api_key:
        pytest.skip(f"{API_KEY_VARIABLE} is not set")
    folder = data_dir()
    if not SAVE.grammar_path(folder).is_file():
        pytest.skip(
            f"known_grammar.txt is not in {folder} "
            f"(set {DATA_DIR_VARIABLE} to the folder that holds it)"
        )

    system_prompt, user_message = SAVE.build_request(SAVE.read_grammar(folder))
    response = generate_reply(
        make_client(api_key),
        system_prompt,
        user_message,
        SAVE.MODEL,
        SAVE.MAX_TOKENS,
    )

    assert response.stop_reason == "end_turn"
    text = first_text(response)
    assert text, "the response has no text block"
    parsed = parse_reply(text)
    assert parsed.problem is None, f"{parsed.problem}: {text}"
    assert "<span" in parsed.japanese
    assert "<span" in parsed.english
