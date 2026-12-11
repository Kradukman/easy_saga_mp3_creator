"""What the project tree shows and where (tree, tab, hidden): the one place where the navigation layout changes.

`NavigationLayoutController` keeps the layout (saved in QSettings), gives it to the tree, the episode pages and
the Customize tree dialog, and adds "Move to tree / Hide / Customize tree…" to the tabs' and list buttons' menus.
"""

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QMenu, QWidget

from easy_saga.ui.common.navigation_element_drag import build_list_key, build_section_key
from easy_saga.ui.common.window_display import show_in_front
from easy_saga.ui.episode.episode_pages import EpisodePages
from easy_saga.ui.navigation.navigation_layout import (
    EPISODE_LEVEL,
    SCRIPT_LEVEL,
    NavigationLayout,
    Placement,
    get_list_view_key,
    get_navigation_element,
    get_section,
    load_navigation_layout,
    save_navigation_layout,
)
from easy_saga.ui.navigation.navigation_layout_dialog import NavigationLayoutDialog
from easy_saga.ui.navigation.navigation_sidebar import NavigationSidebar


class NavigationLayoutController(QObject):
    """The current `layout`; `layout_changed` once the tree and the pages follow a new one."""

    layout_changed = Signal()

    def __init__(self, parent_widget: QWidget, sidebar: NavigationSidebar, episode_pages: EpisodePages) -> None:
        super().__init__(parent_widget)
        self._sidebar = sidebar
        self._episode_pages = episode_pages
        self.layout = load_navigation_layout()
        self.layout_dialog = NavigationLayoutDialog(parent_widget)
        self.layout_dialog.layout_chosen.connect(self.apply_layout)
        sidebar.layout_change_requested.connect(self.apply_layout)
        sidebar.customize_requested.connect(self.show_layout_dialog)
        episode_pages.element_dropped_as_tab.connect(lambda element_key: self.move_element(element_key, Placement.TAB))
        episode_pages.set_menu_extenders(self._extend_section_tab_menu, self._extend_list_button_menu)
        self._give_layout_to_pages()

    def apply_layout(self, layout: NavigationLayout) -> None:
        """Use and remember a new tree layout."""
        if layout == self.layout:
            return
        self.layout = layout
        save_navigation_layout(layout)
        self._give_layout_to_pages()
        self.layout_changed.emit()

    def move_element(self, element_key: str, placement: Placement) -> None:
        """Move the element to that placement."""
        self.apply_layout(self.layout.with_placement(element_key, placement))

    def show_layout_dialog(self) -> None:
        """View ▸ Customize tree…: non-modal, changes apply at once."""
        self.layout_dialog.set_layout(self.layout)
        show_in_front(self.layout_dialog)

    def _give_layout_to_pages(self) -> None:
        tab_sections = [get_section(key) for key in self.layout.list_keys_in(Placement.TAB, EPISODE_LEVEL)]
        shown_list_views = [get_list_view_key(key) for key in self.layout.list_keys_in(Placement.TAB, SCRIPT_LEVEL)]
        self._episode_pages.set_tab_choices(tab_sections, shown_list_views)
        self._sidebar.set_layout(self.layout)
        self.layout_dialog.set_layout(self.layout)

    def _extend_section_tab_menu(self, tab_menu: QMenu, section: str) -> None:
        """Right-click on Script / Rushes / Montage tab: move it to the tree, or hide it."""
        self._add_move_actions(tab_menu, build_section_key(section))

    def _extend_list_button_menu(self, button_menu: QMenu, view_key: str) -> None:
        """Right-click on a Script list button (Dialog, To check…): move it to the tree, or hide it."""
        self._add_move_actions(button_menu, build_list_key(view_key))

    def _add_move_actions(self, menu: QMenu, element_key: str) -> None:
        menu.addAction(self.tr("Move to tree"), lambda: self.move_element(element_key, Placement.TREE))
        if Placement.HIDDEN in get_navigation_element(element_key).allowed:
            menu.addAction(self.tr("Hide"), lambda: self.move_element(element_key, Placement.HIDDEN))
        menu.addSeparator()
        menu.addAction(self.tr("Customize tree…"), self.show_layout_dialog)
