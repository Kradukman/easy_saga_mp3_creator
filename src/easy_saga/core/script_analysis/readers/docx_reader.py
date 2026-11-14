"""Reader for Microsoft Word scripts (.docx), keeping alignment, bold, italic, indent, style and runs."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.styles.style import ParagraphStyle
from docx.text.paragraph import Paragraph
from docx.text.run import Run

from easy_saga.core.script_analysis.script_line import ScriptLine, TextRun, locate_text_runs


def read_docx_file(path: Path) -> list[ScriptLine]:
    """Return one ScriptLine per paragraph (or soft line break) of a .docx file, with its layout clues."""
    document = docx.Document(str(path))
    return [
        script_line
        for paragraph in document.paragraphs
        for script_line in _convert_paragraph_to_script_line(paragraph).split_soft_line_breaks()
    ]


def _convert_paragraph_to_script_line(paragraph: Paragraph) -> ScriptLine:
    """Read the text and the layout clues of one Word paragraph."""
    paragraph_style = paragraph.style
    alignment = paragraph.paragraph_format.alignment or _find_in_style_chain(
        paragraph_style, lambda style: style.paragraph_format.alignment
    )
    left_indent = paragraph.paragraph_format.left_indent or _find_in_style_chain(
        paragraph_style, lambda style: style.paragraph_format.left_indent
    )
    text_runs = [run for run in paragraph.runs if run.text.strip()]
    return ScriptLine(
        text=paragraph.text,
        is_centered=alignment == WD_ALIGN_PARAGRAPH.CENTER,
        is_bold=_are_all_runs(text_runs, paragraph_style, lambda font: font.bold),
        is_italic=_are_all_runs(text_runs, paragraph_style, lambda font: font.italic),
        is_indented=bool(left_indent and left_indent > 0),
        style_name=paragraph_style.name if paragraph_style is not None else "",
        runs=_read_text_runs(paragraph, paragraph_style),
    )


def _read_text_runs(paragraph: Paragraph, paragraph_style: ParagraphStyle | None) -> tuple[TextRun, ...]:
    """Formatting of each Word run (bold, italic, underline, font), placed on the paragraph text."""
    formatted_pieces = []
    for run in paragraph.runs:
        font_size = _get_run_value(run, paragraph_style, lambda font: font.size)
        run_format = TextRun(
            start=0,
            end=0,
            is_bold=bool(_get_run_value(run, paragraph_style, lambda font: font.bold)),
            is_italic=bool(_get_run_value(run, paragraph_style, lambda font: font.italic)),
            is_underlined=bool(_get_run_value(run, paragraph_style, lambda font: font.underline)),
            font_family=_get_run_value(run, paragraph_style, lambda font: font.name) or "",
            font_size=font_size.pt if font_size is not None else 0.0,
        )
        formatted_pieces.append((run.text, run_format))
    return locate_text_runs(paragraph.text, formatted_pieces)


def _are_all_runs(
    text_runs: list[Run],
    paragraph_style: ParagraphStyle | None,
    get_font_flag: Callable[[Any], bool | None],
) -> bool:
    """True if every text run has the font flag (bold, italic...), set directly or inherited.

    Word stores None when a run inherits the flag: we then look at the run's
    character style, then at the paragraph style and its parents.
    """
    if not text_runs:
        return False
    return all(_get_run_value(run, paragraph_style, get_font_flag) for run in text_runs)


def _get_run_value(run: Run, paragraph_style: ParagraphStyle | None, get_font_value: Callable[[Any], Any]) -> Any:
    """A font value of a run: set on the run, else on its character style, else on the paragraph styles."""
    run_value = get_font_value(run.font)
    if run_value is None and run.style is not None:
        run_value = get_font_value(run.style.font)
    if run_value is None:
        run_value = _find_in_style_chain(paragraph_style, lambda style: get_font_value(style.font))
    return run_value


def _find_in_style_chain(style: ParagraphStyle | None, get_value: Callable[[Any], Any]) -> Any:
    """Return the first value set on `style` or one of its base styles, else None."""
    while style is not None:
        value = get_value(style)
        if value is not None:
            return value
        style = style.base_style
    return None
