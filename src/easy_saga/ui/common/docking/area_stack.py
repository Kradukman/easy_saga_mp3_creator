"""Pages shown one at a time, some (or all) of them dockable areas.

It holds the areas' homes but speaks in areas: `currentWidget()` is the area, wherever it is. A page open elsewhere is
not shown here (its empty place would be): asking for it brings it to the front.
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QStackedWidget, QWidget

from easy_saga.ui.common.docking.dock_host import AreaHome
from easy_saga.ui.common.docking.dockable_area import DockableArea


class AreaStack(QStackedWidget):
    """Pages shown one at a time; a page that is a dockable area shows its home (see the module's docstring)."""

    page_needed = Signal(object)  # the shown page was opened elsewhere: show this one instead (by the owner)

    def addWidget(self, page: QWidget) -> int:
        if not isinstance(page, DockableArea):
            return super().addWidget(page)
        page.away_changed.connect(lambda _is_away: self._leave_empty_page())
        return super().addWidget(page.home)

    def setCurrentWidget(self, page: QWidget) -> None:
        self.show_page(page)

    def show_page(self, page: QWidget) -> bool:
        """False when the page is open elsewhere: it is brought to the front, the page shown here does not change."""
        if not isinstance(page, DockableArea):
            super().setCurrentWidget(page)
            return True
        if page.home.is_empty() and page.home is not super().currentWidget():
            page.show_where_it_is(is_focus_moved=False)
            return False
        super().setCurrentWidget(page.home)
        return True

    def currentWidget(self) -> QWidget | None:
        current_page = super().currentWidget()
        return current_page.area if isinstance(current_page, AreaHome) else current_page

    def _leave_empty_page(self) -> None:
        current_page = super().currentWidget()
        if not isinstance(current_page, AreaHome) or not current_page.is_empty():
            return
        for index in range(self.count()):
            page = self.widget(index)
            if not isinstance(page, AreaHome) or not page.is_empty():
                self.page_needed.emit(page.area if isinstance(page, AreaHome) else page)
                return
