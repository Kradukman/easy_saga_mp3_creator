"""The table of the app: every list with columns is a `DataTable` (or a `DataTree`, rows with child rows).

Built from `TableColumn`s (`table_column.py`) and a key per row; `set_rows(rows)` shows them. What every table does,
the same everywhere:
- columns the user can resize: those the user has not dragged are fitted to their content (capped) after each change
  of the rows; a width the user dragged is kept; the last column stretches; a click on a header sorts (insertion
  order until then);
- the chosen row stays chosen across `set_rows` (same key): `row_chosen` when another row is chosen, `row_activated`
  on a double-click or Enter on a cell that is not edited in place;
- re-assign: a click on a cell of a column with `choices` opens its list under the cell; the right-click menu of a
  row holds the same lists as submenus, then the owner's actions (`add_row_actions`);
- free text: a column with `edit_text` is edited in place by a double-click or F2 (over several lines when it
  `is_multiline`);
- filters: `set_row_filter(predicate)` and `set_search_text(text)` (any column's text, ignoring case and accents;
  a parent row stays when one of its children matches);
- Cmd/Ctrl+C copies the current cell;
- rows dragged out (`enable_row_drag`) and dropped in at a place (`enable_row_drop`): `row_drag.py`.
"""

from collections.abc import Callable, Hashable

from PySide6.QtCore import QMimeData, QModelIndex, QPersistentModelIndex, QSortFilterProxyModel, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QKeyEvent, QKeySequence, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView,
    QMenu,
    QTableView,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.search_field import is_found
from easy_saga.ui.common.tables.multiline_text_delegate import MultilineTextDelegate
from easy_saga.ui.common.tables.row_drag import RowDragSource, RowDropTarget, RowKeyboardMove
from easy_saga.ui.common.tables.table_behavior import RowMenuExtender, TableBehavior, configure_table_view
from easy_saga.ui.common.tables.table_column import ColumnChoices, Row, TableColumn

_ROW_ROLE = Qt.ItemDataRole.UserRole + 101  # the row object (on every cell)
_SORT_ROLE = Qt.ItemDataRole.UserRole + 102  # (rank, value): what a header click sorts by
_INSERTION_ROLE = Qt.ItemDataRole.UserRole + 103  # the row's place in `set_rows` (the order before any sort)

RowColors = Callable[[Row], tuple[QColor | None, QColor | None]]  # (background, text color) of a whole row


class DataTable(QWidget):
    """The table of the app: rows shown by columns, sorted, filtered, searched, with the shared behavior."""

    row_chosen = Signal(object)  # the row, or None: another row is chosen (or none)
    row_activated = Signal(object)  # the row: double-click or Enter on a cell not edited in place

    def __init__(
        self,
        columns: list[TableColumn],
        row_key: Callable[[Row], Hashable],
        children: Callable[[Row], list[Row]] | None = None,
        parent: QWidget | None = None,
        row_colors: RowColors | None = None,
        is_multi_select: bool = False,
        is_sortable: bool = True,
        is_always_wrapped: bool = False,
    ) -> None:
        """`is_always_wrapped`: long texts always wrapped, the rows as high as their texts (an editor of texts).
        `is_multi_select`: several rows can be selected (Shift, Cmd/Ctrl-click); a re-assign then changes them all
        (`ColumnChoices.choose_rows`). `is_sortable` False: the rows keep the order the owner gives (a header click
        does not sort): a list the user orders, by dragging rows."""
        super().__init__(parent)
        self._is_sortable = is_sortable
        self._is_always_wrapped = is_always_wrapped
        self.columns = columns
        self._is_multi_select = is_multi_select
        self._row_key = row_key
        self._children = children
        self._row_colors = row_colors
        self._source_rows_by_key: dict[Hashable, int] = {}  # top-level rows: their row in the model
        self.rows: list[Row] = []
        self.chosen_row: Row | None = None
        self._is_filling = False
        self.model = QStandardItemModel(0, len(columns), self)
        self.model.itemChanged.connect(self._on_item_changed)
        self.proxy_model = _RowFilterModel(self)
        self.proxy_model.setSourceModel(self.model)
        self.view = self._build_view()
        self.view.setModel(self.proxy_model)
        self._configure_view()
        table_layout = QVBoxLayout(self)
        table_layout.setContentsMargins(0, 0, 0, 0)
        table_layout.addWidget(self.view)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    # ----- Rows -------------------------------------------------------------------------

    def setAccessibleName(self, name: str) -> None:
        """The table's name is its view's too: the view is what a screen reader reaches (`accessible_names.py`)."""
        super().setAccessibleName(name)
        self.view.setAccessibleName(name)

    def set_rows(self, rows: list[Row]) -> None:
        """Show these rows (in this order until a header is clicked); the chosen row stays chosen (same key)."""
        chosen_key = self._row_key(self.chosen_row) if self.chosen_row is not None else None
        scroll_value = self.view.verticalScrollBar().value()
        self.rows = list(rows)
        self._source_rows_by_key = {self._row_key(row): source_row for source_row, row in enumerate(self.rows)}
        self._is_filling = True  # the selection emptied while the rows are rebuilt is not a choice
        self.model.removeRows(0, self.model.rowCount())
        for insertion_order, row in enumerate(self.rows):
            self.model.appendRow(self._build_row_items(row, insertion_order))
        if self._children is not None:
            self.view.expandAll()
        self._is_filling = False
        self.behavior.schedule_fit()
        self.choose_row_by_key(chosen_key)
        self.view.verticalScrollBar().setValue(scroll_value)

    def append_row(self, row: Row) -> None:
        """One more row at the end (e.g. a line found while a rush is still transcribed)."""
        self._source_rows_by_key[self._row_key(row)] = len(self.rows)
        self.rows.append(row)
        self._is_filling = True
        self.model.appendRow(self._build_row_items(row, len(self.rows) - 1))
        self._is_filling = False
        self.behavior.schedule_fit()

    def replace_row(self, row: Row) -> None:
        """Show this new version of a row (same key) in place: no rebuild, the choice and the scroll stay."""
        source_row = self._source_rows_by_key[self._row_key(row)]
        self.rows[source_row] = row
        self._is_filling = True
        for column_number, column in enumerate(self.columns):
            self._fill_item(self.model.item(source_row, column_number), column, row)
        self._is_filling = False
        if self.chosen_row is not None and self._row_key(self.chosen_row) == self._row_key(row):
            self.chosen_row = row
        self.behavior.schedule_fit()

    def get_source_item(self, source_row: int, column_number: int) -> QStandardItem:
        """The cell of a top-level row in the order the rows were given (whatever the sort)."""
        return self.model.item(source_row, column_number)

    def choose_row_by_key(self, row_key: Hashable | None) -> None:
        """Select the row of this key (nothing chosen when it is not shown)."""
        row_index = self._find_proxy_index(row_key) if row_key is not None else None
        if row_index is None:
            self.view.selectionModel().clear()  # no current row either
            self._set_chosen_row(None)
            return
        self.view.setCurrentIndex(row_index)
        self._set_chosen_row(row_index.data(_ROW_ROLE))

    def set_row_filter(self, predicate: Callable[[Row], bool] | None) -> None:
        """Only the rows for which `predicate` is True (None: every row); the chosen row stays when still shown."""
        self._filter_keeping_choice(lambda: self.proxy_model.set_row_filter(predicate))

    def set_search_text(self, search_text: str) -> None:
        """Only the rows with this text in a cell (ignoring case); a parent stays when a child matches."""
        self._filter_keeping_choice(lambda: self.proxy_model.set_search_text(search_text))

    def count_shown(self) -> int:
        """The number of rows shown (after the filter and the search)."""
        return self.proxy_model.rowCount()

    def list_shown_rows(self) -> list[list[str]]:
        """The texts of the rows shown (filtered, sorted), children after their parent: what the user sees."""
        texts: list[list[str]] = []

        def add_rows(parent_index: QModelIndex) -> None:
            for row in range(self.proxy_model.rowCount(parent_index)):
                texts.append(
                    [
                        self.proxy_model.index(row, column, parent_index).data() or ""
                        for column in range(len(self.columns))
                    ]
                )
                add_rows(self.proxy_model.index(row, 0, parent_index))

        add_rows(QModelIndex())
        return texts

    def get_row_at(self, proxy_index: QModelIndex | QPersistentModelIndex) -> Row | None:
        """The row of a shown index, or None."""
        return proxy_index.siblingAtColumn(0).data(_ROW_ROLE) if proxy_index.isValid() else None

    def edit_cell(self, row_number: int, column_number: int) -> None:
        """Open a cell for typing (the row's number in the model: a new hand-made line, Edit text…), shown first."""
        cell_index = self.proxy_model.mapFromSource(self.model.index(row_number, column_number))
        self.view.setCurrentIndex(cell_index)
        self.view.scrollTo(cell_index, QAbstractItemView.ScrollHint.EnsureVisible)
        self.view.edit(cell_index)

    # ----- Columns ----------------------------------------------------------------------

    def retranslate(self) -> None:
        self.model.setHorizontalHeaderLabels([column.title() for column in self.columns])
        for column_number, column in enumerate(self.columns):
            self._set_column_hidden(column_number, column.is_hidden())
        if self.rows:
            self.set_rows(self.rows)  # texts built in the language (kinds' names…)

    def refresh_hidden_columns(self) -> None:
        """Hide or show each column as it asks, then fit the widths."""
        for column_number, column in enumerate(self.columns):
            self._set_column_hidden(column_number, column.is_hidden())
        self.behavior.schedule_fit()

    # ----- Menus ------------------------------------------------------------------------

    # ----- Inside -----------------------------------------------------------------------

    def _build_view(self) -> QAbstractItemView:
        return QTreeView() if self._children is not None else QTableView()

    def _configure_view(self) -> None:
        view = self.view
        configure_table_view(view)
        view.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
            if self._is_multi_select
            else QAbstractItemView.SelectionMode.SingleSelection
        )
        view.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.EditKeyPressed)
        view.sortByColumn(-1, Qt.SortOrder.AscendingOrder)  # the rows' order until a header is clicked
        if not self._is_sortable:
            view.setSortingEnabled(False)
        if isinstance(view, QTableView):
            view.verticalHeader().hide()
        view.selectionModel().currentRowChanged.connect(
            lambda current, _previous: self._is_filling or self._set_chosen_row(self.get_row_at(current))
        )
        # A double-click and Enter both emit `activated` (`doubleClicked` too: listening to both acts twice).
        view.activated.connect(self._on_cell_activated)
        self.behavior = TableBehavior(
            view,
            self.get_row_at,
            choice_columns={number: column.choices for number, column in enumerate(self.columns) if column.choices},
            width_caps={number: column.width_cap for number, column in enumerate(self.columns)},
            has_long_texts=any(column.is_wrappable for column in self.columns),
            copy_host=self,
            is_always_wrapped=self._is_always_wrapped,
        )
        for column_number, column in enumerate(self.columns):
            if column.is_multiline:
                view.setItemDelegateForColumn(column_number, MultilineTextDelegate(view))

    def _edit_current_cell(self) -> None:
        """F2: the current cell when it is typed in, else the first cell of its row that is."""
        current_index = self.view.currentIndex()
        if not current_index.isValid():
            return
        editable_columns = [number for number, column in enumerate(self.columns) if column.edit_text is not None]
        if not editable_columns:
            return
        column_number = current_index.column() if current_index.column() in editable_columns else editable_columns[0]
        self.edit_cell(self.proxy_model.mapToSource(current_index).row(), column_number)

    # ----- Drag and drop of rows (`row_drag.py`) ----------------------------------------------

    def enable_row_drag(self, mime_type: str, encode_rows: Callable[[list[Row]], bytes]) -> RowDragSource:
        """Let the user drag a row out of the table, carrying `encode_rows([row])` as `mime_type`."""
        self.row_drag = RowDragSource(self.view, self.get_row_at, mime_type, encode_rows)
        return self.row_drag

    def enable_row_drop(self, mime_types: tuple[str, ...], on_drop: Callable[[QMimeData, int], None]) -> RowDropTarget:
        """Accept rows of these types, dropped between the rows: `on_drop(data, insertion position)`. When the
        table's own rows are among them (`enable_row_drag` first), Alt+↑ / Alt+↓ move the current row too."""
        self.row_drop = RowDropTarget(self.view, mime_types, on_drop)
        row_drag = getattr(self, "row_drag", None)
        if row_drag is not None and row_drag.mime_type in mime_types:
            self.row_keyboard_move = RowKeyboardMove(self.view, self.get_row_at, row_drag, self.row_drop)
        return self.row_drop

    # ----- What every table does (`table_behavior.py`) ------------------------------------

    @property
    def add_row_actions(self) -> RowMenuExtender | None:
        """The owner's actions in a row's right-click menu (after the re-assign lists)."""
        return self.behavior.add_row_actions

    @add_row_actions.setter
    def add_row_actions(self, add_row_actions: RowMenuExtender | None) -> None:
        self.behavior.add_row_actions = add_row_actions

    @property
    def choice_menu(self) -> QMenu | None:
        """The list opened by the last click on a re-assign cell."""
        return self.behavior.choice_menu

    def fit_columns(self) -> None:
        """Fit the columns' widths to their content."""
        self.behavior.fit_columns()

    def build_choice_menu(self, choices: ColumnChoices, row: Row, parent: QWidget | None = None) -> QMenu:
        """The menu of a choice column's values for that row."""
        return self.behavior.build_choice_menu(choices, row, parent)

    def build_row_menu(self, row: Row) -> QMenu:
        """The menu of a row (right-click)."""
        return self.behavior.build_row_menu(row)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """Cmd/Ctrl+C on the table itself copies the current cell too (its view has the shortcut). F2 edits on every
        platform: Qt's own edit key is Return on macOS (which activates the row here), and an F2 the view did not use
        (its cell is not typed in) reaches the table."""
        if event.matches(QKeySequence.StandardKey.Copy):
            self.behavior.copy_current_cell()
            return
        if event.key() == Qt.Key.Key_F2:
            self._edit_current_cell()
            return
        super().keyPressEvent(event)

    def _set_column_hidden(self, column_number: int, is_hidden: bool) -> None:
        self.view.setColumnHidden(column_number, is_hidden)

    def _build_row_items(self, row: Row, insertion_order: int) -> list[QStandardItem]:
        items = [self._build_item(column, row, insertion_order) for column in self.columns]
        if self._children is not None:
            for child_order, child_row in enumerate(self._children(row)):
                items[0].appendRow(self._build_row_items(child_row, child_order))
        return items

    def _build_item(self, column: TableColumn, row: Row, insertion_order: int) -> QStandardItem:
        item = QStandardItem()
        item.setData(insertion_order, _INSERTION_ROLE)
        item.setEditable(column.edit_text is not None)
        item.setTextAlignment(column.alignment)
        self._fill_item(item, column, row)
        return item

    def _fill_item(self, item: QStandardItem, column: TableColumn, row: Row) -> None:
        """What a cell shows of its row (written again by `replace_row`)."""
        item.setText(column.text(row))
        item.setData(row, _ROW_ROLE)
        item.setData(_rank_sort_value(column.read_sort_value(row)), _SORT_ROLE)
        item.setToolTip(column.tooltip(row) if column.tooltip is not None else "")
        is_italic = column.is_italic is not None and column.is_italic(row)
        if is_italic or item.font().italic():
            item_font = QFont(item.font())
            item_font.setItalic(is_italic)
            item.setFont(item_font)
        icon = column.icon(row) if column.icon is not None else None
        item.setIcon(icon if icon is not None else QIcon())
        background, foreground = self._row_colors(row) if self._row_colors is not None else (None, None)
        item.setData(background, Qt.ItemDataRole.BackgroundRole)
        item.setData(foreground, Qt.ItemDataRole.ForegroundRole)

    def _find_proxy_index(self, row_key: Hashable) -> QModelIndex | None:
        def find_in(parent_index: QModelIndex) -> QModelIndex | None:
            for row in range(self.proxy_model.rowCount(parent_index)):
                row_index = self.proxy_model.index(row, 0, parent_index)
                if self._row_key(row_index.data(_ROW_ROLE)) == row_key:
                    return row_index
                found = find_in(row_index)
                if found is not None:
                    return found
            return None

        return find_in(QModelIndex())

    def _filter_keeping_choice(self, change_filter: Callable[[], None]) -> None:
        """Change a filter: the chosen row stays chosen when still shown, else nothing is chosen (Qt would move the
        selection to a neighbour row)."""
        chosen_key = self._row_key(self.chosen_row) if self.chosen_row is not None else None
        self._is_filling = True
        change_filter()
        if self._children is not None:
            self.view.expandAll()
        self._is_filling = False
        self.choose_row_by_key(chosen_key)

    def _set_chosen_row(self, row: Row | None) -> None:
        old_key = self._row_key(self.chosen_row) if self.chosen_row is not None else None
        new_key = self._row_key(row) if row is not None else None
        self.chosen_row = row
        if new_key != old_key:
            self.row_chosen.emit(row)

    def _on_cell_activated(self, proxy_index: QModelIndex) -> None:
        column = self.columns[proxy_index.column()]
        row = self.get_row_at(proxy_index)
        if row is not None and column.edit_text is None and column.choices is None:
            self.row_activated.emit(row)

    def _on_item_changed(self, item: QStandardItem) -> None:
        """Text typed in place: given to its column (the owner shows the rows again)."""
        if self._is_filling:
            return
        column = self.columns[item.column()]
        row = item.data(_ROW_ROLE)
        if column.edit_text is not None and row is not None and item.text() != column.text(row):
            column.edit_text(row, item.text())


class DataTree(DataTable):
    """A `DataTable` whose rows have child rows (`children(row)`), shown as a tree, expanded."""

    def __init__(
        self,
        columns: list[TableColumn],
        row_key: Callable[[Row], Hashable],
        children: Callable[[Row], list[Row]],
        parent: QWidget | None = None,
        is_multi_select: bool = False,
    ) -> None:
        super().__init__(columns, row_key, children, parent, is_multi_select=is_multi_select)


class _RowFilterModel(QSortFilterProxyModel):
    """Filters on the owner's predicate and the search text; sorts on the cells' sort values (insertion order at
    first)."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._predicate: Callable[[Row], bool] | None = None
        self._search_text = ""
        self.setRecursiveFilteringEnabled(True)  # a parent stays when one of its children is shown

    def set_row_filter(self, predicate: Callable[[Row], bool] | None) -> None:
        """Show only the rows `predicate` keeps (None: every row)."""
        self.beginFilterChange()
        self._predicate = predicate
        self.endFilterChange(QSortFilterProxyModel.Direction.Rows)

    def set_search_text(self, search_text: str) -> None:
        """Show only the rows holding that text."""
        self.beginFilterChange()
        self._search_text = search_text.strip()
        self.endFilterChange(QSortFilterProxyModel.Direction.Rows)

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex | QPersistentModelIndex) -> bool:
        source_model = self.sourceModel()
        row = source_model.index(source_row, 0, source_parent).data(_ROW_ROLE)
        if self._predicate is not None and not self._predicate(row):
            return False
        if not self._search_text:
            return True
        return any(
            is_found(self._search_text, source_model.index(source_row, column, source_parent).data() or "")
            for column in range(source_model.columnCount())
        )

    def lessThan(
        self, left_index: QModelIndex | QPersistentModelIndex, right_index: QModelIndex | QPersistentModelIndex
    ) -> bool:
        if self.sortColumn() < 0:
            return left_index.data(_INSERTION_ROLE) < right_index.data(_INSERTION_ROLE)
        return left_index.data(_SORT_ROLE) < right_index.data(_SORT_ROLE)


def _rank_sort_value(sort_value: object) -> list:
    """Numbers before texts, each compared with its own kind (never a number with a text); a tuple part by part.
    A list: what Qt gives back of a stored tuple."""
    if isinstance(sort_value, bool | int | float):
        return [0, float(sort_value)]
    if isinstance(sort_value, tuple | list):
        return [1, [_rank_sort_value(part) for part in sort_value]]
    return [2, str(sort_value)]
