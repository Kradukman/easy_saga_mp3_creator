"""Rows dragged out of a table and dropped into a table at a place: the shared drag and drop of `DataTable`.

`DataTable.enable_row_drag(mime_type, encode_rows)` lets the user drag the row under the mouse: its data is what
`encode_rows` makes of it. `DataTable.enable_row_drop(mime_types, on_drop)` accepts those types: while dragging over
the table a line shows where the rows will land (between two rows, or after the last one), and the drop calls
`on_drop(mime_data, position)` with that insertion position (0: before the first shown row). Both watch the view's
viewport (an event filter), so the table's model stays as it is. A table whose order is the user's
(`DataTable(is_sortable=False)`) gives positions in its rows' order.
A table whose rows are dragged within itself also moves them from the keyboard (`RowKeyboardMove`): Alt+↑ / Alt+↓
move the current row through the same `on_drop` (EN 301 549: every drag and drop has a keyboard way).
"""

from collections.abc import Callable

from PySide6.QtCore import QByteArray, QEvent, QMimeData, QObject, QPoint, Qt
from PySide6.QtGui import QDrag, QDragMoveEvent, QDropEvent, QMouseEvent, QPalette
from PySide6.QtWidgets import QAbstractItemView, QApplication, QWidget

from easy_saga.ui.common.tables.table_column import Row

_INDICATOR_HEIGHT = 2  # the line showing where the rows will land, in pixels


class RowDragSource(QObject):
    """Starts a drag of the row under the mouse, with its data in `mime_type`."""

    def __init__(
        self,
        view: QAbstractItemView,
        get_row_at: Callable[[object], Row | None],
        mime_type: str,
        encode_rows: Callable[[list[Row]], bytes],
    ) -> None:
        super().__init__(view)
        self._view = view
        self._get_row_at = get_row_at
        self.mime_type = mime_type
        self._encode_rows = encode_rows
        self._press_position: QPoint | None = None
        view.viewport().installEventFilter(self)

    def build_mime_data(self, rows: list[Row]) -> QMimeData:
        """The data a drag of these rows carries."""
        mime_data = QMimeData()
        mime_data.setData(self.mime_type, QByteArray(self._encode_rows(rows)))
        return mime_data

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            self._press_position = event.position().toPoint()
        elif event.type() == QEvent.Type.MouseButtonRelease:
            self._press_position = None
        elif event.type() == QEvent.Type.MouseMove and self._is_drag_started(event):
            self._start_drag()
            return True
        return False

    def _is_drag_started(self, event: QMouseEvent) -> bool:
        if self._press_position is None or not event.buttons() & Qt.MouseButton.LeftButton:
            return False
        moved = (event.position().toPoint() - self._press_position).manhattanLength()
        return moved >= QApplication.startDragDistance()

    def _start_drag(self) -> None:
        row = self._get_row_at(self._view.indexAt(self._press_position))
        self._press_position = None
        if row is None:
            return
        drag = QDrag(self._view)
        drag.setMimeData(self.build_mime_data([row]))
        drag.exec(Qt.DropAction.CopyAction | Qt.DropAction.MoveAction)


class RowDropTarget(QObject):
    """Accepts rows of the given types and tells where they were dropped (an insertion position)."""

    def __init__(
        self,
        view: QAbstractItemView,
        mime_types: tuple[str, ...],
        on_drop: Callable[[QMimeData, int], None],
    ) -> None:
        super().__init__(view)
        self._view = view
        self._mime_types = mime_types
        self._on_drop = on_drop
        self.indicator = QWidget(view.viewport())
        self.indicator.setAutoFillBackground(True)
        self.indicator.setBackgroundRole(QPalette.ColorRole.Highlight)  # the theme's selection color
        self.indicator.hide()
        view.viewport().setAcceptDrops(True)
        view.viewport().installEventFilter(self)

    def accepts(self, mime_data: QMimeData) -> bool:
        """True when the dragged data is of a kind the target takes."""
        return any(mime_data.hasFormat(mime_type) for mime_type in self._mime_types)

    def find_position(self, point: QPoint) -> int:
        """Where rows dropped at this point go: before the row under it (its upper half) or after it (its lower
        half); after the last row below the rows."""
        index = self._view.indexAt(point)
        row_count = self._view.model().rowCount()
        if not index.isValid():
            return row_count
        row_rect = self._view.visualRect(index)
        is_lower_half = point.y() > row_rect.center().y()
        return index.row() + (1 if is_lower_half else 0)

    def drop(self, mime_data: QMimeData, point: QPoint) -> bool:
        """Drop the data at this point; False when its type is not accepted."""
        self.indicator.hide()
        return self.drop_at_position(mime_data, self.find_position(point))

    def drop_at_position(self, mime_data: QMimeData, position: int) -> bool:
        """Drop the data at this insertion position (0: before the first row); False when its type is not accepted."""
        if not self.accepts(mime_data):
            return False
        self._on_drop(mime_data, position)
        return True

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        event_type = event.type()
        if event_type in (QEvent.Type.DragEnter, QEvent.Type.DragMove):
            return self._on_drag_over(event)
        if event_type == QEvent.Type.DragLeave:
            self.indicator.hide()
            return False
        if event_type == QEvent.Type.Drop:
            is_dropped = self.drop(event.mimeData(), event.position().toPoint())
            if is_dropped:
                event.acceptProposedAction()
            return is_dropped
        return False

    def _on_drag_over(self, event: QDragMoveEvent | QDropEvent) -> bool:
        if not self.accepts(event.mimeData()):
            event.ignore()
            self.indicator.hide()
            return True
        event.acceptProposedAction()
        self._show_indicator(self.find_position(event.position().toPoint()))
        return True

    def _show_indicator(self, position: int) -> None:
        """The line between the rows where the drop lands (under the last row when it goes at the end)."""
        model = self._view.model()
        if model.rowCount() == 0:
            line_y = 0
        elif position < model.rowCount():
            line_y = self._view.visualRect(model.index(position, 0)).top()
        else:
            line_y = self._view.visualRect(model.index(model.rowCount() - 1, 0)).bottom()
        self.indicator.setGeometry(0, max(0, line_y - 1), self._view.viewport().width(), _INDICATOR_HEIGHT)
        self.indicator.show()
        self.indicator.raise_()


class RowKeyboardMove(QObject):
    """Alt+↑ / Alt+↓ on a table whose rows are dragged within it: the current row moves one place, as if dropped."""

    def __init__(
        self,
        view: QAbstractItemView,
        get_row_at: Callable[[object], Row | None],
        drag_source: RowDragSource,
        drop_target: RowDropTarget,
    ) -> None:
        super().__init__(view)
        self._view = view
        self._get_row_at = get_row_at
        self._drag_source = drag_source
        self._drop_target = drop_target
        view.installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() != QEvent.Type.KeyPress or event.modifiers() != Qt.KeyboardModifier.AltModifier:
            return False
        steps = {Qt.Key.Key_Up: -1, Qt.Key.Key_Down: 1}
        if event.key() not in steps:
            return False
        self.move_current_row(steps[event.key()])
        return True

    def move_current_row(self, step: int) -> None:
        """The current row goes `step` places up (-1) or down (1), then stays the current one."""
        current_index = self._view.currentIndex()
        row = self._get_row_at(current_index)
        new_row_number = current_index.row() + step
        if row is None or not 0 <= new_row_number < self._view.model().rowCount():
            return
        position = new_row_number if step < 0 else new_row_number + 1  # inserted before the row it passes
        if self._drop_target.drop_at_position(self._drag_source.build_mime_data([row]), position):
            self._view.setCurrentIndex(self._view.model().index(new_row_number, current_index.column()))
