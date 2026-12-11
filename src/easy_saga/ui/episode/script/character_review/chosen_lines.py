"""The lines of a character and the dialogs chosen in the episode: the rows selected choose them, and show them."""

from PySide6.QtCore import QObject

from easy_saga.ui.common.episode_selection import EpisodeSelection, SelectionFocus
from easy_saga.ui.episode.script.script_occurrence_table import ScriptOccurrenceTable


class ChosenLines(QObject):
    """The lines table and the episode's chosen dialogs, kept in step both ways."""

    def __init__(self, lines_table: ScriptOccurrenceTable, selection: EpisodeSelection) -> None:
        super().__init__(lines_table)
        self._lines_table = lines_table
        self._selection = selection
        self._is_showing = False  # rows selected to show the selection: not a choice of the user
        lines_table.lines_selected.connect(self._on_lines_selected)
        selection.dialogs_changed.connect(lambda _dialogs: self.show())

    def show(self) -> None:
        """The lines of the chosen dialogs selected, unless the user's rows already are of these dialogs."""
        character_name = self._selection.character_name
        dialogs = tuple(line for line in self._selection.dialogs if character_name in line.speakers)
        if self._selection.find_dialogs_at(self._lines_table.get_selected_line_indexes()) == dialogs:
            return
        self._is_showing = True
        self._lines_table.select_first_rows([range(line.line_index, line.last_line_index + 1) for line in dialogs])
        self._is_showing = False

    def _on_lines_selected(self, line_indexes: list[int]) -> None:
        if not self._is_showing:
            dialogs = self._selection.find_dialogs_at(line_indexes)
            self._selection.choose_dialogs(dialogs, SelectionFocus.CHARACTER)
