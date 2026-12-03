"""The Montage feature of an episode: its tabs, Before (the rough montage generated before the editing) and Ongoing
(the work on a Reaper project being edited), as view buttons over the pages, like the Rushes feature."""

from collections.abc import Callable

from PySide6.QtWidgets import QVBoxLayout, QWidget

from easy_saga.ui.common.docking.area_stack import AreaStack
from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.ui.common.docking.page_buttons import PageButtons
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.view_button_row import ViewButtonRow
from easy_saga.ui.episode.montage.montage_tab import MontageInputs, MontageTab
from easy_saga.ui.episode.montage.ongoing_montage_tab import OngoingMontageTab

BEFORE_VIEW, ONGOING_VIEW = "before", "ongoing"
BEFORE_TAB_INDEX, ONGOING_TAB_INDEX = range(2)
_VIEW_KEYS = (BEFORE_VIEW, ONGOING_VIEW)


class MontageSection(DockableArea):
    """The view buttons over the Before and Ongoing tabs; Before is shown first."""

    def __init__(self, read_montage_inputs: Callable[[], MontageInputs]) -> None:
        super().__init__("montage", has_title_bar=False)
        self.before_tab = MontageTab(read_montage_inputs)
        self.ongoing_tab = OngoingMontageTab(read_montage_inputs)
        self._pages = (self.before_tab, self.ongoing_tab)
        self.view_selector = ViewButtonRow(_VIEW_KEYS)
        self.view_selector.view_selected.connect(lambda view_key: self.show_tab(_VIEW_KEYS.index(view_key)))
        self.tab_pages = AreaStack()
        for page in self._pages:
            self.tab_pages.addWidget(page)
        self.tab_pages.page_needed.connect(lambda page: self.show_tab(self._pages.index(page)))
        self.page_buttons = PageButtons(self, self._find_page_of)
        for view_button in self.view_selector.view_buttons.values():
            self.page_buttons.watch(view_button)
        section_layout = QVBoxLayout(self.area_body)
        section_layout.setContentsMargins(0, 0, 0, 0)
        section_layout.setSpacing(0)
        section_layout.addWidget(self.view_selector)
        section_layout.addWidget(self.tab_pages, stretch=1)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def show_tab(self, tab_index: int) -> None:
        self.tab_pages.setCurrentWidget(self._pages[tab_index])
        # A page open elsewhere is brought to the front: the page shown here does not change.
        self.view_selector.select_view(_VIEW_KEYS[self._pages.index(self.tab_pages.currentWidget())])

    def retranslate(self) -> None:
        self.view_selector.view_buttons[BEFORE_VIEW].setText(self.tr("Before"))
        self.view_selector.view_buttons[ONGOING_VIEW].setText(self.tr("Ongoing"))

    def _find_page_of(self, view_button: QWidget) -> DockableArea:
        return self._pages[list(self.view_selector.view_buttons.values()).index(view_button)]
