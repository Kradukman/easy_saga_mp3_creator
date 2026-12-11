"""Sortable table of script segments (dialog, sound design, music…) with their context.

Double-click or Enter on a row emits `line_activated` with the script line, so the
Script tab can jump to it. Several rows can be selected (Shift-click, Cmd- or Ctrl-click); the
right-click menu is filled by the owner for the selected rows' lines. Model/view keeps long lists fast.
With `enable_line_dragging`, the selected rows can be dragged (their script lines, `script_line_drag.py`).
It behaves like every table of the app (`ui/common/tables/table_behavior.py`): resizable columns, Cmd/Ctrl+C, and a
click on the Character cell of a spoken line opens "Re-assign to" (the characters, then New character…), the same
list as in the right-click menu (`set_character_choices`). The right-click menu starts with Change type ▸, for the
selected rows (`set_type_changing`).
"""

from collections.abc import Callable

from PySide6.QtCore import (
    QAbstractTableModel,
    QItemSelection,
    QItemSelectionModel,
    QMimeData,
    QModelIndex,
    QPersistentModelIndex,
    QPoint,
    Qt,
    Signal,
)
from PySide6.QtWidgets import QAbstractItemView, QMenu, QTableView, QWidget

from easy_saga.ui.common.context_menu import show_menu
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.script_overview import ScriptOccurrence
from easy_saga.core.project.episode_state import LineRange
from easy_saga.ui.common.color_theme import is_dark_palette
from easy_saga.ui.common.search_field import SearchProxyModel
from easy_saga.ui.common.tables.table_behavior import TableBehavior, configure_table_view
from easy_saga.ui.common.tables.table_column import SEPARATOR, Choice, ColumnChoices
from easy_saga.ui.episode.script.change_type_menu import build_change_type_menu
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

    def data(self, index: QModelIndex | QPersistentModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> object:
        occurrence = self._occurrences[index.row()]
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            return self._get_column_text(occurrence, index.column())
        if role == Qt.ItemDataRole.ForegroundRole and index.column() == _TEXT_COLUMN:
            return get_type_color(occurrence.element_type, self._is_dark)
        return None

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole) -> object:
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
    lines_selected = Signal(list)  # script line indexes of the selected rows (at least one)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.occurrence_model = ScriptOccurrenceTableModel()
        self._is_filtering = False
        self._sort_proxy_model = SearchProxyModel(self)  # searched in every column
        self._sort_proxy_model.setSourceModel(self.occurrence_model)
        self.setModel(self._sort_proxy_model)
        self._configure_view()
        self.selectionModel().selectionChanged.connect(lambda _selected, _deselected: self._on_selection_changed())
        self.activated.connect(self._on_row_activated)
        self.occurrence_model.set_is_dark(is_dark_palette(self.palette()))
        self._lines_menu_extender: LinesMenuExtender | None = None
        self._list_character_names: Callable[[], list[str]] = list
        self._reassign_lines: Callable[[list[int], str | None], None] | None = None
        self._change_types: Callable[[list[LineRange], ScriptElementType], None] | None = None
        self.behavior = TableBehavior(
            self,
            self.get_occurrence_at,
            choice_columns={_CHARACTER_COLUMN: self._build_character_choices()},
            width_caps={_TEXT_COLUMN: 600},
            has_row_menu=False,  # its own menu: the actions of the selected rows (with the same Re-assign to list)
            has_long_texts=True,  # the lines' text
        )
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_lines_menu)
        follow_changes(self, on_language_change=self._redraw_headers, on_palette_change=self._follow_palette)

    def set_filter_text(self, filter_text: str) -> None:
        """Show only the rows with this text in a column (scene, character, setup or text), ignoring case."""
        self._is_filtering = True  # Qt selects another row when the selected one is hidden
        self._sort_proxy_model.set_search_text(filter_text)
        self._is_filtering = False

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

    def set_type_changing(self, change_types: Callable[[list[LineRange], ScriptElementType], None]) -> None:
        """Right-click ▸ Change type ▸ gives the chosen type to the selected rows' segments (one undo step)."""
        self._change_types = change_types

    def get_selected_occurrences(self) -> list[ScriptOccurrence]:
        """The selected rows, in reading order."""
        selected_rows = {
            self._sort_proxy_model.mapToSource(index).row() for index in self.selectionModel().selectedRows()
        }
        return [self.occurrence_model.get_occurrence(row) for row in sorted(selected_rows)]

    def get_occurrence_at(self, proxy_index: QModelIndex) -> ScriptOccurrence | None:
        """The occurrence of a shown row, or None."""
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

    def select_first_rows(self, line_ranges: list[range]) -> None:
        """Select the first row of each range of script lines (those not shown are not)."""
        ranges_by_line = {line_index: line_range for line_range in line_ranges for line_index in line_range}
        rows_to_select, found_ranges = QItemSelection(), set()
        for row in range(self._sort_proxy_model.rowCount()):
            row_index = self._sort_proxy_model.index(row, 0)
            line_range = ranges_by_line.get(self.get_occurrence_at(row_index).line_index)
            if line_range is not None and line_range not in found_ranges:
                found_ranges.add(line_range)
                rows_to_select.select(row_index, self._sort_proxy_model.index(row, _COLUMN_COUNT - 1))
        self.selectionModel().select(rows_to_select, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        if rows_to_select.indexes():
            first_index = rows_to_select.indexes()[0]
            self.selectionModel().setCurrentIndex(first_index, QItemSelectionModel.SelectionFlag.NoUpdate)
            self.scrollTo(first_index)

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
        self.verticalHeader().setVisible(False)

    def _build_character_choices(self) -> ColumnChoices:
        return ColumnChoices(
            title=lambda: self.tr("Re-assign to"),
            list_choices=self._list_character_choices,
            choose_rows=self._on_character_chosen,
        )

    def _list_character_choices(self, occurrence: ScriptOccurrence) -> list[Choice]:
        if not occurrence.speaker_name or self._reassign_lines is None:
            return []  # nobody says this line
        names = [
            Choice(name, name, is_current=name == occurrence.speaker_name) for name in self._list_character_names()
        ]
        return [*names, SEPARATOR, Choice(self.tr("New character…"), None)]

    def _on_character_chosen(self, occurrences: list[ScriptOccurrence], name: str | None) -> None:
        """The rows to change (`TableBehavior.list_rows_to_change`) go to `name`."""
        if len(occurrences) == 1 and occurrences[0].speaker_name == name:
            return  # already said by this character
        self._reassign_lines(sorted({occurrence.line_index for occurrence in occurrences}), name)

    def _show_lines_menu(self, menu_position: QPoint) -> None:
        """Right-click: a row outside the selection becomes the selection, then the owner's actions."""
        clicked_index = self.indexAt(menu_position)
        if self._lines_menu_extender is None or not clicked_index.isValid():
            return
        if not self.selectionModel().isRowSelected(clicked_index.row(), clicked_index.parent()):
            self.selectRow(clicked_index.row())
        lines_menu = QMenu(self)
        self._add_change_type_menu(lines_menu)
        self._lines_menu_extender(lines_menu, self.get_selected_line_indexes())
        lines_menu.addSeparator()
        self.behavior.add_wrap_action(lines_menu)
        show_menu(lines_menu, self.viewport().mapToGlobal(menu_position))

    def _add_change_type_menu(self, lines_menu: QMenu) -> None:
        """Change type ▸ for the selected rows (the current type checked when they all have it)."""
        occurrences = self.get_selected_occurrences()
        if self._change_types is None or not occurrences:
            return
        selected_types = {occurrence.element_type for occurrence in occurrences}
        current_type = next(iter(selected_types)) if len(selected_types) == 1 else None
        line_ranges = [(occurrence.line_index, occurrence.start, occurrence.end) for occurrence in occurrences]
        change_types = self._change_types
        lines_menu.addMenu(
            build_change_type_menu(
                lines_menu, self.palette(), current_type, lambda chosen_type: change_types(line_ranges, chosen_type)
            )
        )
        lines_menu.addSeparator()

    def _on_row_activated(self, proxy_index: QModelIndex) -> None:
        """Double-click / Enter: tell which script line the row is (not on a Character cell: its list is open)."""
        if self.occurrence_model.is_speaker_cell(self._sort_proxy_model.mapToSource(proxy_index)):
            return
        source_row = self._sort_proxy_model.mapToSource(proxy_index).row()
        self.line_activated.emit(self.occurrence_model.get_occurrence(source_row).line_index)

    def _on_selection_changed(self) -> None:
        line_indexes = self.get_selected_line_indexes()
        if line_indexes and not self._is_filtering:
            self.lines_selected.emit(line_indexes)

    def _redraw_headers(self) -> None:
        self.occurrence_model.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, _COLUMN_COUNT - 1)

    def _follow_palette(self) -> None:
        self.occurrence_model.set_is_dark(is_dark_palette(self.palette()))
