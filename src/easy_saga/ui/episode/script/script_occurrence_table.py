"""Sortable table of script segments (dialog, sound design, music…) with their context.

Double-click or Enter on a row emits `line_activated` with the script line, so the
Script tab can jump to it. Model/view keeps long lists fast.
"""

from PySide6.QtCore import QAbstractTableModel, QEvent, QModelIndex, QPersistentModelIndex, QSortFilterProxyModel, Qt, Signal
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableView, QWidget

from easy_saga.core.script_analysis.script_overview import ScriptOccurrence
from easy_saga.ui.episode.script.script_highlighter import get_element_type_color, is_dark_palette

_CHAPTER_COLUMN, _CHARACTER_COLUMN, _SETUP_COLUMN, _TEXT_COLUMN = range(4)
_COLUMN_COUNT = 4


class ScriptOccurrenceTableModel(QAbstractTableModel):
    """Rows of ScriptOccurrence: chapter, speaking character, recording setup, text (colored by type)."""

    def __init__(self) -> None:
        super().__init__()
        self._occurrences: list[ScriptOccurrence] = []
        self._setup_names_by_line: dict[int, str] = {}
        self._is_dark = False

    def set_occurrences(self, occurrences: list[ScriptOccurrence], setup_names_by_line: dict[int, str] | None = None) -> None:
        """Replace all rows; `setup_names_by_line` gives the recording setup of each line (optional)."""
        self.beginResetModel()
        self._occurrences = occurrences
        self._setup_names_by_line = setup_names_by_line or {}
        self.endResetModel()

    def set_is_dark(self, is_dark: bool) -> None:
        """Use the text colors readable on a dark (or light) background."""
        self._is_dark = is_dark
        if self._occurrences:
            self.dataChanged.emit(self.index(0, 0), self.index(len(self._occurrences) - 1, _COLUMN_COUNT - 1))

    def get_occurrence(self, row: int) -> ScriptOccurrence:
        """Return the occurrence shown on a row of this model."""
        return self._occurrences[row]

    def is_column_empty(self, column: int) -> bool:
        """True if no row has text in this column (the table hides it)."""
        return not any(self._get_column_text(occurrence, column) for occurrence in self._occurrences)

    def rowCount(self, parent: QModelIndex | QPersistentModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._occurrences)

    def columnCount(self, parent: QModelIndex | QPersistentModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else _COLUMN_COUNT

    def data(self, index: QModelIndex | QPersistentModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        occurrence = self._occurrences[index.row()]
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            return self._get_column_text(occurrence, index.column())
        if role == Qt.ItemDataRole.ForegroundRole and index.column() == _TEXT_COLUMN:
            return get_element_type_color(occurrence.element_type, self._is_dark)
        return None

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole):
        if orientation != Qt.Orientation.Horizontal or role != Qt.ItemDataRole.DisplayRole:
            return None
        return (self.tr("Chapter"), self.tr("Character"), self.tr("Setup"), self.tr("Text"))[section]

    def _get_column_text(self, occurrence: ScriptOccurrence, column: int) -> str:
        if column == _CHAPTER_COLUMN:
            return occurrence.chapter_title
        if column == _CHARACTER_COLUMN:
            return occurrence.speaker_name
        if column == _SETUP_COLUMN:
            return self._setup_names_by_line.get(occurrence.line_index, "")
        return occurrence.text


class ScriptOccurrenceTable(QTableView):
    """Read-only, sortable table of occurrences; empty columns are hidden."""

    line_activated = Signal(int)  # script line index of the activated row

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.occurrence_model = ScriptOccurrenceTableModel()
        self._sort_proxy_model = QSortFilterProxyModel(self)
        self._sort_proxy_model.setSourceModel(self.occurrence_model)
        self.setModel(self._sort_proxy_model)
        self._configure_view()
        self.activated.connect(self._on_row_activated)
        self.occurrence_model.set_is_dark(is_dark_palette(self.palette()))

    def set_occurrences(self, occurrences: list[ScriptOccurrence], setup_names_by_line: dict[int, str] | None = None) -> None:
        """Show these occurrences in reading order and hide the columns with no content."""
        self.occurrence_model.set_occurrences(occurrences, setup_names_by_line)
        self._sort_proxy_model.sort(-1)  # back to reading order
        self.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        for column in range(_COLUMN_COUNT):
            self.setColumnHidden(column, self.occurrence_model.is_column_empty(column))

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.PaletteChange:
            self.occurrence_model.set_is_dark(is_dark_palette(self.palette()))
        elif event.type() == QEvent.Type.LanguageChange:
            self.occurrence_model.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, _COLUMN_COUNT - 1)
        super().changeEvent(event)

    def _configure_view(self) -> None:
        """Rows selected as a whole, sortable headers, text column taking the free width."""
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSortingEnabled(True)
        self.setAlternatingRowColors(True)
        self.setWordWrap(False)
        self.verticalHeader().setVisible(False)
        header = self.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)

    def _on_row_activated(self, proxy_index: QModelIndex) -> None:
        """Double-click / Enter: tell which script line this row comes from."""
        source_row = self._sort_proxy_model.mapToSource(proxy_index).row()
        self.line_activated.emit(self.occurrence_model.get_occurrence(source_row).line_index)
