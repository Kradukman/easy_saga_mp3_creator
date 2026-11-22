"""Real mouse gestures on a rush waveform, for the tests (pyqtgraph needs moves 10 ms or more apart)."""

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication


def _waveform_point(waveform_view, seconds):
    """Where `seconds` is in the waveform's viewport (the middle of its height)."""
    scene_point = waveform_view.view_box.mapViewToScene(QPointF(seconds, 0))
    return waveform_view.mapFromScene(scene_point)


def _hover(viewport, point):
    """The mouse comes over `point` before pressing, as a real mouse does (items under it may claim the drag)."""
    hover_event = QMouseEvent(
        QEvent.Type.MouseMove,
        QPointF(point),
        QPointF(viewport.mapToGlobal(point)),
        Qt.MouseButton.NoButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
    )
    QTest.qWait(15)  # pyqtgraph drops mouse moves closer than 10 ms
    QApplication.sendEvent(viewport, hover_event)
    QTest.qWait(15)


def _drag_on_waveform(waveform_view, from_seconds, to_seconds, modifiers=Qt.KeyboardModifier.NoModifier):
    """A real mouse drag: press, a few moves with the button held, release."""
    viewport = waveform_view.viewport()
    start_point = _waveform_point(waveform_view, from_seconds)
    end_point = _waveform_point(waveform_view, to_seconds)
    _hover(viewport, start_point)
    QTest.mousePress(viewport, Qt.MouseButton.LeftButton, modifiers, start_point)
    for step in range(1, 6):
        move_point = start_point + (end_point - start_point) * step / 5
        move_event = QMouseEvent(
            QEvent.Type.MouseMove,
            QPointF(move_point),
            QPointF(viewport.mapToGlobal(move_point)),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.LeftButton,
            modifiers,
        )
        QApplication.sendEvent(viewport, move_event)
    QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, modifiers, end_point)


def _drag_up_on_waveform(waveform_view, at_seconds, up_pixels):
    """A real vertical mouse drag (press, moves with the button held, release)."""
    viewport = waveform_view.viewport()
    start_point = _waveform_point(waveform_view, at_seconds)
    end_point = start_point - QPoint(0, up_pixels)
    _hover(viewport, start_point)
    QTest.mousePress(viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start_point)
    for step in range(1, 7):
        move_point = start_point + (end_point - start_point) * step / 6
        move_event = QMouseEvent(
            QEvent.Type.MouseMove,
            QPointF(move_point),
            QPointF(viewport.mapToGlobal(move_point)),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        QTest.qWait(15)  # pyqtgraph drops mouse moves closer than 10 ms (as a hand never sends them)
        QApplication.sendEvent(viewport, move_event)
    QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end_point)
