"""Pages reached by a tab or a button have no title bar at home: the button opens them in their own window, by its
right-click menu or dragged out of the app's windows."""

from collections.abc import Callable

from PySide6.QtCore import QCoreApplication, QObject, QPoint, Qt
from PySide6.QtWidgets import QMenu, QWidget

from easy_saga.ui.common.context_menu import show_menu
from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.ui.common.navigation_element_drag import ElementDragStarter

_PAGE_KEY_PREFIX = "page:"


def add_docking_action(menu: QMenu, page: DockableArea) -> None:
    """Open in its own window, or Put back."""
    if page.is_away():
        menu.addAction(QCoreApplication.translate("PageButtons", "Put back at its initial place"), page.put_back)
    else:
        menu.addAction(QCoreApplication.translate("PageButtons", "Open in its own window"), page.undock)


class PageButtons(QObject):
    """The buttons of a row of pages."""

    def __init__(self, parent: QObject, find_page: Callable[[QWidget], DockableArea]) -> None:
        super().__init__(parent)
        self._find_page = find_page
        self._buttons: list[QWidget] = []
        self.button_drag = ElementDragStarter(self, self._get_page_key)
        self.button_drag.dropped_outside.connect(self._undock_page)

    def watch(self, button: QWidget) -> None:
        """Make a page's button draggable and give it the page's menu (right-click)."""
        self._buttons.append(button)
        self.button_drag.watch(button)
        button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        button.customContextMenuRequested.connect(
            lambda position: show_menu(self.build_page_menu(button), button.mapToGlobal(position))
        )

    def build_page_menu(self, button: QWidget) -> QMenu:
        """The menu of a page's button: where to move the page."""
        page_menu = QMenu(button)
        add_docking_action(page_menu, self._find_page(button))
        return page_menu

    def _get_page_key(self, button: QWidget, _position: QPoint) -> str:
        return _PAGE_KEY_PREFIX + self._find_page(button).area_key

    def _undock_page(self, page_key: str, position: QPoint) -> None:
        pages = (self._find_page(button) for button in self._buttons)
        next(page for page in pages if _PAGE_KEY_PREFIX + page.area_key == page_key).undock(position)
