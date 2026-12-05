"""What the right-click menus of the Script tab add: spelling, character actions, structure actions, export of scenes,
Go to the dialog in Reaper (`playhead_follow.py`).

`ScriptContextMenus` fills the menus of the original text (a line of the analysis), of the editor (an element,
taken back to its analysis line) and of the list tabs' rows.
"""

from typing import TYPE_CHECKING

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QMenu

from easy_saga.core.episode.script.script_overview import list_scenes
from easy_saga.ui.episode.script.script_structure_menu import add_structure_actions
from easy_saga.ui.episode.script.script_view_selector import SCENES_VIEW

if TYPE_CHECKING:
    from easy_saga.ui.episode.script.script_tab import ScriptTab


class ScriptContextMenus(QObject):
    """The menu extenders given to the editor, the original text and the list tables."""

    def __init__(self, script_tab: "ScriptTab") -> None:
        super().__init__(script_tab)
        self._tab = script_tab

    def add_actions_at_line(self, context_menu: QMenu, line_index: int, position_in_line: int) -> None:
        """Right-click in the original text: character and structure actions of the line."""
        state = self._tab.state
        self._tab.character_actions.add_actions_at_line(context_menu, line_index)
        add_structure_actions(
            context_menu,
            state.structure,
            state.structure_decisions,
            state.corrected_script.loaded_script.lines,
            line_index,
            position_in_line,
            self._tab.corrections.change_structure,
        )
        self._tab.playhead_follow.add_go_to_dialog_action(context_menu, line_index)

    def add_actions_at_element(self, context_menu: QMenu, element_index: int, position_in_element: int) -> None:
        """Right-click in the editor: the spelling fixes, then the same actions, on the analysis line of the element."""
        self._tab.flush_pending_edits()
        self._tab.spelling.add_actions(context_menu, element_index, position_in_element)
        line_position = self._tab.state.get_line_lookup().element_to_line_position(element_index, position_in_element)
        if line_position is not None:
            self.add_actions_at_line(context_menu, *line_position)

    def add_list_row_actions(self, context_menu: QMenu, line_indexes: list[int]) -> None:
        """Right-click on rows of a list tab: export the scenes (Scenes tab), the characters' actions."""
        if self._tab.views.list_view_key == SCENES_VIEW:
            scene_line_indexes = [scene.line_index for scene in list_scenes(self._tab.state.corrected_script)]
            scene_numbers = [
                scene_line_indexes.index(line_index) for line_index in line_indexes if line_index in scene_line_indexes
            ]
            if scene_numbers:
                context_menu.addAction(
                    self.tr("Export these scenes…"), lambda: self._tab.export_actions.export_scenes(scene_numbers)
                )
        self._tab.character_actions.add_actions_for_rows(context_menu, line_indexes)
        if line_indexes:
            self._tab.playhead_follow.add_go_to_dialog_action(context_menu, line_indexes[0])
