"""View ▸ Undock: every area of the page shown (and every one that is away), ticked when it is away."""

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QMenu

from easy_saga.ui.common.docking.area_titles import get_area_title
from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.ui.docking_controller import DockingController


class DockingMenu(QObject):
    """View ▸ Undock: every area of the page shown (and every one away), ticked when it is away."""

    def __init__(self, undock_menu: QMenu, docking: DockingController) -> None:
        super().__init__(undock_menu)
        self._undock_menu = undock_menu
        self._docking = docking
        undock_menu.aboutToShow.connect(self.fill)
        # Never empty: macOS disables an empty submenu, which then could not be opened to be filled.
        undock_menu.addAction("")

    def fill(self) -> None:
        """Fill the menu with the areas shown or away, each ticked when away."""
        self._undock_menu.clear()
        for area in self._docking.areas.values():
            if area.isVisible() or area.is_away():
                undock_action = self._undock_menu.addAction(get_area_title(area.area_key))
                undock_action.setCheckable(True)
                undock_action.setChecked(area.is_away())
                undock_action.triggered.connect(lambda is_checked, area=area: self._move(area, is_checked))

    def _move(self, area: DockableArea, is_undocked: bool) -> None:
        if is_undocked:
            area.undock()
        else:
            area.put_back()
