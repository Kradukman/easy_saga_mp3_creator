"""What the Script tab shows: the full script in one of its display modes, the Characters view or a list tab.

`ScriptViews` keeps the shown view and the display mode of the full script, moves to a line, and shows the
tools that belong to what is shown (navigator, editor and formatting toolbars, find bar).

Display modes of the full script: the editor (edit), the editor read-only without line types (read, Esc),
the original text colored by type, where the types are corrected (right-click ▸ Show original).
"""

import sys
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QPoint
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QApplication

from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.ui.common.navigation_element_drag import LIST_KEY_PREFIX
from easy_saga.core.episode.script.character_highlight import find_next_cue_line
from easy_saga.core.episode.script.editing.script_elements import build_script_elements
from easy_saga.core.episode.script.proposed_names import list_proposed_place_names
from easy_saga.ui.common.text_scrolling import scroll_cursor_to_top_third
from easy_saga.ui.episode.script.script_cursor_selection import ScriptCursorSelection
from easy_saga.ui.episode.script.script_view_selector import (
    CHARACTERS_VIEW,
    DIALOG_VIEW,
    SCENES_VIEW,
    SCRIPT_VIEW,
    list_view_occurrences,
)

if TYPE_CHECKING:
    from easy_saga.ui.episode.script.script_tab import ScriptTab

EDIT_MODE = "edit"
READ_MODE = "read"
ORIGINAL_MODE = "original"

# Shift+Cmd-click (Shift+Ctrl-click elsewhere) picks one cue line, to rename or re-assign only the picked lines.
_PICK_MODIFIER_TEXT = "⇧⌘" if sys.platform == "darwin" else "Shift+Ctrl"


class ScriptViews(QObject):
    """The shown view (`current_view_key`), the display mode of the full script (`display_mode`)."""

    def __init__(self, script_tab: "ScriptTab") -> None:
        super().__init__(script_tab)
        self._tab = script_tab
        self.current_view_key = SCRIPT_VIEW
        self.list_view_key = ""  # the list tab chosen last
        self.display_mode = EDIT_MODE
        self._list_search_texts: dict[str, str] = {}  # each list tab keeps its own search
        self._cursor_selection = ScriptCursorSelection(script_tab)

    # ----- Views ----------------------------------------------------------------

    def select_view(self, view_key: str) -> None:
        """Show the full script, the characters, or the list of one line type (VIEW_KEYS). A page open elsewhere is
        brought to the front: the view shown here does not change."""
        tab = self._tab
        previous_view_key = self.current_view_key
        self.current_view_key = view_key
        if view_key not in (SCRIPT_VIEW, CHARACTERS_VIEW):
            self._fill_list(view_key)
        page = self.find_page(view_key)
        if page is tab.text_area:
            page = tab.script_text_view if self.display_mode == ORIGINAL_MODE else tab.script_editor
        if not tab.view_pages.show_page(page):
            self.current_view_key = previous_view_key
        tab.view_selector.select_view(self.current_view_key)

    def find_page(self, view_key: str) -> DockableArea:
        """The page that shows a view (the lists share one)."""
        pages = {SCRIPT_VIEW: self._tab.text_area, CHARACTERS_VIEW: self._tab.character_overview}
        return pages.get(view_key, self._tab.occurrence_page)

    def show_page(self, page: DockableArea) -> None:
        """Show this page: the one shown until now was opened elsewhere."""
        if page is self._tab.occurrence_page:
            self.select_view(self.list_view_key or DIALOG_VIEW)
        else:
            self.select_view(CHARACTERS_VIEW if page is self._tab.character_overview else SCRIPT_VIEW)

    def undock_list(self, element_key: str, position: QPoint) -> None:
        """A list button dropped outside the app's windows: its page in a window there, with that list."""
        view_key = element_key.removeprefix(LIST_KEY_PREFIX)
        self.select_view(view_key)
        self.find_page(view_key).undock(position)

    def _fill_list(self, view_key: str) -> None:
        tab = self._tab
        self.list_view_key = view_key
        self.refresh_list()
        tab.list_search_field.setText(self._list_search_texts.get(view_key, ""))
        tab.list_search_field.setPlaceholderText(self._get_list_search_placeholder(view_key))

    def show_character(self, character_name: str) -> None:
        """The Characters view with this character selected."""
        self.select_view(CHARACTERS_VIEW)
        self._tab.character_overview.select_character_named(character_name)

    def refresh_list(self) -> None:
        """The shown list tab lists the current analysis."""
        is_list_away = self._tab.occurrence_page.is_away()
        if is_list_away and not self.list_view_key:
            self._fill_list(DIALOG_VIEW)  # opened elsewhere before any list was chosen
        elif is_list_away or self.current_view_key == self.list_view_key:
            self._tab.occurrence_table.set_occurrences(
                list_view_occurrences(self._tab.state.corrected_script, self.list_view_key)
            )

    def on_list_search_changed(self, search_text: str) -> None:
        """Keep the list's search text and filter the lines with it."""
        self._list_search_texts[self.list_view_key] = search_text
        self._tab.occurrence_table.set_filter_text(search_text)

    def focus_search(self) -> None:
        """Cmd+F: the find bar on the Script tab, the search field of the shown view elsewhere."""
        tab = self._tab
        focused_widget = QApplication.focusWidget()
        shown_page = tab.view_pages.currentWidget()
        # A page open elsewhere has the focus: it is the one searched.
        for page in (tab.text_area, tab.occurrence_page, tab.character_overview):
            if page.is_away() and focused_widget is not None and page.isAncestorOf(focused_widget):
                shown_page = page
        if shown_page is tab.occurrence_page:
            tab.list_search_field.setFocus()
            tab.list_search_field.selectAll()
        elif shown_page is tab.character_overview:
            tab.character_overview.focus_character_search()
        else:
            tab.find_bar.focus_search()

    def update_tools_visibility(self) -> None:
        """The navigator and the tools rows belong to the Script tab; the editor toolbars to the editor."""
        tab = self._tab
        shown_page = tab.view_pages.currentWidget()
        is_script_tab_shown = shown_page in (tab.script_editor, tab.script_text_view)
        shown_text = tab.text_area.pages.currentWidget()
        is_text_shown = is_script_tab_shown or tab.text_area.is_away()
        is_editor_shown = is_text_shown and shown_text is tab.script_editor
        tab.script_tools_row.setVisible(is_text_shown)
        tab.editor_toolbar.setVisible(is_editor_shown)
        is_editing = is_editor_shown and not tab.script_editor.isReadOnly()
        tab.format_row.setVisible(is_editing)
        tab.live_typing.setVisible(is_editing)  # hidden, it stops listening
        if not is_text_shown:
            tab.find_bar.hide()  # its search stays: Cmd+F on the Script tab brings it back
        tab.navigator.setVisible(is_script_tab_shown and tab.navigator_layout.is_shown())
        if is_text_shown:
            tab.find_bar.set_target(shown_text)  # the find bar searches the shown script

    # ----- Moving in the script ----------------------------------------------------

    def go_to_script_line(self, line_index: int, is_focus_moved: bool = True) -> None:
        """Show the full script, scrolled to this line, with the line selected (and focused unless asked)."""
        tab = self._tab
        self.select_view(SCRIPT_VIEW)
        self._cursor_selection.schedule()
        if self.display_mode != ORIGINAL_MODE:
            tab.script_editor.go_to_element(tab.state.get_line_lookup().line_to_element(line_index))
            if is_focus_moved:
                tab.script_editor.setFocus()
            return
        line_cursor = QTextCursor(tab.script_text_view.document().findBlockByNumber(line_index))
        line_cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
        tab.script_text_view.setTextCursor(line_cursor)
        tab.script_text_view.centerCursor()
        if is_focus_moved:
            tab.script_text_view.setFocus()

    def go_to_next_line_of_character(self, character_name: str) -> None:
        """A name clicked in the navigator: the character's next cue after the cursor (the first one at the end)."""
        corrected_script = self._tab.state.corrected_script
        if corrected_script is None:
            return
        next_line_index = find_next_cue_line(corrected_script, character_name, self.get_current_script_line())
        if next_line_index is not None:
            self.go_to_script_line(next_line_index, is_focus_moved=False)  # clicks can go on in the list
            scroll_cursor_to_top_third(self._tab.text_area.pages.currentWidget())  # its dialog shows below it

    def get_current_script_line(self) -> int:
        """The analysis line of the cursor, in the original text or in the editor."""
        if self.display_mode == ORIGINAL_MODE:
            return self._tab.script_text_view.textCursor().blockNumber()
        return self._tab.state.get_line_lookup().element_to_line(self._tab.script_editor.get_current_element_index())

    # ----- Display modes of the full script ---------------------------------------

    def on_edit_requested(self, line_index: int) -> None:
        """A click in the original text: edit the script, the cursor on the clicked line."""
        self.set_display_mode(EDIT_MODE, reload_editor=self._is_editor_reload_needed())
        self._tab.script_editor.go_to_element(self._tab.state.get_line_lookup().line_to_element(line_index))

    def on_editor_edit_requested(self) -> None:
        """A click in the read view: edit there (the editor already holds the text and the cursor)."""
        self.set_display_mode(EDIT_MODE, reload_editor=False)

    def on_read_requested(self) -> None:
        """Esc in the editor or the original text: the read view."""
        self.set_display_mode(
            READ_MODE, reload_editor=self.display_mode == ORIGINAL_MODE and self._is_editor_reload_needed()
        )

    def on_show_original_triggered(self, is_checked: bool) -> None:
        """Right-click ▸ Show original: the original text, or back to the read view."""
        if is_checked:
            self.set_display_mode(ORIGINAL_MODE, reload_editor=False)
        else:
            self.set_display_mode(READ_MODE, reload_editor=self._is_editor_reload_needed())

    def set_display_mode(self, display_mode: str, reload_editor: bool) -> None:
        """Show the editor (filled from the current analysis if asked), its read view, or the original text."""
        tab = self._tab
        self.display_mode = display_mode
        is_original_shown = display_mode == ORIGINAL_MODE
        self.update_edit_hint()
        if not is_original_shown and reload_editor and tab.state.corrected_script is not None:
            tab.script_editor.set_elements(build_script_elements(tab.state.corrected_script))
            tab.apply_character_highlight()
        self.refresh_proposed_names()
        if is_original_shown and tab.state.is_text_edited:
            tab.show_read_view_text()
            tab.apply_character_highlight()  # the new text lost the extra selections
        tab.script_editor.set_read_only_view(display_mode == READ_MODE)
        tab.editor_toolbar.set_type_choice_shown(display_mode == EDIT_MODE)
        tab.show_original_action.setChecked(is_original_shown)
        self.select_view(SCRIPT_VIEW)
        self.update_tools_visibility()  # the formatting toolbar is for editing only
        tab.text_area.pages.currentWidget().setFocus()

    def refresh_proposed_names(self) -> None:
        """Give the editor the names it proposes while typing (after an edit, new knowledge, a mode change)."""
        tab = self._tab
        place_names = list_proposed_place_names(tab.state.corrected_script, tab.project_knowledge)
        tab.script_editor.set_proposed_names(tab.list_proposed_character_names(), place_names)

    def update_edit_hint(self) -> None:
        """How to switch mode, now that no button does it."""
        if self.display_mode == EDIT_MODE:
            self._tab.edit_hint_label.setText(
                self.tr("Esc: read view · {0}-click a character name: pick that line").format(_PICK_MODIFIER_TEXT)
            )
        else:
            self._tab.edit_hint_label.setText(self.tr("Click the script to edit it"))

    def _is_editor_reload_needed(self) -> bool:
        """Back from the original text: the editor shows the analysis again, unless the user's typing is newer."""
        return not self._tab.state.is_text_edited or bool(self._tab.state.type_corrections)

    def _get_list_search_placeholder(self, view_key: str) -> str:
        if view_key == SCENES_VIEW:
            return self.tr("Search a scene")
        if view_key == DIALOG_VIEW:
            return self.tr("Search scene, character or text")
        return self.tr("Search")
