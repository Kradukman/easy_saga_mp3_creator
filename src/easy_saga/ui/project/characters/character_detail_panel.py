"""Detail of the selected character in the Characters tab: setups to review and all their lines.

The lines of every episode are listed (episode, setup, markers, line); selecting a setup
in the tree shows only its lines. Double-click a line to open its episode on it.
"""

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QPersistentModelIndex, Qt, Signal
from PySide6.QtWidgets import QAbstractItemView, QLabel, QTableView, QVBoxLayout, QWidget

from easy_saga.ui.common.theme import style_state
from easy_saga.ui.common.theme import spacing
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.tables.table_behavior import attach_table_behavior
from easy_saga.core.project.project_model import ProjectCharacter
from easy_saga.core.project.recording_setups import CharacterLine, SetupSuggestion
from easy_saga.ui.common.collapsible_section import CollapsibleSection
from easy_saga.ui.common.recording_setup_panel import RecordingSetupPanel

_EPISODE_COLUMN, _SETUP_COLUMN, _MARKERS_COLUMN, _LINE_COLUMN = range(4)
_EPISODE_COLUMN_WIDTH = 120
_ModelIndex = QModelIndex | QPersistentModelIndex


class CharacterLinesTableModel(QAbstractTableModel):
    """The lines of a character: episode, setup, markers, what is said."""

    def __init__(self) -> None:
        super().__init__()
        self._character_lines: list[CharacterLine] = []
        self._setup_names_by_id: dict[str, str] = {}
        self.header_titles: list[str] = ["", "", "", ""]
        self.normal_voice_title = ""

    def set_lines(self, character_lines: list[CharacterLine], setup_names_by_id: dict[str, str]) -> None:
        """Show those lines, with the names of the recording setups."""
        self.beginResetModel()
        self._character_lines = character_lines
        self._setup_names_by_id = setup_names_by_id
        self.endResetModel()

    def get_line(self, row: int) -> CharacterLine:
        """The line of that row."""
        return self._character_lines[row]

    def rowCount(self, parent: _ModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._character_lines)

    def columnCount(self, parent: _ModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.header_titles)

    def data(self, index: _ModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> object:
        if role not in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            return None
        character_line = self._character_lines[index.row()]
        if index.column() == _EPISODE_COLUMN:
            return character_line.episode_title
        if index.column() == _SETUP_COLUMN:
            return self._setup_names_by_id.get(character_line.setup_id, self.normal_voice_title)
        if index.column() == _MARKERS_COLUMN:
            return ", ".join(character_line.marker_texts)
        return character_line.dialog_text

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole) -> object:
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.header_titles[section]
        return None


class CharacterDetailPanel(QWidget):
    """Title, setups to review, and the character's lines (all, or of one setup)."""

    line_activated = Signal(str, int)  # episode id, line index in that episode

    def __init__(self) -> None:
        super().__init__()
        self._character: ProjectCharacter | None = None
        self._character_lines: list[CharacterLine] = []
        self._setup_filter: str | None = None  # None: every line
        self.title_label = QLabel()
        self.title_label.setWordWrap(True)
        self.setup_panel = RecordingSetupPanel()
        self.setup_section = CollapsibleSection(self.setup_panel)
        self.lines_model = CharacterLinesTableModel()
        self.lines_table = _build_lines_table(self.lines_model)
        self.lines_table.activated.connect(self._on_line_activated)
        panel_layout = QVBoxLayout(self)
        panel_layout.setContentsMargins(spacing.SPACING_M, 0, 0, 0)
        panel_layout.setSpacing(spacing.SPACING_S)
        style_state.set_text_role(self.title_label, "title")
        panel_layout.addWidget(self.title_label)
        panel_layout.addWidget(self.setup_section)
        panel_layout.addWidget(self.lines_table, stretch=1)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def show_character(
        self,
        character: ProjectCharacter | None,
        character_lines: list[CharacterLine],
        suggestions: list[SetupSuggestion],
    ) -> None:
        """Show this character's setups to review and lines (None: nothing selected)."""
        self._character = character
        self._character_lines = character_lines
        self.setup_panel.set_suggestions([(character, suggestion) for suggestion in suggestions] if character else [])
        self._refresh_lines()
        self.retranslate()

    def set_setup_filter(self, setup_id: str | None) -> None:
        """Show only the lines of one setup ("" for the normal voice), or all of them (None)."""
        self._setup_filter = setup_id
        self._refresh_lines()
        self.retranslate()

    def retranslate(self) -> None:
        self.lines_table.setAccessibleName(self.tr("Lines of the character"))
        self.lines_model.header_titles = [self.tr("Episode"), self.tr("Setup"), self.tr("Markers"), self.tr("Line")]
        self.lines_model.normal_voice_title = self.tr("normal voice")
        self.lines_model.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, len(self.lines_model.header_titles) - 1)
        self.setup_section.set_title(
            self.tr("Recording setups to review ({0})").format(self.setup_panel.suggestion_count())
        )
        if self._character is None:
            self.title_label.setText(self.tr("Select a character to see all their lines and recording setups."))
            return
        episode_count = len({character_line.episode_id for character_line in self._character_lines})
        self.title_label.setText(
            self.tr("<b>{0}</b> — {1} lines in {2} episodes").format(
                self._character.name, len(self._character_lines), episode_count
            )
        )

    def _refresh_lines(self) -> None:
        shown_lines = [
            character_line
            for character_line in self._character_lines
            if self._setup_filter is None or character_line.setup_id == self._setup_filter
        ]
        setups = self._character.recording_setups if self._character else ()
        self.lines_model.set_lines(shown_lines, {setup.setup_id: setup.name for setup in setups})

    def _on_line_activated(self, index: QModelIndex) -> None:
        character_line = self.lines_model.get_line(index.row())
        self.line_activated.emit(character_line.episode_id, character_line.first_line_index)


def _build_lines_table(lines_model: CharacterLinesTableModel) -> QTableView:
    lines_table = QTableView()
    lines_table.setModel(lines_model)
    lines_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    lines_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    lines_table.verticalHeader().hide()
    lines_table.setWordWrap(False)
    # Long episode titles are cut ("Code Lyok Ouil…", full title in the tooltip): the line text needs the room.
    lines_table.setTextElideMode(Qt.TextElideMode.ElideRight)
    attach_table_behavior(lines_table, width_caps={_EPISODE_COLUMN: _EPISODE_COLUMN_WIDTH})
    lines_table.setSortingEnabled(False)  # in the episodes' order
    return lines_table
