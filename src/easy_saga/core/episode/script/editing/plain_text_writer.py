"""Write script elements as plain text (.txt) or Markdown (.md), laid out like a script page.

    SEQUENCE 01           scene heading, alone on its line (Markdown: "## SEQUENCE 01")
                          a blank line before headings, characters, notes and directions between speeches
    NELI                  the character, in capitals, alone on its line
    Par ici !             the dialog under it
    (essoufflée)          a direction inside the speech, in parentheses
    (SFX: une porte)      a sound or music cue: the words Fountain writes, so reading it back gives its type
    // une idée           a writer's note

The classifier reads these files back (names in capitals alone on their line, blank lines between speeches).
"""

from pathlib import Path

from easy_saga.core.common.file_writing import write_text_atomically
from easy_saga.core.episode.script.editing.fountain_writer import starts_new_paragraph
from easy_saga.core.episode.script.editing.script_elements import ScriptElement
from easy_saga.core.episode.script.line_types import get_line_type


def write_plain_text(script_elements: list[ScriptElement], is_markdown: bool = False) -> str:
    """The text of these elements, ending with a line break (Markdown: the scene headings as "##" headings)."""
    written_lines: list[str] = []
    for script_element in script_elements:
        if starts_new_paragraph(script_element) and written_lines:
            written_lines.append("")
        plain_line = write_plain_line(script_element)
        is_heading = get_line_type(script_element.element_type).is_scene_heading
        written_lines.append(f"## {plain_line}" if is_markdown and is_heading else plain_line)
    return "\n".join(written_lines) + "\n"


def save_plain_text_file(path: Path, script_elements: list[ScriptElement]) -> None:
    """Write the elements to a UTF-8 text file.

    Raises:
        OSError: The file cannot be written.
    """
    write_text_atomically(path, write_plain_text(script_elements))


def save_markdown_file(path: Path, script_elements: list[ScriptElement]) -> None:
    """Write the elements to a UTF-8 Markdown file (scene headings as "##" headings).

    Raises:
        OSError: The file cannot be written.
    """
    write_text_atomically(path, write_plain_text(script_elements, is_markdown=True))


def write_plain_line(script_element: ScriptElement) -> str:
    """One element as a line of a script page (also the text of a Word paragraph)."""
    line_type = get_line_type(script_element.element_type)
    text = script_element.text.strip()
    if line_type.is_scene_heading or line_type.is_cue:
        return text.upper()
    if line_type.is_note:
        return f"// {text}"
    if line_type.is_direction:
        direction_text = line_type.fountain_prefix + text.strip("()[] ")
        return f"({direction_text})"
    return text
