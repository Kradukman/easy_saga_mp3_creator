"""The right-click menu from the keyboard, the same way in the whole app (EN 301 549: every action without a mouse;
rules: the expert-accessibility skill).

Shift+F10 and the Menu key open the context menu of the control that has the focus: at its current row in a list,
a table or a tree, at the text cursor in a text, else in its middle. The control gets a keyboard `QContextMenuEvent`,
so its own right-click code runs (`customContextMenuRequested` or `contextMenuEvent`): nothing to add per feature.
macOS has no Menu key: Shift+F10 is the way there.
"""

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QContextMenuEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import QAbstractItemView, QApplication, QPlainTextEdit, QTextEdit, QWidget

CONTEXT_MENU_KEYS = (QKeySequence("Shift+F10"), QKeySequence(Qt.Key.Key_Menu))


def install_keyboard_context_menu(window: QWidget) -> None:
    """Once, on the main window: the keys work in every window of the app."""
    for key_sequence in CONTEXT_MENU_KEYS:
        shortcut = QShortcut(key_sequence, window)
        shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
        shortcut.activated.connect(open_focused_context_menu)


def open_focused_context_menu() -> None:
    """The context menu of the focused control, where its keyboard cursor is."""
    focused_widget = QApplication.focusWidget()
    if focused_widget is None:
        return
    target, position = _find_menu_place(focused_widget)
    menu_event = QContextMenuEvent(QContextMenuEvent.Reason.Keyboard, position, target.mapToGlobal(position))
    QApplication.sendEvent(target, menu_event)


def _find_menu_place(widget: QWidget) -> tuple[QWidget, QPoint]:
    """The widget to send the event to and where: a view's viewport at its current row, a text's at its cursor."""
    if isinstance(widget, QAbstractItemView):
        row_rect = widget.visualRect(widget.currentIndex())
        return widget.viewport(), row_rect.center() if row_rect.isValid() else QPoint(0, 0)
    if isinstance(widget, (QTextEdit, QPlainTextEdit)):
        return widget.viewport(), widget.cursorRect().center()
    return widget, widget.rect().center()
