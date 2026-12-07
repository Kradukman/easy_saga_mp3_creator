"""An area's menu (right-click on its bar, or Shift+F10): what a drag of the bar does, from the keyboard too.

"Open in its own window", "Put back", and "Move to ▸" every other area shown now, then where on it: left, right,
above, below or as a tab (the drop sides of `area_drag.py`). EN 301 549: every drag and drop has a keyboard way.
"""

from functools import partial
from typing import TYPE_CHECKING

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QMenu, QWidget

from easy_saga.ui.common.docking.area_titles import get_area_title
from easy_saga.ui.common.docking.dock_layout import DropSide

if TYPE_CHECKING:
    from easy_saga.ui.common.docking.dockable_area import DockableArea


def build_area_move_menu(area: "DockableArea", parent: QWidget, can_undock: bool, can_put_back: bool) -> QMenu:
    """The area's menu: undock and put back (when its bar's buttons are there), dock on another area shown now."""
    area_menu = QMenu(parent)
    undock_text = QCoreApplication.translate("AreaMoveMenu", "Open in its own window")
    area_menu.addAction(undock_text, lambda: area.undock()).setEnabled(can_undock)
    put_back_text = QCoreApplication.translate("AreaMoveMenu", "Put back at its initial place")
    area_menu.addAction(put_back_text, lambda: area.put_back()).setEnabled(can_put_back)
    targets = _list_targets(area)
    move_menu = area_menu.addMenu(QCoreApplication.translate("AreaMoveMenu", "Move to"))
    move_menu.setEnabled(bool(targets))
    for target in targets:
        side_menu = move_menu.addMenu(get_area_title(target.area_key))
        for side, side_text in _list_side_texts():
            side_menu.addAction(side_text, partial(area.dock_on, target, side))
    return area_menu


def _list_targets(area: "DockableArea") -> list["DockableArea"]:
    """The other areas on screen the area may dock on, by title."""
    docking = area.docking
    if docking is None:
        return []
    targets = [
        target
        for target in docking.areas.values()
        if target is not area and target.is_shown_anywhere() and area.can_dock_on(target)
    ]
    return sorted(targets, key=lambda target: get_area_title(target.area_key).casefold())


def _list_side_texts() -> list[tuple[DropSide, str]]:
    return [
        (DropSide.LEFT, QCoreApplication.translate("AreaMoveMenu", "On its left")),
        (DropSide.RIGHT, QCoreApplication.translate("AreaMoveMenu", "On its right")),
        (DropSide.ABOVE, QCoreApplication.translate("AreaMoveMenu", "Above it")),
        (DropSide.BELOW, QCoreApplication.translate("AreaMoveMenu", "Below it")),
        (DropSide.TAB, QCoreApplication.translate("AreaMoveMenu", "As a tab beside it")),
    ]
