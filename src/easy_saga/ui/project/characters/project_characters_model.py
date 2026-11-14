"""The saga's characters as a two-level tree: each character, then its recording setups.

Columns: Name, Description, Episodes, Lines, Actor. A character with setups has child rows:
"(normal voice)" and one row per setup, with their line counts; a setup is renamed in place.
Name and description of a character are edited in place, and dragging a character onto
another one asks to merge them. The actor of a character is chosen in place too.
"""

from PySide6.QtCore import QAbstractItemModel, QMimeData, QModelIndex, QPersistentModelIndex, Qt, Signal

from easy_saga.core.project.project_characters import CharacterAppearance
from easy_saga.core.project.project_model import Actor, ProjectCharacter, RecordingSetup

NAME_COLUMN, DESCRIPTION_COLUMN, EPISODES_COLUMN, LINES_COLUMN, ACTOR_COLUMN = range(5)
EDITABLE_COLUMNS = (NAME_COLUMN, DESCRIPTION_COLUMN)
# Id of the "normal voice" child row (lines of no setup).
NORMAL_VOICE_SETUP_ID = ""
_CHARACTER_ID_MIME_TYPE = "application/x-easy-saga-character-id"
# internalId of a character row; a setup row stores its character's row + 1.
_CHARACTER_ROW_INTERNAL_ID = 0
_ModelIndex = QModelIndex | QPersistentModelIndex


class ProjectCharactersModel(QAbstractItemModel):
    """Characters (top rows) and their setups (child rows)."""

    character_edited = Signal(str, str, str)  # character id, name, description
    setup_renamed = Signal(str, str, str)  # character id, setup id, new name
    merge_dropped = Signal(str, str)  # kept character id, dropped character id
    actor_assigned = Signal(str, str)  # character id, actor id ("" uncasts)

    def __init__(self) -> None:
        super().__init__()
        self._characters: tuple[ProjectCharacter, ...] = ()
        self._appearances_by_id: dict[str, list[CharacterAppearance]] = {}
        self._setup_line_counts_by_id: dict[str, dict[str, int]] = {}
        self._actors: tuple[Actor, ...] = ()
        self.header_titles: list[str] = ["", "", "", "", ""]
        self.normal_voice_title = ""

    def set_characters(
        self,
        characters: tuple[ProjectCharacter, ...],
        appearances_by_id: dict[str, list[CharacterAppearance]],
        setup_line_counts_by_id: dict[str, dict[str, int]],
        actors: tuple[Actor, ...] = (),
    ) -> None:
        """Show these characters; `setup_line_counts_by_id` gives the lines per setup of characters with setups."""
        self.beginResetModel()
        self._characters = characters
        self._appearances_by_id = appearances_by_id
        self._setup_line_counts_by_id = setup_line_counts_by_id
        self._actors = actors
        self.endResetModel()

    def get_actors(self) -> tuple[Actor, ...]:
        """The project's actors (offered when choosing a character's actor)."""
        return self._actors

    # ----- Reading the rows ---------------------------------------------------

    def get_character(self, row: int) -> ProjectCharacter:
        return self._characters[row]

    def get_appearances(self, row: int) -> list[CharacterAppearance]:
        return self._appearances_by_id.get(self._characters[row].character_id, [])

    def get_character_at(self, index: _ModelIndex) -> ProjectCharacter:
        """The character of a character row or of one of its setup rows."""
        return self._characters[self._get_character_row(index)]

    def get_setup_id_at(self, index: _ModelIndex) -> str | None:
        """The setup id of a setup row ("" for the normal voice), None for a character row."""
        if not index.isValid() or index.internalId() == _CHARACTER_ROW_INTERNAL_ID:
            return None
        return self._list_setup_rows(self.get_character_at(index))[index.row()][0]

    def find_character_row(self, character_id: str) -> int | None:
        for row, character in enumerate(self._characters):
            if character.character_id == character_id:
                return row
        return None

    # ----- Tree structure -----------------------------------------------------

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
            return len(self._characters)
        if parent.internalId() != _CHARACTER_ROW_INTERNAL_ID:
            return 0  # setup rows have no children
        return len(self._list_setup_rows(self._characters[parent.row()]))

    def columnCount(self, parent: _ModelIndex = QModelIndex()) -> int:
        return len(self.header_titles)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.header_titles[section]
        return None

    # ----- Cells --------------------------------------------------------------

    def data(self, index: _ModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if role not in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole, Qt.ItemDataRole.ToolTipRole):
            return None
        if index.internalId() != _CHARACTER_ROW_INTERNAL_ID:
            return self._get_setup_cell(index, role)
        character = self._characters[index.row()]
        appearances = self.get_appearances(index.row())
        if index.column() == NAME_COLUMN:
            return character.name
        if index.column() == DESCRIPTION_COLUMN:
            return character.description
        if index.column() == EPISODES_COLUMN:
            return " · ".join(f"{appearance.episode_title} ({appearance.spoken_line_count})" for appearance in appearances)
        if index.column() == ACTOR_COLUMN:
            if role == Qt.ItemDataRole.EditRole:
                return character.actor_id
            actor_names_by_id = {actor.actor_id: actor.name for actor in self._actors}
            return actor_names_by_id.get(character.actor_id, "")
        if role == Qt.ItemDataRole.ToolTipRole:
            return None
        return sum(appearance.spoken_line_count for appearance in appearances)

    def setData(self, index: _ModelIndex, value: object, role: int = Qt.ItemDataRole.EditRole) -> bool:
        """A character's name, description or actor, or a setup's name, edited in place: the project applies it."""
        if role != Qt.ItemDataRole.EditRole:
            return False
        if index.column() == ACTOR_COLUMN and self.get_setup_id_at(index) is None:
            self.actor_assigned.emit(self.get_character_at(index).character_id, str(value or ""))
            return True
        if index.column() not in EDITABLE_COLUMNS:
            return False
        character = self.get_character_at(index)
        setup_id = self.get_setup_id_at(index)
        if setup_id:
            if not str(value).strip():
                return False
            self.setup_renamed.emit(character.character_id, setup_id, str(value).strip())
            return True
        new_name = str(value).strip() if index.column() == NAME_COLUMN else character.name
        new_description = str(value) if index.column() == DESCRIPTION_COLUMN else character.description
        if not new_name:
            return False
        self.character_edited.emit(character.character_id, new_name, new_description)
        return True

    def flags(self, index: _ModelIndex) -> Qt.ItemFlag:
        item_flags = super().flags(index)
        if not index.isValid():
            return item_flags
        if index.internalId() != _CHARACTER_ROW_INTERNAL_ID:
            is_named_setup = bool(self.get_setup_id_at(index)) and index.column() == NAME_COLUMN
            return item_flags | Qt.ItemFlag.ItemIsEditable if is_named_setup else item_flags
        item_flags |= Qt.ItemFlag.ItemIsDragEnabled | Qt.ItemFlag.ItemIsDropEnabled
        if index.column() in (*EDITABLE_COLUMNS, ACTOR_COLUMN):
            item_flags |= Qt.ItemFlag.ItemIsEditable
        return item_flags

    # ----- Drag a character onto another one: merge them -----------------------

    def mimeTypes(self) -> list[str]:
        return [_CHARACTER_ID_MIME_TYPE]

    def mimeData(self, indexes: list[QModelIndex]) -> QMimeData:
        mime_data = QMimeData()
        if indexes:
            mime_data.setData(_CHARACTER_ID_MIME_TYPE, self.get_character_at(indexes[0]).character_id.encode("utf-8"))
        return mime_data

    def supportedDropActions(self) -> Qt.DropAction:
        return Qt.DropAction.MoveAction

    def canDropMimeData(self, mime_data: QMimeData, action: Qt.DropAction, row: int, column: int, parent: _ModelIndex) -> bool:
        """Only onto another character (not between rows, not onto a setup)."""
        is_character_row = parent.isValid() and parent.internalId() == _CHARACTER_ROW_INTERNAL_ID
        if not is_character_row or not mime_data.hasFormat(_CHARACTER_ID_MIME_TYPE):
            return False
        dragged_id = bytes(mime_data.data(_CHARACTER_ID_MIME_TYPE)).decode("utf-8")
        return dragged_id != self._characters[parent.row()].character_id

    def dropMimeData(self, mime_data: QMimeData, action: Qt.DropAction, row: int, column: int, parent: _ModelIndex) -> bool:
        if not self.canDropMimeData(mime_data, action, row, column, parent):
            return False
        dragged_id = bytes(mime_data.data(_CHARACTER_ID_MIME_TYPE)).decode("utf-8")
        self.merge_dropped.emit(self._characters[parent.row()].character_id, dragged_id)
        return False  # nothing to remove: the project merges, then the tree is refreshed

    # ----- Helpers ------------------------------------------------------------

    def _get_character_row(self, index: _ModelIndex) -> int:
        if index.internalId() == _CHARACTER_ROW_INTERNAL_ID:
            return index.row()
        return index.internalId() - 1

    def _list_setup_rows(self, character: ProjectCharacter) -> list[tuple[str, RecordingSetup | None]]:
        """(setup id, setup) of the child rows: the normal voice, then each setup; none without setups."""
        if not character.recording_setups:
            return []
        return [(NORMAL_VOICE_SETUP_ID, None)] + [(setup.setup_id, setup) for setup in character.recording_setups]

    def _get_setup_cell(self, index: _ModelIndex, role: int):
        character = self.get_character_at(index)
        setup_id, setup = self._list_setup_rows(character)[index.row()]
        if index.column() == NAME_COLUMN:
            return setup.name if setup is not None else self.normal_voice_title
        if index.column() == LINES_COLUMN and role != Qt.ItemDataRole.ToolTipRole:
            return self._setup_line_counts_by_id.get(character.character_id, {}).get(setup_id, 0)
        return None
