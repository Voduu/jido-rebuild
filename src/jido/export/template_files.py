"""Read the card template and CSS files shipped with the package.

The five files live in `jido/templates/` (design doc 5.2, 11.10) and
are copies of the reference files at commit 65acd37. The four HTML
files are unchanged. model_css.txt differs by removed rules that no
template uses: the duplicate .screenshot block, the remaining
.screenshot block, four unused custom properties, two selectors that
a broader selector in the same rule covers, and a commented-out
rule. Two of the files have no final newline, so the text is
returned exactly as stored. A missing file raises, with no fallback
to a built-in default (5.2).
"""

from importlib.resources import files

# Where the template files sit inside the jido package.
TEMPLATE_FOLDER = "templates"

# The front and back of "Card 1" (recognition) and "Card 2" (audio),
# and the note type's CSS (design doc 5.2).
CARD1_FRONT_FILE_NAME = "card1_front.html"
CARD1_BACK_FILE_NAME = "card1_back.html"
CARD2_FRONT_FILE_NAME = "card2_front.html"
CARD2_BACK_FILE_NAME = "card2_back.html"
MODEL_CSS_FILE_NAME = "model_css.txt"


def load_template_text(file_name: str) -> str:
    """Return the text of one packaged template file, unchanged.

    The file is read as UTF-8 (the CSS holds an en dash). Nothing is
    stripped and no newline is added. A name that is not a file in
    the templates folder raises the FileNotFoundError of read_text.
    """
    template_file = files("jido").joinpath(TEMPLATE_FOLDER, file_name)
    return template_file.read_text(encoding="utf-8")
