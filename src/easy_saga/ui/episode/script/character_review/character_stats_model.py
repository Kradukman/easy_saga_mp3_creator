"""An episode's characters as a two-level tree: each character, then its recording setups.

Columns: Character, Lines, Words, First scene. A character with recording setups (from the
project's Characters tab) has child rows: "(normal voice)" and one row per setup, with the
lines and words of that setup in this episode.
"""

from dataclasses import dataclass

from PySide6.QtCore import QModelIndex, Qt, Signal

from easy_saga.ui.common.two_level_tree_model import ModelIndex, TwoLevelTreeModel
from easy_saga.core.episode.script.script_overview import CharacterStats

COLUMN_COUNT = 4
NAME_COLUMN, LINES_COLUMN, WORDS_COLUMN, FIRST_SCENE_COLUMN = range(COLUMN_COUNT)


@dataclass(frozen=True)
class SetupRowStats:
    """One setup of a character in this episode ("" setup id for the normal voice)."""

    setup_id: str
    setup_name: str
    line_count: int
    word_count: int


class CharacterStatsTreeModel(TwoLevelTreeModel):
    """Rows of CharacterStats (name, lines, words, first scene), with setup child rows.

    A character's name can be edited in place: the new name is only emitted (the owner renames the
    character everywhere, and the rows come back with the new analysis).
    """

    character_name_edited = Signal(str, str)  # old name, new name

    def __init__(self) -> None:
        super().__init__()
        self._character_stats: list[CharacterStats] = []
        self._setup_rows_by_name: dict[str, list[SetupRowStats]] = {}
        self.normal_voice_title = ""

    def set_character_stats(
        self, character_stats: list[CharacterStats], setup_rows_by_name: dict[str, list[SetupRowStats]]
    ) -> None:
        """Replace all rows; `setup_rows_by_name` gives the setup rows of the characters that have setups."""
        self.beginResetModel()
        self._character_stats = character_stats
        self._setup_rows_by_name = setup_rows_by_name
        self.endResetModel()

    def get_character_name(self, row: int) -> str:
        """Return the character shown on a top-level row of this model."""
        return self._character_stats[row].name

    def get_character_name_at(self, index: ModelIndex) -> str:
        """The character of a character row or of one of its setup rows."""
        return self._character_stats[self.get_top_row(index)].name

    def get_setup_id_at(self, index: ModelIndex) -> str | None:
        """The setup id of a setup row ("" for the normal voice), None for a character row."""
        if not index.isValid() or self.is_top_row(index):
            return None
        return self._get_setup_rows(self.get_top_row(index))[index.row()].setup_id

    def count_top_rows(self) -> int:
        return len(self._character_stats)

    def count_child_rows(self, top_row: int) -> int:
        return len(self._get_setup_rows(top_row))

    def columnCount(self, parent: ModelIndex = QModelIndex()) -> int:
        return COLUMN_COUNT

    def flags(self, index: ModelIndex) -> Qt.ItemFlag:
        item_flags = super().flags(index)
        if self._is_character_name_cell(index):
            item_flags |= Qt.ItemFlag.ItemIsEditable
        return item_flags

    def setData(self, index: ModelIndex, value: object, role: int = Qt.ItemDataRole.EditRole) -> bool:
        """A name typed in place: tell the new name (an unchanged or empty name does nothing)."""
        if role != Qt.ItemDataRole.EditRole or not self._is_character_name_cell(index):
            return False
        old_name = self._character_stats[index.row()].name
        new_name = str(value).strip()
        if new_name and new_name != old_name:
            self.character_name_edited.emit(old_name, new_name)
        return True

    def data(self, index: ModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.EditRole and self._is_character_name_cell(index):
            return self._character_stats[index.row()].name
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if not self.is_top_row(index):
            setup_row = self._get_setup_rows(self.get_top_row(index))[index.row()]
            setup_name = setup_row.setup_name or self.normal_voice_title
            return (setup_name, setup_row.line_count, setup_row.word_count, "")[index.column()]
        character_stats = self._character_stats[index.row()]
        # Numbers stay int so that sorting is numeric (10 after 9).
        return (
            character_stats.name,
            character_stats.spoken_line_count,
            character_stats.word_count,
            character_stats.first_scene_title,
        )[index.column()]

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole):
        if orientation != Qt.Orientation.Horizontal or role != Qt.ItemDataRole.DisplayRole:
            return None
        return (self.tr("Character"), self.tr("Lines"), self.tr("Words"), self.tr("First scene"))[section]

    def _is_character_name_cell(self, index: ModelIndex) -> bool:
        return index.isValid() and self.is_top_row(index) and index.column() == NAME_COLUMN

    def _get_setup_rows(self, character_row: int) -> list[SetupRowStats]:
        return self._setup_rows_by_name.get(self._character_stats[character_row].name, [])
