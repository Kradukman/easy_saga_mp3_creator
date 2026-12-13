"""A dictated sentence in the script editor: written as its pieces are heard, then rewritten whole, one undo step.

The sentence's text is followed by two `QTextCursor`s, so it is found again after the user's other edits (typing the
next character while the last words are still being transcribed). Each new version replaces the previous one:
- the first write starts an undo step; the next ones join it while it is still the last step, so one Cmd+Z removes
  the whole sentence (if the user did something else meanwhile, a new step: their own step is never joined);
- once the user changed the sentence's own text, it is no longer rewritten (their edit wins); what they type just
  before or just after it is not part of it;
- the user's cursor follows the sentence only when it was at its end (they were waiting for it), never when they
  were typing elsewhere.
"""

from collections.abc import Callable

from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QTextEdit

from easy_saga.core.episode.script.editing.dictation_commands import DictatedLine

# Writes the lines at the text cursor, the way dictated lines are written (`EditorLineTypes.insert_dictated_lines`).
LineWriter = Callable[[QTextCursor, list[DictatedLine]], None]


class DictatedSentence:
    """Where one dictated sentence is in the editor, and its rewriting."""

    def __init__(self, text_edit: QTextEdit, position: int, write_lines: LineWriter) -> None:
        self._text_edit = text_edit
        self._write_lines = write_lines
        document = text_edit.document()
        self._start_cursor = QTextCursor(document)
        self._start_cursor.setPosition(position)
        self._start_cursor.setKeepPositionOnInsert(True)  # text typed just before the sentence stays before it
        self._end_cursor = QTextCursor(document)
        self._end_cursor.setPosition(position)
        self._end_cursor.setKeepPositionOnInsert(True)  # Return typed at its end: the new line is not the sentence's
        self._written_text: str | None = None  # None: nothing written yet
        self._undo_steps_after_writing = -1
        self._is_left_to_user = False

    def write(self, dictated_lines: list[DictatedLine]) -> bool:
        """Write this version of the sentence in place of the previous one; False when it is no longer rewritten."""
        if self._is_left_to_user or (self._written_text is not None and self._read_text() != self._written_text):
            self._is_left_to_user = True
            return False
        user_cursor = self._text_edit.textCursor()
        is_cursor_following = not user_cursor.hasSelection() and (
            self._start_cursor.position() <= user_cursor.position() <= self._end_cursor.position()
        )
        edit_cursor = self._build_selection()
        if self._text_edit.document().availableUndoSteps() == self._undo_steps_after_writing:
            edit_cursor.joinPreviousEditBlock()
        else:
            edit_cursor.beginEditBlock()
        edit_cursor.removeSelectedText()
        self._write_lines(edit_cursor, dictated_lines)
        edit_cursor.endEditBlock()
        self._end_cursor.setPosition(edit_cursor.position())
        self._written_text = self._read_text()
        self._undo_steps_after_writing = self._text_edit.document().availableUndoSteps()
        if is_cursor_following:
            self._text_edit.setTextCursor(edit_cursor)
        return True

    def get_end_position(self) -> int:
        """Where the sentence ends now: the next one is written after it."""
        return self._end_cursor.position()

    def _build_selection(self) -> QTextCursor:
        edit_cursor = QTextCursor(self._text_edit.document())
        edit_cursor.setPosition(self._start_cursor.position())
        edit_cursor.setPosition(self._end_cursor.position(), QTextCursor.MoveMode.KeepAnchor)
        return edit_cursor

    def _read_text(self) -> str:
        return self._build_selection().selectedText()
