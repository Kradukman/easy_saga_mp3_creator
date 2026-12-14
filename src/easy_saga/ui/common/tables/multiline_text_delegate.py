"""Editing a cell's text over several lines (`TableColumn.is_multiline`): a translation, a long text with line breaks.

Enter adds a line break; Tab, a click elsewhere or Cmd/Ctrl+Enter confirms; Esc cancels (Qt's delegate leaves Enter
to a text editor and handles Tab, Esc and the click).
"""

from PySide6.QtCore import QAbstractItemModel, QEvent, QModelIndex, QObject, QPersistentModelIndex, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QPlainTextEdit, QStyledItemDelegate, QStyleOptionViewItem, QWidget

ModelIndex = QModelIndex | QPersistentModelIndex


class MultilineTextDelegate(QStyledItemDelegate):
    """A cell edited in a plain text box: the text keeps its line breaks."""

    def createEditor(self, parent: QWidget, _option: QStyleOptionViewItem, index: ModelIndex) -> QWidget:
        """A plain text box named after the column, for a screen reader."""
        editor = QPlainTextEdit(parent)
        editor.setTabChangesFocus(True)  # Tab confirms and goes to the next cell, as in a one-line cell
        column_title = index.model().headerData(index.column(), Qt.Orientation.Horizontal)
        editor.setAccessibleName(str(column_title or ""))
        return editor

    def setEditorData(self, editor: QWidget, index: ModelIndex) -> None:
        """The cell's text in the box, the cursor at its end."""
        if isinstance(editor, QPlainTextEdit):
            editor.setPlainText(str(index.data(Qt.ItemDataRole.EditRole) or ""))
            editor.moveCursor(editor.textCursor().MoveOperation.End)

    def setModelData(self, editor: QWidget, model: QAbstractItemModel, index: ModelIndex) -> None:
        """The typed text back in the cell."""
        if isinstance(editor, QPlainTextEdit):
            model.setData(index, editor.toPlainText(), Qt.ItemDataRole.EditRole)

    def updateEditorGeometry(self, editor: QWidget, option: QStyleOptionViewItem, _index: ModelIndex) -> None:
        """Over the cell, one line higher: room to add a line."""
        cell_rect = option.rect
        cell_rect.setHeight(cell_rect.height() + editor.fontMetrics().lineSpacing())
        editor.setGeometry(cell_rect)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Cmd/Ctrl+Enter confirms (Enter alone adds a line break)."""
        if (
            isinstance(watched, QPlainTextEdit)
            and isinstance(event, QKeyEvent)
            and event.type() == QEvent.Type.KeyPress
            and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
            and event.modifiers() & Qt.KeyboardModifier.ControlModifier
        ):
            self.commitData.emit(watched)
            self.closeEditor.emit(watched, QStyledItemDelegate.EndEditHint.NoHint)
            return True
        return super().eventFilter(watched, event)
