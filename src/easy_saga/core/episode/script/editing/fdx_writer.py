"""Write script elements as Final Draft (.fdx), the XML format of the screenwriting app.

Each element is a <Paragraph> with a Final Draft type, read from the line type catalog: Scene Heading, Character,
Dialogue; inside a speech, Parenthetical, Sound Design, Music; between speeches, Action with the words Fountain
writes ("SFX: a door"), so reading the file back gives the same types. Bold, italic and underlined words (runs)
are <Text Style="Bold+Italic">.
"""

import xml.etree.ElementTree as ElementTree
from pathlib import Path

from easy_saga.core.common.file_writing import write_text_atomically
from easy_saga.core.episode.script.editing.script_elements import ScriptElement
from easy_saga.core.episode.script.line_types import get_line_type

_RUN_STYLES = (("is_bold", "Bold"), ("is_italic", "Italic"), ("is_underlined", "Underline"))


def write_fdx_text(script_elements: list[ScriptElement]) -> str:
    """The .fdx XML of these elements."""
    document_element = ElementTree.Element("FinalDraft", DocumentType="Script", Template="No", Version="5")
    content_element = ElementTree.SubElement(document_element, "Content")
    for script_element in script_elements:
        _write_paragraph(content_element, script_element)
    ElementTree.indent(document_element)
    return '<?xml version="1.0" encoding="UTF-8" standalone="no" ?>\n' + ElementTree.tostring(
        document_element, encoding="unicode"
    )


def save_fdx_file(path: Path, script_elements: list[ScriptElement]) -> None:
    """Write the elements to a UTF-8 .fdx file.

    Raises:
        OSError: The file cannot be written.
    """
    write_text_atomically(path, write_fdx_text(script_elements))


def _write_paragraph(content_element: ElementTree.Element, script_element: ScriptElement) -> None:
    line_type = get_line_type(script_element.element_type)
    paragraph_type = line_type.fdx_paragraph_type
    text_prefix = ""
    if line_type.is_direction and script_element.is_in_speech:
        paragraph_type = line_type.fdx_speech_paragraph_type or paragraph_type
    elif line_type.is_direction:
        text_prefix = line_type.fountain_prefix  # an Action paragraph: its words say its type
    paragraph_element = ElementTree.SubElement(content_element, "Paragraph", Type=paragraph_type)
    if text_prefix:
        ElementTree.SubElement(paragraph_element, "Text").text = text_prefix
    for run_text, run_style in _split_into_runs(script_element):
        text_element = ElementTree.SubElement(paragraph_element, "Text")
        if run_style:
            text_element.set("Style", run_style)
        text_element.text = run_text


def _split_into_runs(script_element: ScriptElement) -> list[tuple[str, str]]:
    """(text, "Bold+Italic") pieces of the element, in order; one plain piece without formatted runs."""
    element_text = script_element.text
    pieces = []
    written_until = 0
    for text_run in sorted(script_element.runs, key=lambda run: run.start):
        run_style = "+".join(style for flag, style in _RUN_STYLES if getattr(text_run, flag))
        if not run_style or text_run.start < written_until:
            continue
        if text_run.start > written_until:
            pieces.append((element_text[written_until : text_run.start], ""))
        pieces.append((element_text[text_run.start : text_run.end], run_style))
        written_until = text_run.end
    if written_until < len(element_text) or not pieces:
        pieces.append((element_text[written_until:], ""))
    return pieces
