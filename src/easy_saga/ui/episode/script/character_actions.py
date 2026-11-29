"""The character actions of the right-click menus of the Script tab: rename, merge, re-assign, export the lines.

`CharacterActions` chooses the cue lines an action is about (the picked lines, the cue lines of a selection
over several lines, this cue, or the speeches of list rows) and adds the actions (`character_rename_menu.py`).
The tab does the renaming (`reassign_cue_lines`, `character_rename_requested`).
"""

from collections.abc import Callable

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QInputDialog, QMenu, QWidget

from easy_saga.core.episode.script.script_line_lookup import ScriptLineLookup
from easy_saga.ui.episode.script.character_rename_menu import add_character_rename_actions
from easy_saga.ui.episode.script.editor.editor_document import get_element_index
from easy_saga.ui.episode.script.editor.script_editor import ScriptEditor
from easy_saga.ui.episode.script.script_picks import ScriptPicks
from easy_saga.ui.episode.script.script_text_view import ScriptTextView


class CharacterActions(QObject):
    """Adds the character actions to a menu; its signals ask the tab to rename, re-assign or export."""

    rename_requested = Signal(str)  # rename this character everywhere
    reassign_requested = Signal(list, str)  # (cue line indexes, name): these lines only
    export_requested = Signal(str)  # export the lines of this character
    merge_requested = Signal(str, str)  # (merged name, kept name): "X is the same character as ▸"

    def __init__(
        self,
        parent_widget: QWidget,
        get_line_lookup: Callable[[], ScriptLineLookup],
        picks: ScriptPicks,
        script_views: tuple[ScriptEditor, ScriptTextView],
        get_shown_page: Callable[[], QWidget],
        list_proposed_names: Callable[[], tuple[str, ...]],
    ) -> None:
        super().__init__(parent_widget)
        self._parent_widget = parent_widget
        self._get_line_lookup = get_line_lookup
        self._picks = picks
        self._script_editor, self._script_text_view = script_views
        self._get_shown_page = get_shown_page
        self._list_proposed_names = list_proposed_names

    def add_actions_at_line(self, context_menu: QMenu, line_index: int) -> None:
        """Right-click in the script: rename the line's characters; re-assign the picked lines, else the cue lines of
        a selection over several lines, else this cue."""
        line_lookup = self._get_line_lookup()
        selected_cue_lines = self._list_selected_cue_lines()
        if self._picks.list_line_indexes():
            cue_line_indexes = self._picks.list_line_indexes()
        elif selected_cue_lines:
            cue_line_indexes = selected_cue_lines
        else:
            cue_line_indexes = [line_index] if line_lookup.is_cue_line(line_index) else []
        self._add_actions(context_menu, line_lookup.list_speakers([line_index]), cue_line_indexes)

    def add_actions_for_rows(self, context_menu: QMenu, line_indexes: list[int]) -> None:
        """Right-click on rows of a list (Dialog tab, a character's lines): the cue lines of their speeches."""
        line_lookup = self._get_line_lookup()
        cue_line_indexes = self._list_cue_lines_of_rows(line_indexes)
        self._add_actions(context_menu, line_lookup.list_speakers(line_indexes), cue_line_indexes)

    def reassign_rows(self, line_indexes: list[int], new_name: str) -> None:
        """Rows dragged onto a character: their speeches are said by that character (like Re-assign to ▸)."""
        cue_line_indexes = self._list_cue_lines_of_rows(line_indexes)
        if cue_line_indexes:
            self.reassign_requested.emit(cue_line_indexes, new_name)

    def list_proposed_names(self) -> list[str]:
        """The names "Re-assign to" offers (the episode's, then the other episodes')."""
        return list(self._list_proposed_names())

    def reassign_rows_or_ask(self, line_indexes: list[int], new_name: str | None) -> None:
        """A list's Character cell: these rows' speeches go to `new_name`; None (New character…): the name is asked."""
        if new_name is not None:
            self.reassign_rows(line_indexes, new_name)
            return
        cue_line_indexes = self._list_cue_lines_of_rows(line_indexes)
        if cue_line_indexes:
            self._ask_cue_lines_name(cue_line_indexes)

    def _list_cue_lines_of_rows(self, line_indexes: list[int]) -> list[int]:
        line_lookup = self._get_line_lookup()
        return sorted(
            {
                cue_line
                for line_index in line_indexes
                if (cue_line := line_lookup.find_cue_line_of(line_index)) is not None
            }
        )

    def _add_actions(self, context_menu: QMenu, speaker_names: list[str], cue_line_indexes: list[int]) -> None:
        add_character_rename_actions(
            context_menu,
            speaker_names,
            len(cue_line_indexes),
            self._list_proposed_names(),
            self.rename_requested.emit,
            lambda: self._ask_cue_lines_name(cue_line_indexes),
            lambda new_name: self.reassign_requested.emit(cue_line_indexes, new_name),
            self.export_requested.emit,
            self.merge_requested.emit,
        )

    def _list_selected_cue_lines(self) -> list[int]:
        """The cue lines inside a text selection over several lines of the shown script ([] otherwise)."""
        shown_page = self._get_shown_page()
        if shown_page not in (self._script_editor, self._script_text_view):
            return []
        text_cursor = shown_page.textCursor()
        document = shown_page.document()
        first_block = document.findBlock(text_cursor.selectionStart())
        last_block = document.findBlock(text_cursor.selectionEnd())
        if first_block == last_block:
            return []
        line_lookup = self._get_line_lookup()
        if shown_page is self._script_text_view:
            selected_lines = range(first_block.blockNumber(), last_block.blockNumber() + 1)
        else:  # editor blocks are elements (empty blocks are none): back to the analysis lines
            first_element = get_element_index(first_block)
            last_element = get_element_index(last_block)
            selected_lines = {line_lookup.element_to_line(index) for index in range(first_element, last_element + 1)}
        return sorted(line_index for line_index in selected_lines if line_lookup.is_cue_line(line_index))

    def _ask_cue_lines_name(self, cue_line_indexes: list[int]) -> None:
        """Re-assign to ▸ New character…: the name typed goes to these cue lines only."""
        new_name, is_accepted = QInputDialog.getText(
            self._parent_widget,
            self.tr("New character"),
            self.tr("Name of the new character for these {0} lines:").format(len(cue_line_indexes)),
        )
        if is_accepted and new_name.strip():
            self.reassign_requested.emit(cue_line_indexes, new_name.strip())
