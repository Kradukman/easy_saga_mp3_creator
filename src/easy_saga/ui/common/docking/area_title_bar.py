"""The slim bar of an area: its name, undock and put back buttons; dragged to dock the area elsewhere, or moved by
its menu (right-click, or Shift+F10 on its buttons: `area_move_menu.py`)."""

from typing import TYPE_CHECKING

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QContextMenuEvent, QKeyEvent, QMouseEvent
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QToolButton

from easy_saga.ui.common.context_menu import show_menu
from easy_saga.ui.common.docking.area_drag import AreaDrag
from easy_saga.ui.common.docking.area_move_menu import build_area_move_menu
from easy_saga.ui.common.docking.area_titles import get_area_title
from easy_saga.ui.common.docking.dock_host import PUT_BACK_SYMBOL
from easy_saga.ui.common.navigation_element_drag import is_drag_distance
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme import spacing
from easy_saga.ui.common.theme.style_state import set_style_role, set_text_role

if TYPE_CHECKING:
    from easy_saga.ui.common.docking.dockable_area import DockableArea

_UNDOCK_SYMBOL = "⧉"


class AreaTitleBar(QFrame):
    """The slim bar of an area: its name, undock and put back buttons, dragged to dock it elsewhere."""

    def __init__(self, area: "DockableArea") -> None:
        super().__init__()
        self._area = area
        self._press_position: QPoint | None = None
        self._drag: AreaDrag | None = None
        set_style_role(self, "areaBar")
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.title_label = QLabel()
        set_text_role(self.title_label, "muted")
        self.title_label.setMinimumWidth(1)  # a long name never limits how narrow the area can be
        self.title_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.undock_button, self.put_back_button = QToolButton(autoRaise=True), QToolButton(autoRaise=True)
        self.undock_button.setText(_UNDOCK_SYMBOL)
        self.put_back_button.setText(PUT_BACK_SYMBOL)
        self.undock_button.clicked.connect(lambda: self._area.undock())
        self.put_back_button.clicked.connect(lambda: self._area.put_back())
        bar_layout = QHBoxLayout(self)
        bar_layout.setContentsMargins(spacing.SPACING_S, 0, 0, 0)
        bar_layout.setSpacing(0)
        bar_layout.addWidget(self.title_label, stretch=1)
        for button in (self.put_back_button, self.undock_button):
            button.setFocusPolicy(Qt.FocusPolicy.TabFocus)  # Tab reaches it; a click does not take the keyboard
            button.setCursor(Qt.CursorShape.ArrowCursor)
            bar_layout.addWidget(button)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def retranslate(self) -> None:
        self.title_label.setText(get_area_title(self._area.area_key))
        self.undock_button.setToolTip(self.tr("Open in its own window (or drag this bar)"))
        self.put_back_button.setToolTip(self.tr("Put back at its initial place"))
        for button in (self.undock_button, self.put_back_button):
            button.setAccessibleName(button.toolTip())

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_position = event.position().toPoint()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag is None and is_drag_distance(self._press_position, event.position().toPoint()):
            self._drag = AreaDrag(self._area)
            self.grabKeyboard()  # Esc
        if self._drag is not None:
            self._drag.move_to(event.globalPosition())

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        drag = self._end_drag()
        if drag is not None:
            global_position = event.globalPosition()
            # Once this event is over: the bar is about to move to another window.
            QTimer.singleShot(0, lambda: drag.drop_at(global_position))

    def mouseDoubleClickEvent(self, _event: QMouseEvent) -> None:
        """Undock, or back home when away."""
        self._press_position = None
        QTimer.singleShot(0, self._area.put_back if self._area.is_away() else self._area.undock)

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        """Right-click on the bar, or Shift+F10 on its buttons: undock, put back, or move onto another area."""
        area_menu = build_area_move_menu(
            self._area,
            self,
            can_undock=not self.undock_button.isHidden(),
            can_put_back=not self.put_back_button.isHidden(),
        )
        show_menu(area_menu, event.globalPos())

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape and self._drag is not None:
            self._end_drag().cancel()
        else:
            super().keyPressEvent(event)

    def _end_drag(self) -> AreaDrag | None:
        drag, self._drag, self._press_position = self._drag, None, None
        if drag is not None:
            self.releaseKeyboard()
        return drag
