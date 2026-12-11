"""Script ▸ Characters' tree of the episode's characters and their setups (`CharacterSetupTreeModel`), with what
only Script does: a character's name edited in place, a character dragged onto another one to merge them
(`merge_dropped`), script lines dropped onto a character to give them to it (`lines_dropped`).
"""

from PySide6.QtCore import QMimeData, QModelIndex, Qt, Signal

from easy_saga.ui.common.character_setup_tree_model import NAME_COLUMN, CharacterSetupTreeModel
from easy_saga.ui.common.two_level_tree_model import ModelIndex
from easy_saga.ui.episode.script.script_line_drag import SCRIPT_LINES_MIME_TYPE, read_script_lines

_CHARACTER_NAME_MIME_TYPE = "application/x-easy-saga-episode-character"


class CharacterStatsTreeModel(CharacterSetupTreeModel):
    """The characters and their setups, renamed in place, merged or given lines by a drop.

    A character's name can be edited in place: the new name is only emitted (the owner renames the
    character everywhere, and the rows come back with the new analysis).
    """

    character_name_edited = Signal(str, str)  # old name, new name
    merge_dropped = Signal(str, str)  # (dragged name, name it was dropped on): the same character
    lines_dropped = Signal(list, str)  # (analysis line indexes, character): these lines are said by this character

    def flags(self, index: ModelIndex) -> Qt.ItemFlag:
        item_flags = super().flags(index)
        if index.isValid() and self.is_top_row(index):
            item_flags |= Qt.ItemFlag.ItemIsDragEnabled | Qt.ItemFlag.ItemIsDropEnabled
        if self._is_character_name_cell(index):
            item_flags |= Qt.ItemFlag.ItemIsEditable
        return item_flags

    # ----- Drag a character onto another one: merge them -----------------------

    def mimeTypes(self) -> list[str]:
        return [_CHARACTER_NAME_MIME_TYPE, SCRIPT_LINES_MIME_TYPE]

    def mimeData(self, indexes: list[QModelIndex]) -> QMimeData:
        mime_data = QMimeData()
        if indexes:
            mime_data.setData(_CHARACTER_NAME_MIME_TYPE, self.get_character_name_at(indexes[0]).encode("utf-8"))
        return mime_data

    def supportedDropActions(self) -> Qt.DropAction:
        return Qt.DropAction.MoveAction | Qt.DropAction.CopyAction  # list rows are dragged as a copy

    def canDropMimeData(
        self, mime_data: QMimeData, action: Qt.DropAction, row: int, column: int, parent: ModelIndex
    ) -> bool:
        """Only onto a character (not between rows, not onto a setup): another character, or script lines."""
        if not parent.isValid() or not self.is_top_row(parent):
            return False
        if mime_data.hasFormat(SCRIPT_LINES_MIME_TYPE):
            return True
        if not mime_data.hasFormat(_CHARACTER_NAME_MIME_TYPE):
            return False
        return _read_dragged_name(mime_data) != self.get_character_name(parent.row())

    def dropMimeData(
        self, mime_data: QMimeData, action: Qt.DropAction, row: int, column: int, parent: ModelIndex
    ) -> bool:
        if not self.canDropMimeData(mime_data, action, row, column, parent):
            return False
        target_name = self.get_character_name(parent.row())
        if mime_data.hasFormat(SCRIPT_LINES_MIME_TYPE):
            self.lines_dropped.emit(read_script_lines(mime_data), target_name)
        else:
            self.merge_dropped.emit(_read_dragged_name(mime_data), target_name)
        return False  # nothing to remove: the rename merges, then the rows come back with the new analysis

    def setData(self, index: ModelIndex, value: object, role: int = Qt.ItemDataRole.EditRole) -> bool:
        """A name typed in place: tell the new name (an unchanged or empty name does nothing)."""
        if role != Qt.ItemDataRole.EditRole or not self._is_character_name_cell(index):
            return False
        old_name = self.get_character_name(index.row())
        new_name = str(value).strip()
        if new_name and new_name != old_name:
            self.character_name_edited.emit(old_name, new_name)
        return True

    def data(self, index: ModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> object:
        if role == Qt.ItemDataRole.EditRole and self._is_character_name_cell(index):
            return self.get_character_name(index.row())
        return super().data(index, role)

    def _is_character_name_cell(self, index: ModelIndex) -> bool:
        return index.isValid() and self.is_top_row(index) and index.column() == NAME_COLUMN


def _read_dragged_name(mime_data: QMimeData) -> str:
    return bytes(mime_data.data(_CHARACTER_NAME_MIME_TYPE)).decode("utf-8")
