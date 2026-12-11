"""The Script feature's pages opened elsewhere (text, lists, Characters view): their buttons' menus and drags, and the
toolbars that follow the text."""

from typing import TYPE_CHECKING

from PySide6.QtCore import QObject

if TYPE_CHECKING:
    from easy_saga.ui.episode.script.script_tab import ScriptTab


class ScriptDocking(QObject):
    """The Script feature's pages opened elsewhere: their menus, drags and the toolbars that follow the text."""

    def __init__(self, script_tab: "ScriptTab") -> None:
        super().__init__(script_tab)
        self._tab = script_tab
        script_tab.view_pages.page_needed.connect(script_tab.views.show_page)
        script_tab.text_area.away_changed.connect(lambda _is_away: self._place_tools())
        script_tab.occurrence_page.away_changed.connect(lambda _is_away: script_tab.views.refresh_list())
        script_tab.view_selector.page_finder = script_tab.views.find_page
        script_tab.view_selector.button_drag.dropped_outside.connect(script_tab.views.undock_list)

    def _place_tools(self) -> None:
        """The toolbars are above the text: in the Script tab, or with the text when it is open elsewhere."""
        tab = self._tab
        if tab.text_area.is_away():
            tools_layout, first_index = tab.text_area.area_body.layout(), 0
        else:
            tools_layout, first_index = tab.script_page.layout(), 1  # below the view buttons
        tools_layout.insertWidget(first_index, tab.script_tools_row)
        tools_layout.insertWidget(first_index + 1, tab.format_row)
        tab.views.update_tools_visibility()
