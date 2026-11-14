"""A row of a review list that can be answered with the keyboard.

The row takes the focus (outlined in the highlight color): Up / Down move to the
previous / next row, Return gives the row's main answer. Mouse clicks work as usual.
"""

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QFrame

_RETURN_KEYS = (Qt.Key.Key_Return, Qt.Key.Key_Enter)
# The focused row is outlined in the highlight color (cheap: one style sheet per row).
_ROW_STYLE = "#keyboardAnswerRow:focus { border: 2px solid palette(highlight); border-radius: 4px; }"


class KeyboardAnswerRow(QFrame):
    """A framed row: arrows call `on_move(-1 | 1)`, Return calls `on_return()`."""

    def __init__(self, on_move: Callable[[int], None], on_return: Callable[[], None]) -> None:
        super().__init__()
        self.setObjectName("keyboardAnswerRow")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setStyleSheet(_ROW_STYLE)
        self._on_move = on_move
        self._on_return = on_return

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Down:
            self._on_move(1)
        elif event.key() == Qt.Key.Key_Up:
            self._on_move(-1)
        elif event.key() in _RETURN_KEYS:
            self._on_return()
        else:
            super().keyPressEvent(event)


def focus_row(rows: list[KeyboardAnswerRow], row_index: int, is_list_visible: bool) -> None:
    """Give the focus to a row of a list just (re)built (a new row is shown later by its layout)."""
    if 0 <= row_index < len(rows):
        if is_list_visible:
            rows[row_index].show()
        rows[row_index].setFocus(Qt.FocusReason.OtherFocusReason)
