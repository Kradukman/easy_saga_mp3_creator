"""Rename characters in the script of an episode: everywhere, or only on chosen cue lines (re-assign).

`CharacterRenaming` rewrites the cues through the editor, as if typed (autosaved; Cmd+Z in the editor undoes
it), so the analysis follows the usual edit path. The texts of what was rewritten (`renamed_line_texts`) let an
edited script's structure decisions follow the renamed lines.
"""

from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

from easy_saga.core.episode.script.character_identity import list_merged_variants
from easy_saga.core.episode.script.character_rename import match_case_style, rename_in_script
from easy_saga.core.episode.script.editing.script_elements import build_script_elements

if TYPE_CHECKING:
    from easy_saga.ui.episode.script.script_tab import ScriptTab


class CharacterRenaming(QObject):
    """Rename / re-assign in this episode; `characters_merged` tells the window (other episodes, project)."""

    characters_merged = Signal(str, str)  # merged name, kept name
    renamed_without_text_change = Signal()  # only the decisions changed: show them, save the episode

    def __init__(self, script_tab: "ScriptTab") -> None:
        super().__init__(script_tab)
        self._tab = script_tab
        self.renamed_line_texts: dict[int, str] = {}  # while rewriting an edited script (see `_rewrite_elements`)

    def rename_character(self, old_name: str, new_name: str, other_old_names: tuple[str, ...] = ()) -> None:
        """Rename a character in this episode: its cue lines are rewritten, the character decisions follow.

        The cues of the names that are the same character are rewritten too: the names merged into it in this
        episode, and `other_old_names` (the global character's other names, from the project).
        """
        state = self._tab.state
        old_names = (old_name, *list_merged_variants(state.character_decisions, old_name), *other_old_names)
        new_text_by_element_index, renamed_decisions = rename_in_script(
            self._tab.list_current_elements(), state.character_decisions, old_names, new_name
        )
        if not new_text_by_element_index and renamed_decisions == state.character_decisions:
            return
        state.set_corrections(state.type_corrections, renamed_decisions)
        self._tab.character_panel.rename_character(old_name, new_name)
        self._tab.character_overview.rename_character(old_name, new_name)
        if new_text_by_element_index:
            self._rewrite_elements(new_text_by_element_index)
        else:
            self.renamed_without_text_change.emit()

    def merge_characters(self, merged_name: str, kept_name: str) -> None:
        """ "Same character" in this episode: the merged name's cues become the kept name here at once,
        then in the other episodes and the project (through the window)."""
        self.rename_character(merged_name, kept_name)
        self.characters_merged.emit(merged_name, kept_name)

    def reassign_cue_lines(self, cue_line_indexes: list[int], new_name: str) -> None:
        """Give these cue lines to `new_name` (a new or existing character); the other lines do not change."""
        line_lookup = self._tab.state.get_line_lookup()
        cue_line_indexes = [line_index for line_index in cue_line_indexes if line_lookup.is_cue_line(line_index)]
        current_elements = self._tab.list_current_elements()
        self._rewrite_elements(
            {
                element_index: match_case_style(new_name, current_elements[element_index].text)
                for element_index in line_lookup.find_cue_element_indexes(cue_line_indexes)
            }
        )

    def on_speaker_edited(self, line_index: int, new_name: str) -> None:
        """A name typed in the Character cell of a list row: only that line's cue gets it."""
        cue_line_index = self._tab.state.get_line_lookup().find_cue_line_of(line_index)
        if cue_line_index is not None:
            self.reassign_cue_lines([cue_line_index], new_name)

    def get_focused_character_name(self) -> str:
        """The character the keyboard focus is on ("" if none), for the Rename character shortcut."""
        tab = self._tab
        line_lookup = tab.state.get_line_lookup()
        focused_widget = QApplication.focusWidget()
        if focused_widget is tab.character_panel.character_list:
            return tab.character_panel.get_current_character_name()
        if focused_widget is tab.character_overview.characters_tree:
            return tab.character_overview.get_current_character_name()
        for lines_table in (tab.occurrence_table, tab.character_overview.character_lines_table):
            if focused_widget is lines_table and lines_table.get_current_line_index() is not None:
                return line_lookup.get_first_speaker(lines_table.get_current_line_index())
        if focused_widget is tab.script_text_view:
            return line_lookup.get_first_speaker(tab.script_text_view.textCursor().blockNumber())
        if focused_widget is tab.script_editor:
            return line_lookup.get_first_speaker(tab.views.get_current_script_line())
        return ""

    def _rewrite_elements(self, new_text_by_element_index: dict[int, str]) -> None:
        """Rewrite these editor lines and analyze again, as if typed."""
        if not new_text_by_element_index:
            return
        script_editor = self._tab.script_editor
        if not self._tab.state.is_text_edited:  # the editor shows the analysis: make sure it is the current one
            script_editor.set_elements(build_script_elements(self._tab.state.corrected_script))
        else:  # edited scripts are followed by line text: the renamed lines are not "changed" lines
            self.renamed_line_texts = dict(new_text_by_element_index)
        script_editor.replace_element_texts(new_text_by_element_index)
        script_editor.flush_pending_change()
        self.renamed_line_texts = {}
