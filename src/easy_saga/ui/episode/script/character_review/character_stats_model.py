"""An episode's characters as a two-level tree: each character, then its recording setups.

Columns: Character, Lines, Words, First chapter. A character with recording setups (from the
project's Characters tab) has child rows: "(normal voice)" and one row per setup, with the
lines and words of that setup in this episode.
"""

from dataclasses import dataclass

from PySide6.QtCore import QAbstractItemModel, QModelIndex, QPersistentModelIndex, Qt

from easy_saga.core.script_analysis.script_overview import CharacterStats

COLUMN_COUNT = 4
NAME_COLUMN, LINES_COLUMN, WORDS_COLUMN, FIRST_CHAPTER_COLUMN = range(COLUMN_COUNT)
# internalId of a character row; a setup row stores its character's row + 1.
_CHARACTER_ROW_INTERNAL_ID = 0
_ModelIndex = QModelIndex | QPersistentModelIndex


@dataclass(frozen=True)
class SetupRowStats:
    """One setup of a character in this episode ("" setup id for the normal voice)."""

    setup_id: str
    setup_name: str
    line_count: int
    word_count: int


class CharacterStatsTreeModel(QAbstractItemModel):
    """Rows of CharacterStats (name, lines, words, first chapter), with setup child rows."""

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

    def get_character_name_at(self, index: _ModelIndex) -> str:
        """The character of a character row or of one of its setup rows."""
        return self._character_stats[self._get_character_row(index)].name

    def get_setup_id_at(self, index: _ModelIndex) -> str | None:
        """The setup id of a setup row ("" for the normal voice), None for a character row."""
        if not index.isValid() or index.internalId() == _CHARACTER_ROW_INTERNAL_ID:
            return None
        return self._get_setup_rows(self._get_character_row(index))[index.row()].setup_id

    def index(self, row: int, column: int, parent: _ModelIndex = QModelIndex()) -> QModelIndex:
        if not self.hasIndex(row, column, parent):
            return QModelIndex()
        if not parent.isValid():
            return self.createIndex(row, column, _CHARACTER_ROW_INTERNAL_ID)
        return self.createIndex(row, column, parent.row() + 1)

    def parent(self, index: _ModelIndex = QModelIndex()) -> QModelIndex:
        if not index.isValid() or index.internalId() == _CHARACTER_ROW_INTERNAL_ID:
            return QModelIndex()
        return self.createIndex(index.internalId() - 1, 0, _CHARACTER_ROW_INTERNAL_ID)

    def rowCount(self, parent: _ModelIndex = QModelIndex()) -> int:
        if not parent.isValid():
            return len(self._character_stats)
        if parent.internalId() != _CHARACTER_ROW_INTERNAL_ID:
            return 0  # setup rows have no children
        return len(self._get_setup_rows(parent.row()))

    def columnCount(self, parent: _ModelIndex = QModelIndex()) -> int:
        return COLUMN_COUNT

    def data(self, index: _ModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if index.internalId() != _CHARACTER_ROW_INTERNAL_ID:
            setup_row = self._get_setup_rows(self._get_character_row(index))[index.row()]
            setup_name = setup_row.setup_name or self.normal_voice_title
            return (setup_name, setup_row.line_count, setup_row.word_count, "")[index.column()]
        character_stats = self._character_stats[index.row()]
        # Numbers stay int so that sorting is numeric (10 after 9).
        return (
            character_stats.name,
            character_stats.spoken_line_count,
            character_stats.word_count,
            character_stats.first_chapter_title,
        )[index.column()]

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole):
        if orientation != Qt.Orientation.Horizontal or role != Qt.ItemDataRole.DisplayRole:
            return None
        return (self.tr("Character"), self.tr("Lines"), self.tr("Words"), self.tr("First chapter"))[section]

    def _get_character_row(self, index: _ModelIndex) -> int:
        if index.internalId() == _CHARACTER_ROW_INTERNAL_ID:
            return index.row()
        return index.internalId() - 1

    def _get_setup_rows(self, character_row: int) -> list[SetupRowStats]:
        return self._setup_rows_by_name.get(self._character_stats[character_row].name, [])
