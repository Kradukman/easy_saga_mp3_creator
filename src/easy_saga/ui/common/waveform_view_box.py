"""How the mouse acts on a waveform (pyqtgraph's view box, with the rules of an audio editor).

- left-drag sideways: selects a passage (`selection_dragged`); a simple click is left to the waveform (it seeks);
- left-drag up or down: changes the volume (`gain_dragged`, about 1 dB per 4 pixels); the drag's first move decides;
- Shift + left-drag, or a middle-drag: pans in time;
- mouse wheel: zooms in time around the pointer; a horizontal swipe (trackpad): pans in time;
- right-click: asks for the waveform's menu (`context_menu_requested`).
"""

import pyqtgraph
from pyqtgraph.GraphicsScene.mouseEvents import MouseClickEvent, MouseDragEvent
from PySide6.QtCore import QPoint, QPointF, Qt, Signal
from PySide6.QtWidgets import QGraphicsSceneWheelEvent

# A horizontal swipe of one wheel step (120) moves the view by this part of its width.
_SWIPE_STEP_FRACTION = 0.1
_WHEEL_STEP = 120
PIXELS_PER_DB = 4.0


class WaveformViewBox(pyqtgraph.ViewBox):
    """The waveform's view box: only time zooms and pans; a drag selects."""

    selection_dragged = Signal(float, float, bool)  # (seconds where the drag started, seconds now, is finished)
    context_menu_requested = Signal(QPoint)  # global position of the right-click
    gain_dragged = Signal(float, bool)  # (dB added since the last move, is finished)

    def __init__(self) -> None:
        super().__init__()
        self.setMouseEnabled(x=True, y=False)
        self._is_gain_drag = False

    def mouseDragEvent(self, event: MouseDragEvent, axis: int | None = None) -> None:
        is_pan = event.button() == Qt.MouseButton.MiddleButton or (
            event.button() == Qt.MouseButton.LeftButton and event.modifiers() & Qt.KeyboardModifier.ShiftModifier
        )
        if is_pan:
            self._pan_with(event)
        elif event.button() == Qt.MouseButton.LeftButton:
            event.accept()
            if event.isStart():
                moved_by = event.screenPos() - event.buttonDownScreenPos()
                self._is_gain_drag = abs(moved_by.y()) > abs(moved_by.x())
            if self._is_gain_drag:
                moved_up_pixels = event.lastScreenPos().y() - event.screenPos().y()
                self.gain_dragged.emit(moved_up_pixels / PIXELS_PER_DB, event.isFinish())
                return
            drag_start = self.mapSceneToView(event.buttonDownScenePos()).x()
            drag_now = self.mapSceneToView(event.scenePos()).x()
            self.selection_dragged.emit(drag_start, drag_now, event.isFinish())
        else:
            event.ignore()  # pyqtgraph's right-drag would zoom vertically

    def mouseClickEvent(self, event: MouseClickEvent) -> None:
        if event.button() == Qt.MouseButton.RightButton:
            event.accept()
            self.context_menu_requested.emit(event.screenPos().toPoint())
            return
        super().mouseClickEvent(event)

    def wheelEvent(self, event: QGraphicsSceneWheelEvent, axis: int | None = None) -> None:
        if event.orientation() == Qt.Orientation.Horizontal:
            event.accept()
            visible_start, visible_end = self.viewRange()[0]
            swipe_seconds = (visible_end - visible_start) * _SWIPE_STEP_FRACTION * event.delta() / _WHEEL_STEP
            self.translateBy(x=-swipe_seconds)
            return
        super().wheelEvent(event, axis)

    def _pan_with(self, event: MouseDragEvent) -> None:
        """Move the view by the mouse's move since the last event (time only)."""
        event.accept()
        moved_by = self.mapToView(QPointF(event.pos())) - self.mapToView(QPointF(event.lastPos()))
        self.translateBy(x=-moved_by.x())
