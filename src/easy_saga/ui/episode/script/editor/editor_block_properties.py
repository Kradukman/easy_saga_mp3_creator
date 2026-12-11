"""How the script editor stores the element type of each line in the Qt document.

The type of a line (and its origin, and whether it is a direction inside a speech) is a
property of its block format; the type of selected words in a dialog is a property of
their character format. Being document formats, they are covered by Qt's undo/redo.
The source file formatting (bold, italic, font of some words; centered or indented
lines) is kept the same way, as properties the highlighter only draws in the
"original formatting" layout: switching layouts never changes the document.
"""

from dataclasses import dataclass, replace

from PySide6.QtGui import QTextBlock, QTextBlockFormat, QTextCharFormat, QTextFormat

from easy_saga.core.episode.script.line_types import DEFAULT_LINE_TYPE
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.script_line import TextRun
from easy_saga.core.episode.script.text_format import FormatRun, TextFormat, text_format_to_json

_FIRST_USER_PROPERTY = QTextFormat.Property.UserProperty.value
ELEMENT_TYPE_PROPERTY = _FIRST_USER_PROPERTY + 1
ORIGIN_TYPE_PROPERTY = _FIRST_USER_PROPERTY + 2
IN_SPEECH_PROPERTY = _FIRST_USER_PROPERTY + 3
INLINE_TYPE_PROPERTY = _FIRST_USER_PROPERTY + 4
SOURCE_CENTERED_PROPERTY = _FIRST_USER_PROPERTY + 5
SOURCE_INDENTED_PROPERTY = _FIRST_USER_PROPERTY + 6
SOURCE_BOLD_PROPERTY = _FIRST_USER_PROPERTY + 7
SOURCE_ITALIC_PROPERTY = _FIRST_USER_PROPERTY + 8
SOURCE_UNDERLINED_PROPERTY = _FIRST_USER_PROPERTY + 9
SOURCE_FONT_FAMILY_PROPERTY = _FIRST_USER_PROPERTY + 10
SOURCE_FONT_SIZE_PROPERTY = _FIRST_USER_PROPERTY + 11
# The user's formatting (made in the editor), one property per TextFormat attribute; absent = not set.
_FORMAT_PROPERTIES = {
    "font_family": _FIRST_USER_PROPERTY + 12,
    "font_size": _FIRST_USER_PROPERTY + 13,
    "is_bold": _FIRST_USER_PROPERTY + 14,
    "is_italic": _FIRST_USER_PROPERTY + 15,
    "is_underlined": _FIRST_USER_PROPERTY + 16,
    "is_strikethrough": _FIRST_USER_PROPERTY + 17,
    "text_color": _FIRST_USER_PROPERTY + 18,
    "background_color": _FIRST_USER_PROPERTY + 19,
}
# TextRun attribute -> char format property holding it.
_SOURCE_RUN_PROPERTIES = {
    "is_bold": SOURCE_BOLD_PROPERTY,
    "is_italic": SOURCE_ITALIC_PROPERTY,
    "is_underlined": SOURCE_UNDERLINED_PROPERTY,
    "font_family": SOURCE_FONT_FAMILY_PROPERTY,
    "font_size": SOURCE_FONT_SIZE_PROPERTY,
}
_DEFAULT_ELEMENT_TYPE = DEFAULT_LINE_TYPE


@dataclass(frozen=True)
class EditorLineState:
    """Type of an editor line, the type it was created with (None if loaded), its place in a speech,
    and its paragraph layout in the source file."""

    element_type: ScriptElementType
    origin_type: ScriptElementType | None = None
    is_in_speech: bool = False
    is_centered: bool = False
    is_indented: bool = False


def read_line_state(block: QTextBlock) -> EditorLineState:
    """The state stored in a block (a new or pasted block without one is a Character line)."""
    block_format = block.blockFormat()
    return EditorLineState(
        element_type=_read_type(block_format, ELEMENT_TYPE_PROPERTY) or _DEFAULT_ELEMENT_TYPE,
        origin_type=_read_type(block_format, ORIGIN_TYPE_PROPERTY),
        is_in_speech=bool(block_format.property(IN_SPEECH_PROPERTY)),
        is_centered=bool(block_format.property(SOURCE_CENTERED_PROPERTY)),
        is_indented=bool(block_format.property(SOURCE_INDENTED_PROPERTY)),
    )


def write_line_state(block_format: QTextBlockFormat, line_state: EditorLineState) -> None:
    """Write a line's state (type, origin, in speech, centered, indented) into its block format."""
    block_format.setProperty(ELEMENT_TYPE_PROPERTY, line_state.element_type.value)
    block_format.setProperty(ORIGIN_TYPE_PROPERTY, line_state.origin_type.value if line_state.origin_type else "")
    block_format.setProperty(IN_SPEECH_PROPERTY, line_state.is_in_speech)
    block_format.setProperty(SOURCE_CENTERED_PROPERTY, line_state.is_centered)
    block_format.setProperty(SOURCE_INDENTED_PROPERTY, line_state.is_indented)


def keep_source_layout(new_line_state: EditorLineState, old_line_state: EditorLineState) -> EditorLineState:
    """A retyped line keeps the paragraph layout it had in the source file."""
    return replace(new_line_state, is_centered=old_line_state.is_centered, is_indented=old_line_state.is_indented)


def read_inline_type(char_format: QTextCharFormat) -> ScriptElementType | None:
    """Type given to some words of a line ("(whispering)" in a dialog), or None."""
    return _read_type(char_format, INLINE_TYPE_PROPERTY)


def build_inline_type_format(inline_type: ScriptElementType | None) -> QTextCharFormat:
    """Character format setting (or, with None, removing) the type of some words."""
    char_format = QTextCharFormat()
    char_format.setProperty(INLINE_TYPE_PROPERTY, inline_type.value if inline_type else "")
    return char_format


def list_inline_ranges(block: QTextBlock) -> list[tuple[int, int, ScriptElementType]]:
    """(start, end, type) of the typed words of a line, adjacent parts of one type merged."""
    inline_ranges: list[tuple[int, int, ScriptElementType]] = []
    fragment_iterator = block.begin()
    while not fragment_iterator.atEnd():
        fragment = fragment_iterator.fragment()
        inline_type = read_inline_type(fragment.charFormat())
        if inline_type is not None:
            start = fragment.position() - block.position()
            end = start + fragment.length()
            if inline_ranges and inline_ranges[-1][1] == start and inline_ranges[-1][2] == inline_type:
                start = inline_ranges.pop()[0]
            inline_ranges.append((start, end, inline_type))
        fragment_iterator += 1
    return inline_ranges


def build_source_run_format(text_run: TextRun) -> QTextCharFormat:
    """Character format holding the source formatting of a run (drawn only in original formatting)."""
    char_format = QTextCharFormat()
    for run_attribute, property_id in _SOURCE_RUN_PROPERTIES.items():
        char_format.setProperty(property_id, getattr(text_run, run_attribute))
    return char_format


def read_source_run(char_format: QTextCharFormat, start: int, end: int) -> TextRun:
    """The source formatting stored in a character format, as a run over [start, end)."""
    return TextRun(
        start=start,
        end=end,
        is_bold=bool(char_format.property(SOURCE_BOLD_PROPERTY)),
        is_italic=bool(char_format.property(SOURCE_ITALIC_PROPERTY)),
        is_underlined=bool(char_format.property(SOURCE_UNDERLINED_PROPERTY)),
        font_family=str(char_format.property(SOURCE_FONT_FAMILY_PROPERTY) or ""),
        font_size=float(char_format.property(SOURCE_FONT_SIZE_PROPERTY) or 0.0),
    )


def list_source_runs(block: QTextBlock) -> tuple[TextRun, ...]:
    """The formatted parts of a line, touching parts with the same formatting joined."""
    source_runs: list[TextRun] = []
    fragment_iterator = block.begin()
    while not fragment_iterator.atEnd():
        fragment = fragment_iterator.fragment()
        start = fragment.position() - block.position()
        source_run = read_source_run(fragment.charFormat(), start, start + fragment.length())
        if source_run.has_formatting:
            if source_runs and source_runs[-1].end == start and source_runs[-1].has_same_format(source_run):
                source_run = replace(source_runs.pop(), end=source_run.end)
            source_runs.append(source_run)
        fragment_iterator += 1
    return tuple(source_runs)


def build_user_format(text_format: TextFormat) -> QTextCharFormat:
    """A character format holding the set attributes of the user's format (to merge on a selection)."""
    char_format = QTextCharFormat()
    for attribute_name, attribute_value in text_format_to_json(text_format).items():
        char_format.setProperty(_FORMAT_PROPERTIES[attribute_name], attribute_value)
    return char_format


def without_user_format(char_format: QTextCharFormat) -> QTextCharFormat:
    """The same character format without any of the user's formatting (types and source formats kept)."""
    cleared_format = QTextCharFormat(char_format)
    for property_id in _FORMAT_PROPERTIES.values():
        cleared_format.clearProperty(property_id)
    return cleared_format


def read_user_format(char_format: QTextCharFormat) -> TextFormat:
    """The user's format stored in a character format (empty when there is none)."""
    attribute_values = {
        attribute_name: char_format.property(property_id)
        for attribute_name, property_id in _FORMAT_PROPERTIES.items()
        if char_format.hasProperty(property_id)
    }
    return TextFormat(**attribute_values)


def list_format_runs(block: QTextBlock) -> tuple[FormatRun, ...]:
    """The user's formatted parts of a line, touching parts with the same format joined."""
    format_runs: list[FormatRun] = []
    fragment_iterator = block.begin()
    while not fragment_iterator.atEnd():
        fragment = fragment_iterator.fragment()
        start = fragment.position() - block.position()
        text_format = read_user_format(fragment.charFormat())
        if not text_format.is_empty:
            end = start + fragment.length()
            if format_runs and format_runs[-1].end == start and format_runs[-1].text_format == text_format:
                start = format_runs.pop().start
            format_runs.append(FormatRun(start, end, text_format))
        fragment_iterator += 1
    return tuple(format_runs)


def _read_type(text_format: QTextFormat, property_id: int) -> ScriptElementType | None:
    property_value = text_format.property(property_id)
    if not property_value:
        return None
    try:
        return ScriptElementType(property_value)
    except ValueError:
        return None
