"""How every table of the app behaves, whatever builds its rows: given to its view once.

`DataTable` uses it; a table with its own model (drag and drop of lines, several rows selected…) uses it too, so
all tables act alike:
- every column can be resized: those the user has not dragged are fitted to their content (each capped) after the
  rows change; a width the user dragged is kept; the last column stretches;
- re-assign: a click on a cell of a column that has a list (`choice_columns`) opens that list under the cell, and the
  row's right-click menu holds the same lists as submenus, then the owner's actions; when several rows are selected
  and the clicked one is among them, the pick goes to all of them (`list_rows_to_change`, `ColumnChoices.choose_rows`);
  a right-click outside the selection selects that row first;
- Cmd/Ctrl+C copies the current cell;
- a table with long-text columns (`is_wrappable`) has "Wrap long texts" (`text_wrap.py`) at the end of its rows' menu
  and in its header's menu: its rows grow to show their whole texts;
- a table whose texts are always wrapped (`is_always_wrapped`: an editor of long texts) wraps whatever that choice.
"""

from collections.abc import Callable

from PySide6.QtCore import QModelIndex, QObject, QPoint, Qt, QTimer
from PySide6.QtGui import QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import QAbstractItemView, QApplication, QHeaderView, QMenu, QTableView, QTreeView, QWidget

from easy_saga.ui.common.tables.table_column import SEPARATOR, ColumnChoices, Row
from easy_saga.ui.common.tables.text_wrap import (
    get_text_wrap_notifier,
    get_wrap_action_text,
    is_text_wrapped,
    set_text_wrapped,
)

RowMenuExtender = Callable[[QMenu, Row], None]  # adds the owner's actions to a row's right-click menu
DEFAULT_WIDTH_CAP = 360


class TableBehavior(QObject):
    """How every table of the app behaves (fitted widths, menus, copy, wrap), given to its view once."""

    def __init__(
        self,
        view: QTableView | QTreeView,
        get_row_at: Callable[[QModelIndex], Row | None],
        choice_columns: dict[int, ColumnChoices] | None = None,
        width_caps: dict[int, int] | None = None,
        add_row_actions: RowMenuExtender | None = None,
        copy_host: QWidget | None = None,
        has_row_menu: bool = True,
        has_long_texts: bool = False,
        is_always_wrapped: bool = False,
    ) -> None:
        """`get_row_at`: the row of a view index; `choice_columns`: the re-assign list of each column that has one;
        `copy_host`: the widget whose Cmd/Ctrl+C copies the current cell (default: the view); `has_row_menu`: False
        when the table shows its own right-click menu (holding the same re-assign lists, e.g. for several rows);
        `has_long_texts`: some columns hold long texts, which may be wrapped; `is_always_wrapped`: they always are
        (no "Wrap long texts" choice)."""
        super().__init__(view)
        self.view = view
        self._get_row_at = get_row_at
        self.choice_columns = dict(choice_columns or {})
        self._width_caps = dict(width_caps or {})
        self.add_row_actions = add_row_actions
        self.choice_menu: QMenu | None = None  # the last list opened by a click on a cell
        self.row_menu: QMenu | None = None
        self._is_fitting = False
        self._user_sized_columns: set[int] = set()
        header = self.get_header()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)  # the user resizes every column
        header.setStretchLastSection(True)
        header.sectionResized.connect(self._on_section_resized)
        self._fit_timer = QTimer(self)  # fitted once after a batch of changes, not at each row
        self._fit_timer.setSingleShot(True)
        self._fit_timer.setInterval(0)
        self._fit_timer.timeout.connect(self.fit_columns)
        view.clicked.connect(self._open_choice_list)
        if has_row_menu:
            view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            view.customContextMenuRequested.connect(self._show_row_menu)
        copy_shortcut = QShortcut(QKeySequence(QKeySequence.StandardKey.Copy), copy_host or view)
        copy_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        copy_shortcut.activated.connect(self.copy_current_cell)
        self._set_up_wrapping(has_long_texts, is_always_wrapped)
        self.follow_model()

    def _set_up_wrapping(self, has_long_texts: bool, is_always_wrapped: bool) -> None:
        """Always wrapped, or wrapped as the user chose for every table (in the menus)."""
        self.has_long_texts = has_long_texts and not is_always_wrapped  # the user's choice: offered in the menus
        self.is_always_wrapped = is_always_wrapped
        if is_always_wrapped:
            self.view.setWordWrap(True)
        elif has_long_texts:
            header = self.get_header()
            header.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            header.customContextMenuRequested.connect(self._show_header_menu)
            get_text_wrap_notifier().wrap_changed.connect(self._apply_text_wrap)
            self._apply_text_wrap(is_text_wrapped())

    def follow_model(self) -> None:
        """Fit the columns again when the view's model changes its rows (call after a new model is set)."""
        model = self.view.model()
        if model is None:
            return
        for rows_signal in (model.modelReset, model.rowsInserted, model.layoutChanged, model.dataChanged):
            rows_signal.connect(self.schedule_fit)

    def schedule_fit(self, *_arguments: object) -> None:
        """Fit the columns soon, once for several changes."""
        self._fit_timer.start()

    def fit_columns(self) -> None:
        """The columns the user has not resized, fitted to their content (each capped)."""
        header = self.get_header()
        self._is_fitting = True
        for column_number in range(header.count()):
            if column_number in self._user_sized_columns or self.view.isColumnHidden(column_number):
                continue
            if self._is_wrapped_last_column(column_number):
                continue  # it takes the room left (stretched) and its text wraps there, never a horizontal scroll
            self.view.resizeColumnToContents(column_number)
            width_cap = self._width_caps.get(column_number, DEFAULT_WIDTH_CAP)
            header.resizeSection(column_number, min(header.sectionSize(column_number), width_cap))
        self._is_fitting = False
        self._fit_wrapped_rows()

    def get_header(self) -> QHeaderView:
        """The view's column header."""
        return self.view.header() if isinstance(self.view, QTreeView) else self.view.horizontalHeader()

    def build_choice_menu(self, choices: ColumnChoices, row: Row, parent: QWidget | None = None) -> QMenu:
        """A column's re-assign list for this row: picking an entry calls `choices.choose(row, value)` (or
        `choices.choose_rows` with the rows to change)."""
        choice_menu = QMenu(choices.title(), parent or self.view)
        choice_menu.setToolTipsVisible(True)
        for choice in choices.list_choices(row):
            if choice is SEPARATOR:
                choice_menu.addSeparator()
                continue
            choice_action = choice_menu.addAction(choice.text)
            if choice.icon is not None and not choice.icon.isNull():
                choice_action.setIcon(choice.icon)
                if choice.is_current:  # a menu draws the icon in place of the check mark: bold instead
                    bold_font = QFont(choice_action.font())
                    bold_font.setBold(True)
                    choice_action.setFont(bold_font)
            else:
                choice_action.setCheckable(True)
                choice_action.setChecked(choice.is_current)
            choice_action.setEnabled(choice.is_enabled)
            choice_action.setToolTip(choice.tooltip)
            choice_action.triggered.connect(lambda _checked, value=choice.value: self._choose(choices, row, value))
        return choice_menu

    def list_selected_rows(self) -> list[Row]:
        """The selected rows, in the shown order."""
        selected_indexes = sorted(self.view.selectionModel().selectedRows(), key=lambda index: index.row())
        selected_rows = [self._get_row_at(index) for index in selected_indexes]
        return [row for row in selected_rows if row is not None]

    def list_rows_to_change(self, clicked_row: Row) -> list[Row]:
        """The rows an action on `clicked_row` changes: the selected rows when it is among them, else it alone."""
        selected_rows = self.list_selected_rows()
        if any(selected_row is clicked_row or selected_row == clicked_row for selected_row in selected_rows):
            return selected_rows
        return [clicked_row]

    def _choose(self, choices: ColumnChoices, row: Row, value: object) -> None:
        if choices.choose_rows is not None:
            choices.choose_rows(self.list_rows_to_change(row), value)
        else:
            choices.choose(row, value)

    def build_row_menu(self, row: Row) -> QMenu:
        """A row's right-click menu: each re-assign list (in column order), then the owner's actions."""
        row_menu = QMenu(self.view)
        row_menu.setToolTipsVisible(True)
        for column_number in sorted(self.choice_columns):
            choice_menu = self.build_choice_menu(self.choice_columns[column_number], row, row_menu)
            if not self.view.isColumnHidden(column_number) and choice_menu.actions():
                row_menu.addMenu(choice_menu)
        if self.add_row_actions is not None:
            if row_menu.actions():
                row_menu.addSeparator()
            self.add_row_actions(row_menu, row)
        if self.has_long_texts:
            if row_menu.actions():
                row_menu.addSeparator()
            self.add_wrap_action(row_menu)
        return row_menu

    def add_wrap_action(self, menu: QMenu) -> None:
        """The checkable "Wrap long texts" (one choice for every table)."""
        wrap_action = menu.addAction(get_wrap_action_text())
        wrap_action.setCheckable(True)
        wrap_action.setChecked(is_text_wrapped())
        wrap_action.toggled.connect(set_text_wrapped)

    def build_header_menu(self) -> QMenu:
        """The menu of the column header: wrap long texts."""
        header_menu = QMenu(self.view)
        self.add_wrap_action(header_menu)
        return header_menu

    def copy_current_cell(self) -> None:
        """Copy the current cell's text."""
        if self.view.currentIndex().isValid():
            QApplication.clipboard().setText(str(self.view.currentIndex().data() or ""))

    def _open_choice_list(self, index: QModelIndex) -> None:
        """A click on a re-assign cell opens its list under the cell."""
        choices = self.choice_columns.get(index.column())
        row = self._get_row_at(index)
        if choices is None or row is None:
            return
        self.choice_menu = self.build_choice_menu(choices, row)
        if not self.choice_menu.actions():  # nothing to pick for this row (e.g. a line nobody says)
            self.choice_menu.deleteLater()
            self.choice_menu = None
            return
        self.choice_menu.aboutToHide.connect(self.choice_menu.deleteLater)
        cell_rect = self.view.visualRect(index)
        self.choice_menu.popup(self.view.viewport().mapToGlobal(cell_rect.bottomLeft()))

    def _show_row_menu(self, position: QPoint) -> None:
        clicked_index = self.view.indexAt(position)
        row = self._get_row_at(clicked_index)
        if row is None:
            return
        if not self.view.selectionModel().isRowSelected(clicked_index.row(), clicked_index.parent()):
            self.view.setCurrentIndex(clicked_index)  # the menu acts on what is shown selected
        self.row_menu = self.build_row_menu(row)
        self.row_menu.aboutToHide.connect(self.row_menu.deleteLater)
        if self.row_menu.actions():
            self.row_menu.popup(self.view.viewport().mapToGlobal(position))

    def _show_header_menu(self, position: QPoint) -> None:
        self.header_menu = self.build_header_menu()
        self.header_menu.aboutToHide.connect(self.header_menu.deleteLater)
        self.header_menu.popup(self.get_header().mapToGlobal(position))

    def _apply_text_wrap(self, is_wrapped: bool) -> None:
        """Wrapped: the rows as high as their texts; else one line each, a long text ending with "…"."""
        self.view.setWordWrap(is_wrapped)
        if not isinstance(self.view, QTableView):
            return
        if is_wrapped:
            self.view.resizeRowsToContents()
        else:  # every row back to the table's usual height
            usual_height = self.view.verticalHeader().defaultSectionSize()
            for row_number in range(self.view.model().rowCount() if self.view.model() else 0):
                self.view.setRowHeight(row_number, usual_height)

    def _fit_wrapped_rows(self) -> None:
        """After the rows or the widths changed: wrapped rows fitted to their texts again."""
        if self._can_wrap() and self.view.wordWrap() and isinstance(self.view, QTableView):
            self.view.resizeRowsToContents()

    def _on_section_resized(self, column_number: int, _old_size: int, _new_size: int) -> None:
        """A width the user dragged is kept (the last column only stretches: not a choice of the user)."""
        if not self._is_fitting and column_number < self.get_header().count() - 1:
            self._user_sized_columns.add(column_number)
        if not self._is_fitting and self._can_wrap() and self.view.wordWrap():
            self._fit_timer.start()  # a narrower column, higher rows: fitted once the drag pauses

    def _is_wrapped_last_column(self, column_number: int) -> bool:
        header = self.get_header()
        is_last = column_number == header.logicalIndex(header.count() - 1)
        return is_last and header.stretchLastSection() and self._can_wrap() and self.view.wordWrap()

    def _can_wrap(self) -> bool:
        return self.has_long_texts or self.is_always_wrapped


def configure_table_view(view: QAbstractItemView) -> None:
    """The common look of a table's view: whole rows, alternating colors, sortable by its headers."""
    view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    view.setAlternatingRowColors(True)
    view.setSortingEnabled(True)


def attach_table_behavior(
    view: QTableView | QTreeView, get_row_at: Callable[[QModelIndex], Row | None] | None = None, **options: object
) -> TableBehavior:
    """The look and behavior of every table, for a view with its own model (set before): whole rows, alternating
    colors, sortable, resizable columns, Cmd/Ctrl+C, and the re-assign lists given in `options`
    (`choice_columns`, `width_caps`, `add_row_actions`, `has_row_menu`)."""
    configure_table_view(view)
    if "has_row_menu" not in options and not options.get("choice_columns") and not options.get("add_row_actions"):
        options["has_row_menu"] = False  # nothing to put in it: the view keeps its own menu, if any
    return TableBehavior(view, get_row_at or (lambda _index: None), **options)
