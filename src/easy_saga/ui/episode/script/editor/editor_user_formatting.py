"""The user's formatting in the editor's document: replace it on lines, clear it, read how letters look.

The user's formats are stored in the letters' char formats (`editor_block_properties.build_user_format`); line
types and the source file's formatting are other properties of the same formats and always stay.
"""

from PySide6.QtGui import QKeyEvent, QKeySequence, QTextCharFormat, QTextCursor, QTextDocument

from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.text_format import FormatRun, TextFormat
from easy_saga.ui.episode.script.editor.editor_block_properties import (
    SOURCE_BOLD_PROPERTY,
    SOURCE_ITALIC_PROPERTY,
    SOURCE_UNDERLINED_PROPERTY,
    build_user_format,
    read_line_state,
    without_user_format,
)
from easy_saga.ui.episode.script.editor.editor_document import get_element_index, list_element_blocks
from easy_saga.ui.episode.script.editor.script_editor_highlighter import read_shown_format

# Shortcut -> source formatting property it switches on and off (original formatting only).
_SOURCE_FORMAT_SHORTCUTS = (
    (QKeySequence.StandardKey.Bold, SOURCE_BOLD_PROPERTY),
    (QKeySequence.StandardKey.Italic, SOURCE_ITALIC_PROPERTY),
    (QKeySequence.StandardKey.Underline, SOURCE_UNDERLINED_PROPERTY),
)
# Shortcut -> attribute of the user's format it switches (the other layouts).
_USER_FORMAT_SHORTCUTS = (
    (QKeySequence.StandardKey.Bold, "is_bold"),
    (QKeySequence.StandardKey.Italic, "is_italic"),
    (QKeySequence.StandardKey.Underline, "is_underlined"),
)


def set_element_format_runs(
    document: QTextDocument, format_runs_by_element_index: dict[int, tuple[FormatRun, ...]]
) -> None:
    """Replace the user's formatting of these lines (one step of the undo history)."""
    element_blocks = list_element_blocks(document)
    edit_cursor = QTextCursor(document)
    edit_cursor.beginEditBlock()
    for element_index, format_runs in format_runs_by_element_index.items():
        if element_index >= len(element_blocks):
            continue
        block = element_blocks[element_index]
        clear_user_format_between(edit_cursor, block.position(), block.position() + len(block.text()))
        for format_run in format_runs:
            edit_cursor.setPosition(block.position() + format_run.start)
            edit_cursor.setPosition(
                block.position() + min(format_run.end, len(block.text())), QTextCursor.MoveMode.KeepAnchor
            )
            edit_cursor.mergeCharFormat(build_user_format(format_run.text_format))
    edit_cursor.endEditBlock()


def clear_selection_user_format(text_cursor: QTextCursor) -> None:
    """Remove the user's formatting from the selected letters (one step of the undo history)."""
    if text_cursor.hasSelection():
        edit_cursor = QTextCursor(text_cursor.document())
        edit_cursor.beginEditBlock()
        clear_user_format_between(edit_cursor, text_cursor.selectionStart(), text_cursor.selectionEnd())
        edit_cursor.endEditBlock()


def clear_user_format_between(edit_cursor: QTextCursor, start_position: int, end_position: int) -> None:
    """Remove the user's formatting of the letters between these document positions.

    The fragments are listed first, then changed: changing a format splits and merges the fragments, so the
    document must not be changed while its fragments are being walked (that crashed Qt).
    """
    cleared_ranges = []
    block = edit_cursor.document().findBlock(start_position)
    while block.isValid() and block.position() <= end_position:
        fragment_iterator = block.begin()
        while not fragment_iterator.atEnd():
            fragment = fragment_iterator.fragment()
            start = max(fragment.position(), start_position)
            end = min(fragment.position() + fragment.length(), end_position)
            if start < end:
                cleared_ranges.append((start, end, without_user_format(fragment.charFormat())))
            fragment_iterator += 1
        block = block.next()
    for start, end, cleared_format in cleared_ranges:
        edit_cursor.setPosition(start)
        edit_cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        edit_cursor.setCharFormat(cleared_format)


def get_selection_place(text_cursor: QTextCursor) -> tuple[int, ScriptElementType, bool] | None:
    """(element index, line type, is the whole line selected) of a selection inside one line, else None."""
    document = text_cursor.document()
    start_block = document.findBlock(text_cursor.selectionStart())
    if not text_cursor.hasSelection() or start_block != document.findBlock(text_cursor.selectionEnd()):
        return None
    is_whole_line = text_cursor.selectedText().strip() == start_block.text().strip()
    return get_element_index(start_block), read_line_state(start_block).element_type, is_whole_line


def get_shown_format(text_cursor: QTextCursor) -> TextFormat:
    """How the letters at the cursor look (layout, rules and the user's formats together), for the toolbar."""
    block = text_cursor.block()
    position_in_block = max(text_cursor.selectionStart() - block.position(), 0)
    shown_format = QTextCharFormat()
    for format_range in block.layout().formats():
        if format_range.start <= position_in_block < format_range.start + format_range.length:
            shown_format = QTextCharFormat(format_range.format)  # a copy: the list is temporary
    return read_shown_format(shown_format)


def find_requested_user_format(event: QKeyEvent, shown_format: TextFormat) -> TextFormat | None:
    """Cmd+B / I / U in a layout: the user's format it asks for (the opposite of what is shown), else None."""
    for standard_key, attribute_name in _USER_FORMAT_SHORTCUTS:
        if event.matches(standard_key):
            return TextFormat(**{attribute_name: not getattr(shown_format, attribute_name)})
    return None


def find_toggled_source_format(event: QKeyEvent, current_format: QTextCharFormat) -> QTextCharFormat | None:
    """Ctrl+B / I / U in the original formatting: the source format switched on or off, else None."""
    for standard_key, property_id in _SOURCE_FORMAT_SHORTCUTS:
        if event.matches(standard_key):
            toggled_format = QTextCharFormat()
            toggled_format.setProperty(property_id, not bool(current_format.property(property_id)))
            return toggled_format
    return None
