"""Sortable table of script segments (dialog, sound design, music…) with their context.

Double-click or Enter on a row emits `line_activated` with the script line, so the
Script tab can jump to it. Several rows can be selected (Shift-click, Cmd- or Ctrl-click); the
right-click menu is filled by the owner for the selected rows' lines. Model/view keeps long lists fast.
With `enable_line_dragging`, the selected rows can be dragged (their script lines, `script_line_drag.py`).
It behaves like every table of the app (`ui/common/tables/table_behavior.py`): resizable columns, Cmd/Ctrl+C, and a
click on the Character cell of a spoken line opens "Re-assign to" (the characters, then New character…), the same
list as in the right-click menu (`set_character_choices`).
"""

from collections.abc import Callable

from PySide6.QtCore import (
    QAbstractTableModel,
    QMimeData,
    QModelIndex,
    QPersistentModelIndex,
    QPoint,
    QSortFilterProxyModel,
    Qt,
    Signal,
)
from PySide6.QtWidgets import QAbstractItemView, QMenu, QTableView, QWidget

from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.core.episode.script.script_overview import ScriptOccurrence
from easy_saga.ui.common.color_theme import is_dark_palette
from easy_saga.ui.common.tables.table_behavior import TableBehavior, configure_table_view
from easy_saga.ui.common.tables.table_column import SEPARATOR, Choice, ColumnChoices
from easy_saga.ui.episode.script.line_type_presentation import get_type_color
from easy_saga.ui.episode.script.script_line_drag import SCRIPT_LINES_MIME_TYPE, build_script_lines_mime_data

_SCENE_COLUMN, _CHARACTER_COLUMN, _SETUP_COLUMN, _TEXT_COLUMN = range(4)
_COLUMN_COUNT = 4

# Called with the right-click menu and the script lines of the selected rows, to add actions.
LinesMenuExtender = Callable[[QMenu, list[int]], None]


class ScriptOccurrenceTableModel(QAbstractTableModel):
    """Rows of ScriptOccurrence: scene, speaking character, recording setup, text (colored by type)."""

    def __init__(self) -> None:
        super().__init__()
        self._occurrences: list[ScriptOccurrence] = []
        self._setup_names_by_line: dict[int, str] = {}
        self._is_dark = False
        self.is_line_dragging_enabled = False

    def set_occurrences(
        self, occurrences: list[ScriptOccurrence], setup_names_by_line: dict[int, str] | None = None
    ) -> None:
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

    def flags(self, index: QModelIndex | QPersistentModelIndex) -> Qt.ItemFlag:
        item_flags = super().flags(index)
        if self.is_line_dragging_enabled and index.isValid():
            item_flags |= Qt.ItemFlag.ItemIsDragEnabled
        return item_flags

    def mimeTypes(self) -> list[str]:
        return [SCRIPT_LINES_MIME_TYPE]

    def mimeData(self, indexes: list[QModelIndex]) -> QMimeData:
        """The script lines of the dragged rows (once each, in reading order)."""
        line_indexes = sorted({self._occurrences[index.row()].line_index for index in indexes})
        return build_script_lines_mime_data(line_indexes)

    def is_speaker_cell(self, index: QModelIndex | QPersistentModelIndex) -> bool:
        """The Character cell of a line somebody speaks."""
        return (
            index.isValid()
            and index.column() == _CHARACTER_COLUMN
            and bool(self._occurrences[index.row()].speaker_name)
        )

    def data(self, index: QModelIndex | QPersistentModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        occurrence = self._occurrences[index.row()]
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            return self._get_column_text(occurrence, index.column())
        if role == Qt.ItemDataRole.ForegroundRole and index.column() == _TEXT_COLUMN:
            return get_type_color(occurrence.element_type, self._is_dark)
        return None

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole):
        if orientation != Qt.Orientation.Horizontal or role != Qt.ItemDataRole.DisplayRole:
            return None
        return (self.tr("Scene"), self.tr("Character"), self.tr("Setup"), self.tr("Text"))[section]

    def _get_column_text(self, occurrence: ScriptOccurrence, column: int) -> str:
        if column == _SCENE_COLUMN:
            return occurrence.scene_title
        if column == _CHARACTER_COLUMN:
            return occurrence.speaker_name
        if column == _SETUP_COLUMN:
            return self._setup_names_by_line.get(occurrence.line_index, "")
        return occurrence.text


class ScriptOccurrenceTable(QTableView):
    """Sortable table of occurrences; empty columns are hidden; a spoken line's character is re-assigned by a list."""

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
        self._lines_menu_extender: LinesMenuExtender | None = None
        self._list_character_names: Callable[[], list[str]] = list
        self._reassign_lines: Callable[[list[int], str | None], None] | None = None
        self.behavior = TableBehavior(
            self,
            self.get_occurrence_at,
            choice_columns={_CHARACTER_COLUMN: self._build_character_choices()},
            width_caps={_TEXT_COLUMN: 600},
            has_row_menu=False,  # its own menu: the actions of the selected rows (with the same Re-assign to list)
        )
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_lines_menu)
        follow_changes(self, on_language_change=self._redraw_headers, on_palette_change=self._follow_palette)

    def set_filter_text(self, filter_text: str) -> None:
        """Show only the rows with this text in a column (scene, character, setup or text), ignoring case."""
        self._sort_proxy_model.setFilterKeyColumn(-1)
        self._sort_proxy_model.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._sort_proxy_model.setFilterFixedString(filter_text)

    def enable_line_dragging(self) -> None:
        """The selected rows can be dragged onto a view that takes script lines (e.g. a character)."""
        self.occurrence_model.is_line_dragging_enabled = True
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)

    def set_lines_menu_extender(self, lines_menu_extender: LinesMenuExtender) -> None:
        """Let the owner add actions about the selected rows' lines to the right-click menu."""
        self._lines_menu_extender = lines_menu_extender

    def set_character_choices(
        self, list_character_names: Callable[[], list[str]], reassign_lines: Callable[[list[int], str | None], None]
    ) -> None:
        """What a click on a Character cell lists (the characters to re-assign to), and what picking one does:
        `reassign_lines(line_indexes, name)` for the selected rows (or the clicked one), None: New character…"""
        self._list_character_names = list_character_names
        self._reassign_lines = reassign_lines

    def get_occurrence_at(self, proxy_index: QModelIndex) -> ScriptOccurrence | None:
        if not proxy_index.isValid():
            return None
        return self.occurrence_model.get_occurrence(self._sort_proxy_model.mapToSource(proxy_index).row())

    def get_selected_line_indexes(self) -> list[int]:
        """The script lines of the selected rows, in reading order."""
        selected_rows = {
            self._sort_proxy_model.mapToSource(index).row() for index in self.selectionModel().selectedRows()
        }
        return sorted({self.occurrence_model.get_occurrence(row).line_index for row in selected_rows})

    def get_current_line_index(self) -> int | None:
        """The script line of the current row, None without one."""
        current_index = self.currentIndex()
        if not current_index.isValid():
            return None
        return self.occurrence_model.get_occurrence(self._sort_proxy_model.mapToSource(current_index).row()).line_index

    def set_occurrences(
        self, occurrences: list[ScriptOccurrence], setup_names_by_line: dict[int, str] | None = None
    ) -> None:
        """Show these occurrences in reading order and hide the columns with no content."""
        self.occurrence_model.set_occurrences(occurrences, setup_names_by_line)
        self._sort_proxy_model.sort(-1)  # back to reading order
        self.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        for column in range(_COLUMN_COUNT):
            self.setColumnHidden(column, self.occurrence_model.is_column_empty(column))

    def _configure_view(self) -> None:
        """Rows selected as a whole (several at once), sortable headers, nothing typed in a cell."""
        configure_table_view(self)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setWordWrap(False)
        self.verticalHeader().setVisible(False)

    def _build_character_choices(self) -> ColumnChoices:
        return ColumnChoices(
            title=lambda: self.tr("Re-assign to"),
            list_choices=self._list_character_choices,
            choose=self._on_character_chosen,
        )

    def _list_character_choices(self, occurrence: ScriptOccurrence) -> list[Choice]:
        if not occurrence.speaker_name or self._reassign_lines is None:
            return []  # nobody says this line
        names = [
            Choice(name, name, is_current=name == occurrence.speaker_name) for name in self._list_character_names()
        ]
        return [*names, SEPARATOR, Choice(self.tr("New character…"), None)]

    def _on_character_chosen(self, occurrence: ScriptOccurrence, name: str | None) -> None:
        """The selected rows (when the clicked one is among them), else the clicked one, go to `name`."""
        selected_lines = self.get_selected_line_indexes()
        line_indexes = selected_lines if occurrence.line_index in selected_lines else [occurrence.line_index]
        if name != occurrence.speaker_name or len(line_indexes) > 1:
            self._reassign_lines(line_indexes, name)

    def _show_lines_menu(self, menu_position: QPoint) -> None:
        """Right-click: a row outside the selection becomes the selection, then the owner's actions."""
        clicked_index = self.indexAt(menu_position)
        if self._lines_menu_extender is None or not clicked_index.isValid():
            return
        if not self.selectionModel().isRowSelected(clicked_index.row(), clicked_index.parent()):
            self.selectRow(clicked_index.row())
        lines_menu = QMenu(self)
        self._lines_menu_extender(lines_menu, self.get_selected_line_indexes())
        if not lines_menu.isEmpty():
            lines_menu.exec(self.viewport().mapToGlobal(menu_position))
        lines_menu.deleteLater()

    def _on_row_activated(self, proxy_index: QModelIndex) -> None:
        """Double-click / Enter: tell which script line the row is (not on a Character cell: its list is open)."""
        if self.occurrence_model.is_speaker_cell(self._sort_proxy_model.mapToSource(proxy_index)):
            return
        source_row = self._sort_proxy_model.mapToSource(proxy_index).row()
        self.line_activated.emit(self.occurrence_model.get_occurrence(source_row).line_index)

    def _redraw_headers(self) -> None:
        self.occurrence_model.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, _COLUMN_COUNT - 1)

    def _follow_palette(self) -> None:
        self.occurrence_model.set_is_dark(is_dark_palette(self.palette()))
