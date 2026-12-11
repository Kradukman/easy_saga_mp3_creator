"""Dragging an element between the tabs and the project tree (an episode section, a Script list), one way.

The dragged data is the element key ("section:rushes", "list:dialog") under its own MIME type, so the tree, the
episode tab bars and the Script view buttons recognise it. `ElementDragStarter`: a press then a move far enough on a
watched widget (a tab, a button) drags its element instead of clicking it; `ElementDropTarget`: a widget takes the
elements of one kind (by key prefix), outlined while one hovers, and says which one was dropped.
"""

from collections.abc import Callable

from PySide6.QtCore import QEvent, QMimeData, QObject, QPoint, Qt, Signal
from PySide6.QtGui import QCursor, QDrag, QDragEnterEvent, QDropEvent, QMouseEvent
from PySide6.QtWidgets import QApplication, QWidget

from easy_saga.ui.common.theme.style_state import set_style_state

ELEMENT_MIME_TYPE = "application/x-easy-saga-navigation-element"
SECTION_KEY_PREFIX = "section:"
LIST_KEY_PREFIX = "list:"


def build_section_key(section: str) -> str:
    """Element key of an episode section ("section:rushes")."""
    return SECTION_KEY_PREFIX + section


def build_list_key(view_key: str) -> str:
    """Element key of a Script list ("list:dialog")."""
    return LIST_KEY_PREFIX + view_key


def build_element_mime_data(element_key: str) -> QMimeData:
    """What a dragged navigation element carries: its key."""
    mime_data = QMimeData()
    mime_data.setData(ELEMENT_MIME_TYPE, element_key.encode("utf-8"))
    return mime_data


def read_dragged_element(mime_data: QMimeData) -> str | None:
    """The element key being dragged, None for anything else (files, episodes…)."""
    if not mime_data.hasFormat(ELEMENT_MIME_TYPE):
        return None
    return bytes(mime_data.data(ELEMENT_MIME_TYPE)).decode("utf-8") or None


def start_element_drag(source_widget: QWidget, element_key: str) -> bool:
    """Drag this element (blocks until it is dropped or cancelled, as every Qt drag). True when it was dropped outside
    the app's windows."""
    element_drag = QDrag(source_widget)
    element_drag.setMimeData(build_element_mime_data(element_key))
    drop_action = element_drag.exec(Qt.DropAction.MoveAction)
    return drop_action == Qt.DropAction.IgnoreAction and QApplication.topLevelAt(QCursor.pos()) is None


def is_drag_distance(press_position: QPoint | None, move_position: QPoint) -> bool:
    """True once the mouse moved far enough from the press to start a drag (not a click)."""
    if press_position is None:
        return False
    return (move_position - press_position).manhattanLength() >= QApplication.startDragDistance()


def read_dragged_element_with_prefix(mime_data: QMimeData, key_prefix: str) -> str | None:
    """The dragged element key when it is of this kind ("section:", "list:"), else None."""
    element_key = read_dragged_element(mime_data)
    return element_key if element_key and element_key.startswith(key_prefix) else None


# The element of a widget pressed at a position (None: nothing to drag there).
ElementAt = Callable[[QWidget, QPoint], str | None]


class ElementDragStarter(QObject):
    """A press then a move far enough on a watched widget drags its element (a click stays a click)."""

    dropped_outside = Signal(str, QPoint)  # element key, where on the screen: outside the app's windows

    def __init__(self, parent: QObject, element_at: ElementAt) -> None:
        super().__init__(parent)
        self._element_at = element_at
        self._press_position: QPoint | None = None

    def watch(self, widget: QWidget) -> None:
        """Let the widget's elements be dragged."""
        widget.installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if isinstance(event, QMouseEvent) and isinstance(watched, QWidget):
            if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self._press_position = event.position().toPoint()
            elif event.type() == QEvent.Type.MouseMove and event.buttons() & Qt.MouseButton.LeftButton:
                if is_drag_distance(self._press_position, event.position().toPoint()):
                    element_key = self._element_at(watched, self._press_position)
                    self._press_position = None
                    if element_key:
                        if hasattr(watched, "setDown"):
                            watched.setDown(False)  # a drag is not a click
                        if start_element_drag(watched, element_key):
                            self.dropped_outside.emit(element_key, QCursor.pos())
                        return True
            elif event.type() == QEvent.Type.MouseButtonRelease:
                self._press_position = None
        return super().eventFilter(watched, event)


class ElementDropTarget(QObject):
    """`target` takes the dragged elements whose key starts with `key_prefix`; outlined while one hovers."""

    element_dropped = Signal(str)  # the element key

    def __init__(self, target: QWidget, key_prefix: str) -> None:
        super().__init__(target)
        self._target = target
        self._key_prefix = key_prefix
        target.setAcceptDrops(True)
        target.installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is not self._target:
            return super().eventFilter(watched, event)
        if event.type() in (QEvent.Type.DragEnter, QEvent.Type.DragMove):
            return self._on_drag_entered(event)
        if event.type() == QEvent.Type.DragLeave:
            set_style_state(self._target, "dropTarget", False)
        elif event.type() == QEvent.Type.Drop:
            set_style_state(self._target, "dropTarget", False)
            element_key = read_dragged_element_with_prefix(event.mimeData(), self._key_prefix)
            if element_key:
                event.acceptProposedAction()
                self.element_dropped.emit(element_key)
            return True
        return super().eventFilter(watched, event)

    def _on_drag_entered(self, event: QDragEnterEvent | QDropEvent) -> bool:
        if not read_dragged_element_with_prefix(event.mimeData(), self._key_prefix):
            event.ignore()
            return True
        set_style_state(self._target, "dropTarget", True)
        event.acceptProposedAction()
        return True
