"""How the mouse acts on a rush's waveform (pyqtgraph's view box, with the rules of an audio editor).

- left-drag: selects a passage (`selection_dragged`); a simple click is left to the waveform (it seeks);
- Shift + left-drag, or a middle-drag: pans in time;
- mouse wheel: zooms in time around the pointer; a horizontal swipe (trackpad): pans in time;
- right-click: asks for the waveform's menu (`context_menu_requested`).
"""

import pyqtgraph
from PySide6.QtCore import QPoint, QPointF, Qt, Signal

# A horizontal swipe of one wheel step (120) moves the view by this part of its width.
_SWIPE_STEP_FRACTION = 0.1
_WHEEL_STEP = 120


class RushViewBox(pyqtgraph.ViewBox):
    """The waveform's view box: only time zooms and pans; a drag selects."""

    selection_dragged = Signal(float, float, bool)  # (seconds where the drag started, seconds now, is finished)
    context_menu_requested = Signal(QPoint)  # global position of the right-click

    def __init__(self) -> None:
        super().__init__()
        self.setMouseEnabled(x=True, y=False)

    def mouseDragEvent(self, event, axis: int | None = None) -> None:
        is_pan = event.button() == Qt.MouseButton.MiddleButton or (
            event.button() == Qt.MouseButton.LeftButton and event.modifiers() & Qt.KeyboardModifier.ShiftModifier
        )
        if is_pan:
            self._pan_with(event)
        elif event.button() == Qt.MouseButton.LeftButton:
            event.accept()
            drag_start = self.mapSceneToView(event.buttonDownScenePos()).x()
            drag_now = self.mapSceneToView(event.scenePos()).x()
            self.selection_dragged.emit(drag_start, drag_now, event.isFinish())
        else:
            event.ignore()  # pyqtgraph's right-drag would zoom vertically

    def mouseClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.RightButton:
            event.accept()
            self.context_menu_requested.emit(event.screenPos().toPoint())
            return
        super().mouseClickEvent(event)

    def wheelEvent(self, event, axis: int | None = None) -> None:
        if event.orientation() == Qt.Orientation.Horizontal:
            event.accept()
            visible_start, visible_end = self.viewRange()[0]
            swipe_seconds = (visible_end - visible_start) * _SWIPE_STEP_FRACTION * event.delta() / _WHEEL_STEP
            self.translateBy(x=-swipe_seconds)
            return
        super().wheelEvent(event, axis)

    def _pan_with(self, event) -> None:
        """Move the view by the mouse's move since the last event (time only)."""
        event.accept()
        moved_by = self.mapToView(QPointF(event.pos())) - self.mapToView(QPointF(event.lastPos()))
        self.translateBy(x=-moved_by.x())
