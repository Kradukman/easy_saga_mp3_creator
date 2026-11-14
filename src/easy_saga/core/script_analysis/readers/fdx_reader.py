"""Reader for Final Draft scripts (.fdx, an XML format).

Final Draft stores the element type of each paragraph ("Character", "Dialogue",
"Parenthetical"...), so no guessing is needed: it is kept in `source_element_type`.
"""

import xml.etree.ElementTree as ElementTree
from pathlib import Path

from easy_saga.core.script_analysis.script_line import ScriptLine, TextRun, locate_text_runs

# Final Draft paragraph types written in capitals, as on a printed script page.
_UPPERCASE_PARAGRAPH_TYPES = {"Scene Heading", "Character", "Transition", "Shot"}


def read_fdx_file(path: Path) -> list[ScriptLine]:
    """Return one ScriptLine per paragraph of the script body of a .fdx file."""
    root_element = ElementTree.parse(path).getroot()
    script_body = root_element.find("Content")
    if script_body is None:
        return []
    return [
        _convert_paragraph_to_script_line(paragraph)
        for paragraph in script_body.iter("Paragraph")
    ]


def _convert_paragraph_to_script_line(paragraph_element: ElementTree.Element) -> ScriptLine:
    """Join the <Text> runs of one <Paragraph> and keep its type, alignment and styles."""
    text_runs = paragraph_element.findall("Text")
    paragraph_type = paragraph_element.get("Type", "")
    paragraph_text = "".join(text_run.text or "" for text_run in text_runs)
    if paragraph_type in _UPPERCASE_PARAGRAPH_TYPES:
        paragraph_text = paragraph_text.upper()
    # Run styles look like "Bold+Italic"; only runs with visible text count.
    visible_run_styles = [
        text_run.get("Style", "") for text_run in text_runs if (text_run.text or "").strip()
    ]
    return ScriptLine(
        text=paragraph_text,
        is_centered=paragraph_element.get("Alignment") == "Center",
        is_bold=bool(visible_run_styles) and all("Bold" in style for style in visible_run_styles),
        is_italic=bool(visible_run_styles) and all("Italic" in style for style in visible_run_styles),
        source_element_type=paragraph_type,
        runs=_read_text_runs(text_runs, paragraph_text),
    )


def _read_text_runs(text_runs: list[ElementTree.Element], paragraph_text: str) -> tuple[TextRun, ...]:
    """Formatting of each <Text> run: Style="Bold+Italic+Underline", Font and Size attributes."""
    formatted_pieces = []
    for text_run in text_runs:
        run_style = text_run.get("Style", "")
        run_format = TextRun(
            start=0,
            end=0,
            is_bold="Bold" in run_style,
            is_italic="Italic" in run_style,
            is_underlined="Underline" in run_style,
            font_family=text_run.get("Font", ""),
            font_size=_parse_font_size(text_run.get("Size", "")),
        )
        # Capitals of the paragraph type were applied to the whole text: same for the pieces.
        piece_text = text_run.text or ""
        formatted_pieces.append((piece_text.upper() if paragraph_text.isupper() else piece_text, run_format))
    return locate_text_runs(paragraph_text, formatted_pieces)


def _parse_font_size(size_text: str) -> float:
    """Size attribute in points, 0 when missing or not a number."""
    try:
        return float(size_text)
    except ValueError:
        return 0.0
