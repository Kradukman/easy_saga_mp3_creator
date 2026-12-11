"""Write script elements as an OpenDocument text (.odt, LibreOffice), laid out like a script page.

The look of each line is `script_page_look.get_page_look`, as in the Word export: one automatic paragraph style
per look (centered, indented, bold, italic); an empty paragraph separates speeches, as the script readers expect.
Bold, italic and underlined words (runs) are spans with their own text style.
"""

from pathlib import Path

from odf.opendocument import OpenDocumentText
from odf.style import ParagraphProperties, Style, TextProperties
from odf.text import P, Span

from easy_saga.core.episode.script.editing.fountain_writer import starts_new_paragraph
from easy_saga.core.episode.script.editing.plain_text_writer import write_plain_line
from easy_saga.core.episode.script.editing.script_elements import ScriptElement
from easy_saga.core.episode.script.editing.script_page_look import PageLook, get_page_look
from easy_saga.core.episode.script.script_line import TextRun


def save_odt_file(path: Path, script_elements: list[ScriptElement]) -> None:
    """Write the elements to a .odt file.

    Raises:
        OSError: The file cannot be written.
    """
    odt_document = OpenDocumentText()
    styles = _OdtStyles(odt_document)
    for element_index, script_element in enumerate(script_elements):
        if starts_new_paragraph(script_element) and element_index:
            odt_document.text.addElement(P())
        odt_document.text.addElement(_build_paragraph(script_element, styles))
    odt_document.save(str(path))


class _OdtStyles:
    """The automatic styles of the document, created once each: paragraph looks and word formats."""

    def __init__(self, odt_document: OpenDocumentText) -> None:
        self._odt_document = odt_document
        self._paragraph_styles: dict[PageLook, Style] = {}
        self._run_styles: dict[tuple[bool, bool, bool], Style] = {}

    def get_paragraph_style(self, page_look: PageLook) -> Style:
        """The paragraph style of a page look, made once."""
        if page_look not in self._paragraph_styles:
            paragraph_style = Style(name=f"Look{len(self._paragraph_styles)}", family="paragraph")
            paragraph_properties = {}
            if page_look.is_centered:
                paragraph_properties["textalign"] = "center"
            if page_look.left_indent_cm:
                paragraph_properties["marginleft"] = f"{page_look.left_indent_cm}cm"
            if paragraph_properties:
                paragraph_style.addElement(ParagraphProperties(**paragraph_properties))
            text_properties = _build_text_properties(page_look.is_bold, page_look.is_italic, False)
            if text_properties:
                paragraph_style.addElement(TextProperties(**text_properties))
            self._odt_document.automaticstyles.addElement(paragraph_style)
            self._paragraph_styles[page_look] = paragraph_style
        return self._paragraph_styles[page_look]

    def get_run_style(self, text_run: TextRun) -> Style:
        """The character style of a run's bold, italic and underline, made once."""
        run_key = (text_run.is_bold, text_run.is_italic, text_run.is_underlined)
        if run_key not in self._run_styles:
            run_style = Style(name=f"Words{len(self._run_styles)}", family="text")
            run_style.addElement(TextProperties(**_build_text_properties(*run_key)))
            self._odt_document.automaticstyles.addElement(run_style)
            self._run_styles[run_key] = run_style
        return self._run_styles[run_key]


def _build_paragraph(script_element: ScriptElement, styles: _OdtStyles) -> P:
    paragraph = P(stylename=styles.get_paragraph_style(get_page_look(script_element)))
    paragraph_text = write_plain_line(script_element)
    formatted_runs = [text_run for text_run in script_element.runs if _is_formatted(text_run)]
    if paragraph_text != script_element.text or not formatted_runs:
        paragraph.addText(paragraph_text)
        return paragraph
    element_text = script_element.text
    written_until = 0
    for text_run in sorted(formatted_runs, key=lambda run: run.start):
        if text_run.start < written_until:
            continue
        if text_run.start > written_until:
            paragraph.addText(element_text[written_until : text_run.start])
        paragraph.addElement(
            Span(stylename=styles.get_run_style(text_run), text=element_text[text_run.start : text_run.end])
        )
        written_until = text_run.end
    if written_until < len(element_text):
        paragraph.addText(element_text[written_until:])
    return paragraph


def _is_formatted(text_run: TextRun) -> bool:
    return text_run.is_bold or text_run.is_italic or text_run.is_underlined


def _build_text_properties(is_bold: bool, is_italic: bool, is_underlined: bool) -> dict[str, str]:
    text_properties = {}
    if is_bold:
        text_properties["fontweight"] = "bold"
    if is_italic:
        text_properties["fontstyle"] = "italic"
    if is_underlined:
        text_properties.update(textunderlinestyle="solid", textunderlinewidth="auto", textunderlinecolor="font-color")
    return text_properties
