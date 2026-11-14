"""Reader for PDF scripts (.pdf), keeping indentation and centering.

pdfplumber gives the exact position of every text line on the page, in points:
- a line is "indented" when it starts clearly right of the page's left margin
  (the leftmost text of the page);
- a line is "centered" when it is indented and its middle sits near the middle
  of the page (a full-width line also has its middle there, hence the indent check).
Vertical gaps larger than a normal line spacing become blank lines, which
separate blocks (character + dialog) as in the original layout.
Bold and italic come from the font names embedded in the PDF ("Arial-BoldMT"),
for the whole line and for each part of it (the runs).
"""

from pathlib import Path

import pdfplumber
from pdfplumber.page import Page

from easy_saga.core.script_analysis.script_line import ScriptLine, TextRun, locate_text_runs

# A line starting at least this far (in points, 18 pt = 0.25 inch) right of the margin is indented.
_MIN_INDENT_POINTS = 18
# A line is centered when its middle is within this share of the page width from the page middle.
_CENTER_TOLERANCE_RATIO = 0.05
# A gap above a line taller than this many line heights means there was an empty line.
_BLANK_LINE_GAP_RATIO = 1.0
# Words found in font names of bold and italic fonts (compared in lower case).
_BOLD_FONT_NAME_MARKERS = ("bold", "black", "heavy")
_ITALIC_FONT_NAME_MARKERS = ("italic", "oblique")
# Embedded fonts are named "ABCDEF+Arial-BoldMT": subset prefix, family, then style.
_SUBSET_PREFIX_SEPARATOR = "+"
_FONT_STYLE_SEPARATORS = ("-", ",")


def read_pdf_file(path: Path) -> list[ScriptLine]:
    """Return the lines of every page of a .pdf file, pages separated by a blank line.

    Scanned PDFs (images only) have no text layer and give no lines.
    """
    script_lines: list[ScriptLine] = []
    with pdfplumber.open(str(path)) as pdf_document:
        for page in pdf_document.pages:
            page_lines = _read_page_lines(page)
            if script_lines and page_lines:
                script_lines.append(ScriptLine(text=""))
            script_lines.extend(page_lines)
    return script_lines


def _read_page_lines(page: Page) -> list[ScriptLine]:
    """Convert the positioned text lines of one page to ScriptLines."""
    positioned_lines = page.extract_text_lines()
    if not positioned_lines:
        return []
    left_margin = min(positioned_line["x0"] for positioned_line in positioned_lines)
    page_lines: list[ScriptLine] = []
    previous_line_bottom = None
    for positioned_line in positioned_lines:
        if _has_blank_line_above(positioned_line, previous_line_bottom):
            page_lines.append(ScriptLine(text=""))
        page_lines.append(_convert_positioned_line(positioned_line, left_margin, page.width))
        previous_line_bottom = positioned_line["bottom"]
    return page_lines


def _has_blank_line_above(positioned_line: dict, previous_line_bottom: float | None) -> bool:
    """True if the vertical gap above the line is larger than a normal line spacing."""
    if previous_line_bottom is None:
        return False
    line_height = positioned_line["bottom"] - positioned_line["top"]
    gap_above = positioned_line["top"] - previous_line_bottom
    return gap_above > line_height * _BLANK_LINE_GAP_RATIO


def _convert_positioned_line(positioned_line: dict, left_margin: float, page_width: float) -> ScriptLine:
    """Measure where one text line sits horizontally on the page."""
    line_start, line_end = positioned_line["x0"], positioned_line["x1"]
    is_indented = line_start - left_margin >= _MIN_INDENT_POINTS
    line_middle = (line_start + line_end) / 2
    is_near_page_middle = abs(line_middle - page_width / 2) <= page_width * _CENTER_TOLERANCE_RATIO
    visible_font_names = [
        character["fontname"].lower() for character in positioned_line["chars"] if character["text"].strip()
    ]
    return ScriptLine(
        text=positioned_line["text"],
        is_centered=is_indented and is_near_page_middle,
        is_bold=_do_all_fonts_contain(visible_font_names, _BOLD_FONT_NAME_MARKERS),
        is_italic=_do_all_fonts_contain(visible_font_names, _ITALIC_FONT_NAME_MARKERS),
        is_indented=is_indented,
        runs=_read_text_runs(positioned_line),
    )


def _read_text_runs(positioned_line: dict) -> tuple[TextRun, ...]:
    """Formatting of each character from its font name and size; same-looking neighbors are joined."""
    formatted_pieces = []
    for character in positioned_line["chars"]:
        font_name = character["fontname"]
        run_format = TextRun(
            start=0,
            end=0,
            is_bold=_does_font_contain(font_name.lower(), _BOLD_FONT_NAME_MARKERS),
            is_italic=_does_font_contain(font_name.lower(), _ITALIC_FONT_NAME_MARKERS),
            font_family=_get_font_family(font_name),
            font_size=round(float(character.get("size", 0.0)), 1),
        )
        formatted_pieces.append((character["text"], run_format))
    return locate_text_runs(positioned_line["text"], formatted_pieces)


def _get_font_family(font_name: str) -> str:
    """ "ABCDEF+Arial-BoldMT" -> "Arial"."""
    family_name = font_name.split(_SUBSET_PREFIX_SEPARATOR)[-1]
    for style_separator in _FONT_STYLE_SEPARATORS:
        family_name = family_name.split(style_separator)[0]
    return family_name


def _do_all_fonts_contain(font_names: list[str], markers: tuple[str, ...]) -> bool:
    """True if there is text and every character's font name contains one of the markers."""
    return bool(font_names) and all(_does_font_contain(font_name, markers) for font_name in font_names)


def _does_font_contain(font_name: str, markers: tuple[str, ...]) -> bool:
    """True if the (lower-case) font name contains one of the markers."""
    return any(marker in font_name for marker in markers)
