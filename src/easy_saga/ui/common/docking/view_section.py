"""A feature of an episode shown as view buttons over its pages (Rushes, Edit and Mix, Finish), one way.

The buttons (`ViewButtonRow`) choose the page of the stack (`AreaStack`) shown; each button also takes a page out
(`PageButtons`: undock, dock elsewhere); a page open elsewhere is brought to the front instead of shown here. A
subclass builds its pages, then gives them to `_show_pages` (with any widget to show between the buttons and the pages,
as Finish's audio file), and writes the buttons' texts in its `retranslate`.
"""

from collections.abc import Sequence

from PySide6.QtWidgets import QVBoxLayout, QWidget

from easy_saga.ui.common.docking.area_stack import AreaStack
from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.ui.common.docking.page_buttons import PageButtons
from easy_saga.ui.common.view_button_row import ViewButtonRow


class ViewSection(DockableArea):
    """View buttons over a stack of pages, one button per page, in the same order."""

    def __init__(self, area_key: str, view_keys: Sequence[str]) -> None:
        super().__init__(area_key, has_title_bar=False)
        self._view_keys = tuple(view_keys)
        self._pages: tuple[DockableArea, ...] = ()
        self.view_selector = ViewButtonRow(self._view_keys)
        self.view_selector.view_selected.connect(lambda view_key: self.show_tab(self._view_keys.index(view_key)))
        self.tab_pages = AreaStack()
        self.tab_pages.page_needed.connect(lambda page: self.show_tab(self._pages.index(page)))
        self.page_buttons = PageButtons(self, self._find_page_of)
        for view_button in self.view_selector.view_buttons.values():
            self.page_buttons.watch(view_button)

    def show_tab(self, tab_index: int) -> None:
        """Show the tab at that index (brought to the front when it is open elsewhere)."""
        self.tab_pages.setCurrentWidget(self._pages[tab_index])
        # A page open elsewhere is brought to the front: the page shown here does not change.
        self.view_selector.select_view(self._view_keys[self._pages.index(self.tab_pages.currentWidget())])

    def _show_pages(self, pages: Sequence[DockableArea], widgets_above: Sequence[QWidget] = ()) -> None:
        """Put the pages (one per view key, in order) in the stack and lay the section out: the buttons, the
        `widgets_above`, then the pages."""
        self._pages = tuple(pages)
        for page in self._pages:
            self.tab_pages.addWidget(page)
        section_layout = QVBoxLayout(self.area_body)
        section_layout.setContentsMargins(0, 0, 0, 0)
        section_layout.setSpacing(0)
        section_layout.addWidget(self.view_selector)
        for widget in widgets_above:
            section_layout.addWidget(widget)
        section_layout.addWidget(self.tab_pages, stretch=1)

    def _find_page_of(self, view_button: QWidget) -> DockableArea:
        return self._pages[list(self.view_selector.view_buttons.values()).index(view_button)]
