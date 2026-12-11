"""Dragging an area by its title bar onto another one, in any window of the app.

It follows the mouse itself instead of a `QDrag`: on macOS, a drag released on nothing flies back for a moment before
the app is told, which would delay every undock.
"""

from typing import TYPE_CHECKING

from PySide6.QtCore import QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent
from PySide6.QtWidgets import QApplication, QWidget

from easy_saga.ui.common.docking.dock_layout import DropSide
from easy_saga.ui.common.theme.active_theme import current_tokens

if TYPE_CHECKING:
    from easy_saga.ui.common.docking.dockable_area import DockableArea

_CENTER_SHARE = 0.4  # of the width and height of the target: dropped there, the area is a tab
_HIGHLIGHT_ALPHA = 70


def find_drop_side(size_width: int, size_height: int, position: QPoint) -> DropSide:
    """The nearest side of the target, or a tab near its center."""
    x, y = position.x() / max(1, size_width), position.y() / max(1, size_height)
    if abs(x - 0.5) < _CENTER_SHARE / 2 and abs(y - 0.5) < _CENTER_SHARE / 2:
        return DropSide.TAB
    distances = {DropSide.LEFT: x, DropSide.RIGHT: 1 - x, DropSide.ABOVE: y, DropSide.BELOW: 1 - y}
    return min(distances, key=distances.get)


def get_landing_rect(target_rect: QRect, side: DropSide) -> QRect:
    """The part of the target the dropped area will take."""
    landing_rect = QRect(target_rect)
    if side in (DropSide.LEFT, DropSide.RIGHT):
        landing_rect.setWidth(target_rect.width() // 2)
        if side is DropSide.RIGHT:
            landing_rect.moveRight(target_rect.right())
    elif side in (DropSide.ABOVE, DropSide.BELOW):
        landing_rect.setHeight(target_rect.height() // 2)
        if side is DropSide.BELOW:
            landing_rect.moveBottom(target_rect.bottom())
    return landing_rect


class LandingHighlight(QWidget):
    """Over the target: where the area will land."""

    def __init__(self, target: QWidget, landing_rect: QRect) -> None:
        super().__init__(target)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setGeometry(landing_rect)
        self.raise_()
        self.show()

    def paintEvent(self, _event: QPaintEvent) -> None:
        color = QColor(current_tokens().accent)
        painter = QPainter(self)
        painter.setPen(color)
        color.setAlpha(_HIGHLIGHT_ALPHA)
        painter.setBrush(color)
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))


class AreaDrag:
    """One drag, from the first move to the release (or Esc)."""

    def __init__(self, area: "DockableArea") -> None:
        self._area = area
        self._target: DockableArea | None = None
        self._side = DropSide.TAB
        self._highlight: LandingHighlight | None = None
        QApplication.setOverrideCursor(Qt.CursorShape.ClosedHandCursor)

    def move_to(self, global_position: QPointF) -> None:
        """Follow the mouse: show where the area would land, or that it cannot land there."""
        position = global_position.toPoint()
        hovered_area = find_area_at(position)
        is_allowed = hovered_area is None or hovered_area is self._area or self._area.can_dock_on(hovered_area)
        QApplication.changeOverrideCursor(
            Qt.CursorShape.ClosedHandCursor if is_allowed else Qt.CursorShape.ForbiddenCursor
        )
        target = hovered_area if is_allowed and hovered_area is not self._area else None
        side = self._side
        if target is not None:
            side = find_drop_side(target.width(), target.height(), target.mapFromGlobal(position))
        if target is not self._target or side is not self._side:
            self._show_landing(target, side)

    def drop_at(self, global_position: QPointF) -> None:
        """Dock where the highlight is; outside the app's windows, a window of its own."""
        self.move_to(global_position)
        target, side = self._target, self._side
        self.cancel()
        if target is not None:
            self._area.dock_on(target, side)
        elif QApplication.topLevelAt(global_position.toPoint()) is None:
            self._area.undock(global_position.toPoint())

    def cancel(self) -> None:
        """Stop the drag without moving the area."""
        self._show_landing(None, self._side)
        QApplication.restoreOverrideCursor()

    def _show_landing(self, target: "DockableArea | None", side: DropSide) -> None:
        if self._highlight is not None:
            self._highlight.hide()
            self._highlight.deleteLater()
            self._highlight = None
        self._target, self._side = target, side
        if target is not None:
            self._highlight = LandingHighlight(target, get_landing_rect(target.rect(), side))


def find_area_at(global_position: QPoint) -> "DockableArea | None":
    """The innermost area at this place of the screen."""
    widget = QApplication.widgetAt(global_position)
    while widget is not None and not hasattr(widget, "can_dock_on"):
        widget = widget.parentWidget()
    return widget
