"""The typing rules of line types in the script editor: Return, Tab / Shift+Tab, and retyping lines or words.

- Return: Character -> Dialog, Dialog -> Character, a direction -> back to its origin type; in the middle of a
  line, a split (both parts keep the type).
- Tab / Shift+Tab: the selected words of a dialog (their inline type), the selected lines, or the current line.
- Livetyping: the dictated lines written at the cursor (`write_dictated_lines`), each phrase one step of the undo.
The rules themselves are `core/episode/script/editing/element_type_navigation.py` and the line type catalog.
"""

from collections.abc import Callable

from PySide6.QtCore import QObject
from PySide6.QtGui import QTextBlock, QTextBlockFormat, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QTextEdit

from easy_saga.core.episode.script.editing.element_type_navigation import (
    get_next_inline_type,
    get_next_selection_type,
    get_next_type_in_cycle,
    get_origin_of_new_line,
    get_origin_type,
    get_type_after_return,
)
from easy_saga.core.episode.script.editing.dictation_commands import DictatedLine
from easy_saga.core.episode.script.line_types import SPEECH_TYPE, get_line_type, is_dialog_type, is_direction_type
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.ui.episode.script.editor.editor_block_properties import (
    EditorLineState,
    build_inline_type_format,
    keep_source_layout,
    read_inline_type,
    read_line_state,
)


class EditorLineTypes(QObject):
    """Changes the types of the editor's lines and words; `build_block_format` lays a line out for its type."""

    def __init__(
        self,
        text_edit: QTextEdit,
        build_block_format: Callable[[EditorLineState], QTextBlockFormat],
        redraw_block: Callable[[QTextBlock], None],
    ) -> None:
        super().__init__(text_edit)
        self._text_edit = text_edit
        self._build_block_format = build_block_format
        self._redraw_block = redraw_block

    def set_type(self, element_type: ScriptElementType) -> None:
        """Give this type to the selected words, the selected lines, or the current line."""
        text_cursor = self._text_edit.textCursor()
        if text_cursor.hasSelection() and self._is_selection_inside_a_dialog(text_cursor):
            inline_type = element_type if is_direction_type(element_type) else None
            text_cursor.mergeCharFormat(build_inline_type_format(inline_type))
        else:
            self._retype_selected_lines(text_cursor, element_type)

    def insert_next_line(self) -> None:
        """Return: a split in the middle of a line, else a new line of the next type."""
        text_cursor = self._text_edit.textCursor()
        if not text_cursor.atBlockEnd():
            text_cursor.insertBlock()  # both parts keep the line type
            self._text_edit.setTextCursor(text_cursor)
            return
        line_state = read_line_state(text_cursor.block())
        next_type = get_type_after_return(line_state.element_type, line_state.origin_type, line_state.is_in_speech)
        next_line_state = EditorLineState(next_type, get_origin_of_new_line(next_type))
        text_cursor.insertBlock(self._build_block_format(next_line_state), QTextCharFormat())
        self._text_edit.setTextCursor(text_cursor)

    def write_dictated_lines(self, dictated_lines: list[DictatedLine]) -> None:
        """Write a dictated phrase at the cursor, in one undo step: a typed line starts after the current line (or
        takes the current line when it is empty); words without a type continue the current line (an empty script:
        a dialog)."""
        text_cursor = self._text_edit.textCursor()
        text_cursor.clearSelection()
        text_cursor.beginEditBlock()
        for dictated_line in dictated_lines:
            if dictated_line.element_type is None:
                self._continue_line(text_cursor, dictated_line.text)
            else:
                self._start_line(text_cursor, dictated_line.element_type)
                text_cursor.insertText(dictated_line.text)
        text_cursor.endEditBlock()
        self._text_edit.setTextCursor(text_cursor)

    def cycle_type(self, step: int) -> None:
        """Tab / Shift+Tab: the selected words, the selected lines, or the current line."""
        document = self._text_edit.document()
        text_cursor = self._text_edit.textCursor()
        if text_cursor.hasSelection() and self._is_selection_inside_a_dialog(text_cursor):
            start_cursor = QTextCursor(document)
            start_cursor.setPosition(text_cursor.selectionStart() + 1)
            next_inline_type = get_next_inline_type(read_inline_type(start_cursor.charFormat()), step)
            text_cursor.mergeCharFormat(build_inline_type_format(next_inline_type))
        elif text_cursor.hasSelection():
            first_type = read_line_state(document.findBlock(text_cursor.selectionStart())).element_type
            self._retype_selected_lines(text_cursor, get_next_selection_type(first_type, step))
        else:
            line_state = read_line_state(text_cursor.block())
            next_type, is_next_in_speech = get_next_type_in_cycle(
                line_state.element_type, line_state.origin_type, line_state.is_in_speech, step
            )
            origin_type = get_origin_type(line_state.element_type, line_state.origin_type, line_state.is_in_speech)
            next_line_state = keep_source_layout(EditorLineState(next_type, origin_type, is_next_in_speech), line_state)
            self._write_line_state(text_cursor.block(), next_line_state)

    def _start_line(self, text_cursor: QTextCursor, element_type: ScriptElementType) -> None:
        """A line of this type for the dictated words: the current one if empty, else a new one after it."""
        line_state = read_line_state(text_cursor.block())
        new_line_state = _retype_line_state(line_state, element_type)
        if not text_cursor.block().text().strip():
            self._write_line_state(text_cursor.block(), keep_source_layout(new_line_state, line_state))
            text_cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock)
            return
        text_cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock)
        text_cursor.insertBlock(self._build_block_format(new_line_state), QTextCharFormat())

    def _continue_line(self, text_cursor: QTextCursor, dictated_text: str) -> None:
        """The words at the cursor, a space between them and the words already there."""
        if self._text_edit.document().characterCount() <= 1:  # an empty script: the words are said by someone
            self._start_line(text_cursor, SPEECH_TYPE)
        text_before = text_cursor.block().text()[: text_cursor.positionInBlock()]
        is_space_needed = bool(text_before) and not text_before[-1].isspace()
        text_cursor.insertText((" " if is_space_needed else "") + dictated_text)

    def _retype_selected_lines(self, text_cursor: QTextCursor, element_type: ScriptElementType) -> None:
        """Retype each line touched by the cursor (or selection), in one undo step."""
        document = self._text_edit.document()
        last_block = document.findBlock(text_cursor.selectionEnd())
        text_cursor.beginEditBlock()
        block = document.findBlock(text_cursor.selectionStart())
        while block.isValid() and block.blockNumber() <= last_block.blockNumber():
            line_state = read_line_state(block)
            self._write_line_state(block, keep_source_layout(_retype_line_state(line_state, element_type), line_state))
            block = block.next()
        text_cursor.endEditBlock()

    def _write_line_state(self, block: QTextBlock, line_state: EditorLineState) -> None:
        QTextCursor(block).setBlockFormat(self._build_block_format(line_state))
        self._redraw_block(block)

    def _is_selection_inside_a_dialog(self, text_cursor: QTextCursor) -> bool:
        """Some words of one line that holds inline directions (not the whole line)."""
        document = self._text_edit.document()
        block = document.findBlock(text_cursor.selectionStart())
        is_one_line = block == document.findBlock(text_cursor.selectionEnd())
        is_part_of_line = text_cursor.selectedText().strip() != block.text().strip()
        return (
            is_one_line
            and is_part_of_line
            and get_line_type(read_line_state(block).element_type).holds_inline_directions
        )


def _retype_line_state(line_state: EditorLineState, element_type: ScriptElementType) -> EditorLineState:
    """New state of a line given another type: a direction stays in its speech, other types become the origin."""
    if not is_direction_type(element_type):
        return EditorLineState(element_type, element_type, False)
    origin_type = get_origin_type(line_state.element_type, line_state.origin_type, line_state.is_in_speech)
    return EditorLineState(element_type, origin_type, is_dialog_type(origin_type))
