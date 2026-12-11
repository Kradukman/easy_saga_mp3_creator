"""Searching a list, the same everywhere: the search field (a clear button, Esc empties it) and the filtering.

A search ignores case and accents ("elise" finds "Élise", "coeur" finds "cœur", `core/common/text_folding.py`):
- `filter_list_items`: a `QListWidget` shows only the items containing the search;
- `filter_table_rows`: a `QTableWidget` shows only the rows whose cell of a column contains it;
- `SearchProxyModel`: a model/view list (tree or table) keeps the rows containing it in a column (or any column);
  `is_recursive`: a parent stays when one of its children matches.
`DataTable` searches the same way (`set_search_text`).
"""

from PySide6.QtCore import QModelIndex, QObject, QPersistentModelIndex, QSortFilterProxyModel, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QLineEdit, QListWidget, QTableWidget, QWidget

from easy_saga.core.common.text_folding import fold_text


class SearchField(QLineEdit):
    """One-line search text; the owner filters its list on `textChanged`."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setClearButtonEnabled(True)

    def setPlaceholderText(self, text: str) -> None:
        """The hint in the empty field is also its name for screen readers ("Search a scene")."""
        super().setPlaceholderText(text)
        self.setAccessibleName(text)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape and self.text():
            self.clear()
            return
        super().keyPressEvent(event)


def is_found(search_text: str, text: str) -> bool:
    """`text` contains the search, ignoring case and accents (an empty search finds everything)."""
    return fold_text(search_text.strip()) in fold_text(text)


def filter_list_items(list_widget: QListWidget, search_text: str) -> None:
    """Show only the items containing the search."""
    for row in range(list_widget.count()):
        list_item = list_widget.item(row)
        list_item.setHidden(not is_found(search_text, list_item.text()))


def filter_table_rows(table: QTableWidget, search_text: str, column: int) -> None:
    """Show only the rows whose cell of `column` contains the search."""
    for row in range(table.rowCount()):
        cell = table.item(row, column)
        table.setRowHidden(row, not is_found(search_text, cell.text() if cell is not None else ""))


class SearchProxyModel(QSortFilterProxyModel):
    """Keeps the rows containing the search in `filter_column` (-1: any column); sorts like any proxy."""

    def __init__(self, parent: QObject, filter_column: int = -1, is_recursive: bool = False) -> None:
        super().__init__(parent)
        self._filter_column = filter_column
        self._search_text = ""
        self.setRecursiveFilteringEnabled(is_recursive)

    def set_search_text(self, search_text: str) -> None:
        """Filter the rows on that text."""
        self.beginFilterChange()
        self._search_text = search_text
        self.endFilterChange(QSortFilterProxyModel.Direction.Rows)

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex | QPersistentModelIndex) -> bool:
        if not self._search_text.strip():
            return True
        source_model = self.sourceModel()
        columns = range(source_model.columnCount(source_parent)) if self._filter_column < 0 else [self._filter_column]
        return any(
            is_found(self._search_text, str(source_model.index(source_row, column, source_parent).data() or ""))
            for column in columns
        )
