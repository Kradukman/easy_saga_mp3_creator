"""Write script elements as a Word document (.docx), laid out like a script page.

The look of each line is `script_page_look.get_page_look` (bold headings, centered names, indented dialog,
directions in italics); an empty paragraph separates speeches, as the script readers expect. Bold, italic and
underlined words (runs) stay.
"""

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm
from docx.text.paragraph import Paragraph

from easy_saga.core.episode.script.editing.fountain_writer import starts_new_paragraph
from easy_saga.core.episode.script.editing.plain_text_writer import write_plain_line
from easy_saga.core.episode.script.editing.script_elements import ScriptElement
from easy_saga.core.episode.script.editing.script_page_look import get_page_look


def save_docx_file(path: Path, script_elements: list[ScriptElement]) -> None:
    """Write the elements to a .docx file.

    Raises:
        OSError: The file cannot be written.
    """
    word_document = Document()
    for element_index, script_element in enumerate(script_elements):
        if starts_new_paragraph(script_element) and element_index:
            word_document.add_paragraph()
        _write_paragraph(word_document.add_paragraph(), script_element)
    word_document.save(str(path))


def _write_paragraph(paragraph: Paragraph, script_element: ScriptElement) -> None:
    page_look = get_page_look(script_element)
    if page_look.is_centered:
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if page_look.left_indent_cm:
        paragraph.paragraph_format.left_indent = Cm(page_look.left_indent_cm)
    paragraph_text = write_plain_line(script_element)
    if paragraph_text == script_element.text and script_element.runs:
        _write_runs(paragraph, script_element)
        return
    text_run = paragraph.add_run(paragraph_text)
    text_run.bold = page_look.is_bold or None
    text_run.italic = page_look.is_italic or None


def _write_runs(paragraph: Paragraph, script_element: ScriptElement) -> None:
    """The text in pieces, each with the bold, italic and underline of its source run."""
    element_text = script_element.text
    written_until = 0
    for source_run in sorted(script_element.runs, key=lambda run: run.start):
        if source_run.start < written_until:
            continue
        if source_run.start > written_until:
            paragraph.add_run(element_text[written_until : source_run.start])
        word_run = paragraph.add_run(element_text[source_run.start : source_run.end])
        word_run.bold = source_run.is_bold or None
        word_run.italic = source_run.is_italic or None
        word_run.underline = source_run.is_underlined or None
        written_until = source_run.end
    if written_until < len(element_text):
        paragraph.add_run(element_text[written_until:])
