"""Reader for PDF scripts (.pdf), keeping indentation and centering.

pdfplumber gives the exact position of every text line on the page, in points:
- a line is "indented" when it starts clearly right of the page's left margin
  (the leftmost text of the page);
- a line is "centered" when it is indented and its middle sits near the middle
  of the page (a full-width line also has its middle there, hence the indent check).
Vertical gaps larger than a normal line spacing become blank lines, which
separate blocks (character + dialog) as in the original layout.
A PDF stores printed lines, not paragraphs: a line is marked `continues_previous_line` when the
word processor wrapped it out of the previous one (its first word would not fit at the end of the
previous line), also over a page break; the analysis joins them back (`paragraph_joining`).
Bold and italic come from the font names embedded in the PDF ("Arial-BoldMT"),
for the whole line and for each part of it (the runs).
"""

from dataclasses import dataclass, replace
from pathlib import Path

import pdfplumber
from pdfplumber.page import Page

from easy_saga.core.episode.script.script_line import ScriptLine, TextRun, locate_text_runs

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
# Lines starting within this many points of each other start at the same left (same column).
_SAME_LEFT_TOLERANCE_POINTS = 3
# Width of a space, as a share of the font size, added to the first word that did not fit.
_SPACE_WIDTH_RATIO = 0.25


@dataclass(frozen=True)
class _PrintedLineEnd:
    """Where a printed line starts and ends, and how far right its column goes (in points)."""

    start: float
    end: float
    column_right: float


def read_pdf_file(path: Path) -> list[ScriptLine]:
    """Return the lines of every page of a .pdf file, pages separated by a blank line.

    Scanned PDFs (images only) have no text layer and give no lines.
    """
    script_lines: list[ScriptLine] = []
    previous_page_last_line_end = None
    with pdfplumber.open(str(path)) as pdf_document:
        for page in pdf_document.pages:
            page_lines, last_line_end = _read_page_lines(page, previous_page_last_line_end)
            # A paragraph going on over the page break gets no blank line between its parts.
            if script_lines and page_lines and not page_lines[0].continues_previous_line:
                script_lines.append(ScriptLine(text=""))
            script_lines.extend(page_lines)
            previous_page_last_line_end = last_line_end or previous_page_last_line_end
    return script_lines


def _read_page_lines(
    page: Page, previous_page_last_line_end: _PrintedLineEnd | None
) -> tuple[list[ScriptLine], _PrintedLineEnd | None]:
    """Convert the positioned text lines of one page to ScriptLines; also return where its last line ends."""
    positioned_lines = page.extract_text_lines()
    if not positioned_lines:
        return [], None
    left_margin = min(positioned_line["x0"] for positioned_line in positioned_lines)
    page_lines: list[ScriptLine] = []
    previous_line_bottom = None
    previous_line_end = previous_page_last_line_end
    for positioned_line in positioned_lines:
        has_blank_line_above = _has_blank_line_above(positioned_line, previous_line_bottom)
        if has_blank_line_above:
            page_lines.append(ScriptLine(text=""))
        script_line = _convert_positioned_line(positioned_line, left_margin, page.width)
        if not has_blank_line_above and _is_wrapped_from(previous_line_end, positioned_line):
            script_line = replace(script_line, continues_previous_line=True)
        page_lines.append(script_line)
        previous_line_bottom = positioned_line["bottom"]
        previous_line_end = _PrintedLineEnd(
            positioned_line["x0"], positioned_line["x1"], _find_column_right(positioned_lines, positioned_line)
        )
    return page_lines, previous_line_end


def _find_column_right(positioned_lines: list[dict], positioned_line: dict) -> float:
    """How far right the lines starting at the same left as this one go: the right edge of its column."""
    return max(
        other_line["x1"]
        for other_line in positioned_lines
        if abs(other_line["x0"] - positioned_line["x0"]) <= _SAME_LEFT_TOLERANCE_POINTS
    )


def _is_wrapped_from(previous_line_end: _PrintedLineEnd | None, positioned_line: dict) -> bool:
    """True if the word processor wrapped this line out of the previous one.

    It did when the line starts at the same left (not indented further) and its first word would not
    have fit in the room left at the end of the previous line: a paragraph ending there would have left
    that room empty only by chance.
    """
    if previous_line_end is None:
        return False
    if positioned_line["x0"] > previous_line_end.start + _SAME_LEFT_TOLERANCE_POINTS:
        return False
    room_left = previous_line_end.column_right - previous_line_end.end
    return room_left < _measure_first_word_width(positioned_line)


def _measure_first_word_width(positioned_line: dict) -> float:
    """Width of the line's first word plus a space, in points.

    Many PDFs store no space characters (words are only placed apart): the word's characters are
    the first visible ones, as many as the letters of the first word of the text.
    """
    text_words = positioned_line["text"].split()
    if not text_words:
        return 0.0
    visible_characters = [character for character in positioned_line["chars"] if character["text"].strip()]
    first_word_characters = visible_characters[: len(text_words[0])]
    if not first_word_characters:
        return 0.0
    space_width = float(first_word_characters[0].get("size", 0.0)) * _SPACE_WIDTH_RATIO
    return first_word_characters[-1]["x1"] - first_word_characters[0]["x0"] + space_width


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
