"""How a line looks on the page of a word processor export (Word, LibreOffice): one place for both writers.

Scene headings in bold, character names centered, dialog indented, directions in italics (more indented inside a
speech). The text of the line is the one of the plain text export (`plain_text_writer.write_plain_line`): names in
capitals, directions in parentheses with "SFX:" / "MUSIC:" for sound and music.
"""

from dataclasses import dataclass

from easy_saga.core.episode.script.editing.script_elements import ScriptElement
from easy_saga.core.episode.script.line_types import get_line_type

DIALOG_INDENT_CM = 2.5
DIRECTION_IN_SPEECH_INDENT_CM = 3.5


@dataclass(frozen=True)
class PageLook:
    """The paragraph look of one line."""

    is_centered: bool = False
    left_indent_cm: float = 0.0
    is_bold: bool = False
    is_italic: bool = False


def get_page_look(script_element: ScriptElement) -> PageLook:
    """The look of this line on a script page."""
    line_type = get_line_type(script_element.element_type)
    if line_type.is_scene_heading:
        return PageLook(is_bold=True)
    if line_type.is_cue:
        return PageLook(is_centered=True)
    if line_type.is_dialog:
        return PageLook(left_indent_cm=DIALOG_INDENT_CM)
    if line_type.is_direction:
        indent_cm = DIRECTION_IN_SPEECH_INDENT_CM if script_element.is_in_speech else 0.0
        return PageLook(left_indent_cm=indent_cm, is_italic=True)
    return PageLook()
