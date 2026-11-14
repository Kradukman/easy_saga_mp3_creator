"""Dragging an element between the tabs and the project tree (an episode section, a Script list).

The dragged data is the element key ("section:rushes", "list:dialog") under its own MIME type, so the
tree, the episode tab bars and the Script view buttons recognise it. Used by the episode pages and
by the navigation tree, hence here in common/.
"""

from PySide6.QtCore import QMimeData, QPoint, Qt
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import QApplication, QWidget

ELEMENT_MIME_TYPE = "application/x-easy-saga-navigation-element"
SECTION_KEY_PREFIX = "section:"
LIST_KEY_PREFIX = "list:"
# Dashed outline on a tab bar or button row while an element it can take is dragged over it.
DROP_HIGHLIGHT_STYLE = "border: 2px dashed palette(highlight); border-radius: 4px;"


def build_section_key(section: str) -> str:
    """Element key of an episode section ("section:rushes")."""
    return SECTION_KEY_PREFIX + section


def build_list_key(view_key: str) -> str:
    """Element key of a Script list ("list:dialog")."""
    return LIST_KEY_PREFIX + view_key


def build_element_mime_data(element_key: str) -> QMimeData:
    mime_data = QMimeData()
    mime_data.setData(ELEMENT_MIME_TYPE, element_key.encode("utf-8"))
    return mime_data


def read_dragged_element(mime_data: QMimeData) -> str | None:
    """The element key being dragged, None for anything else (files, episodes…)."""
    if not mime_data.hasFormat(ELEMENT_MIME_TYPE):
        return None
    return bytes(mime_data.data(ELEMENT_MIME_TYPE)).decode("utf-8") or None


def start_element_drag(source_widget: QWidget, element_key: str) -> None:
    """Drag this element (blocks until it is dropped or cancelled, as every Qt drag)."""
    element_drag = QDrag(source_widget)
    element_drag.setMimeData(build_element_mime_data(element_key))
    element_drag.exec(Qt.DropAction.MoveAction)


def is_drag_distance(press_position: QPoint | None, move_position: QPoint) -> bool:
    """True once the mouse moved far enough from the press to start a drag (not a click)."""
    if press_position is None:
        return False
    return (move_position - press_position).manhattanLength() >= QApplication.startDragDistance()
