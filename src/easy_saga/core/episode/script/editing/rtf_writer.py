"""Write script elements as Rich Text Format (.rtf), laid out like a script page.

The text of each line is the plain text export's (`plain_text_writer.write_plain_line`) and its look the Word
export's (`script_page_look.get_page_look`: bold headings, centered names, indented dialog, italic directions);
an empty paragraph separates speeches. The RTF reader keeps only the text, which the classifier reads back
(names in capitals alone on their line), so the line types come back too.
"""

from pathlib import Path

from easy_saga.core.common.file_writing import write_text_atomically
from easy_saga.core.episode.script.editing.fountain_writer import starts_new_paragraph
from easy_saga.core.episode.script.editing.plain_text_writer import write_plain_line
from easy_saga.core.episode.script.editing.script_elements import ScriptElement
from easy_saga.core.episode.script.editing.script_page_look import PageLook, get_page_look

_TWIPS_PER_CM = 567  # RTF measures indents in twentieths of a point
_RTF_HEADER = "{\\rtf1\\ansi\\ansicpg1252\\deff0{\\fonttbl{\\f0\\fmodern Courier New;}}\\f0\\fs24\n"


def write_rtf_text(script_elements: list[ScriptElement]) -> str:
    """The RTF document of these elements."""
    rtf_paragraphs = []
    for element_index, script_element in enumerate(script_elements):
        if starts_new_paragraph(script_element) and element_index:
            rtf_paragraphs.append("\\pard\\par")
        rtf_paragraphs.append(_write_paragraph(write_plain_line(script_element), get_page_look(script_element)))
    return _RTF_HEADER + "\n".join(rtf_paragraphs) + "\n}\n"


def save_rtf_file(path: Path, script_elements: list[ScriptElement]) -> None:
    """Write the elements to a .rtf file (plain ASCII: other characters are RTF escapes).

    Raises:
        OSError: The file cannot be written.
    """
    write_text_atomically(path, write_rtf_text(script_elements), encoding="ascii")


def _write_paragraph(paragraph_text: str, page_look: PageLook) -> str:
    paragraph_controls = "\\pard"
    if page_look.is_centered:
        paragraph_controls += "\\qc"
    if page_look.left_indent_cm:
        paragraph_controls += f"\\li{round(page_look.left_indent_cm * _TWIPS_PER_CM)}"
    character_controls = ("\\b" if page_look.is_bold else "") + ("\\i" if page_look.is_italic else "")
    escaped_text = _escape_rtf_text(paragraph_text)
    if character_controls:
        return f"{paragraph_controls}{{{character_controls} {escaped_text}}}\\par"
    return f"{paragraph_controls} {escaped_text}\\par"


def _escape_rtf_text(text: str) -> str:
    """Backslashes and braces escaped; any non-ASCII character as \\uN? (UTF-16 units, "?" for old readers)."""
    escaped_parts = []
    for character in text:
        if character in "\\{}":
            escaped_parts.append("\\" + character)
        elif ord(character) < 128:
            escaped_parts.append(character)
        else:
            utf16_bytes = character.encode("utf-16-le")
            for unit_index in range(0, len(utf16_bytes), 2):
                code_unit = int.from_bytes(utf16_bytes[unit_index : unit_index + 2], "little")
                escaped_parts.append(f"\\u{code_unit - 65536 if code_unit > 32767 else code_unit}?")
    return "".join(escaped_parts)
