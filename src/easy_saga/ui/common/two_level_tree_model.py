"""A Qt tree model of two levels: top rows (e.g. characters), each with child rows (e.g. its recording setups).

`TwoLevelTreeModel` does the tree plumbing (`index`, `parent`, `rowCount`); a subclass gives the row counts
(`count_top_rows`, `count_child_rows`), the columns and the data. A top row's index has the internal id 0;
a child row's index keeps its top row + 1.
"""

from PySide6.QtCore import QAbstractItemModel, QModelIndex, QPersistentModelIndex

ModelIndex = QModelIndex | QPersistentModelIndex
_TOP_ROW_INTERNAL_ID = 0


class TwoLevelTreeModel(QAbstractItemModel):
    """A Qt tree model of two levels: top rows, each with child rows; subclasses give the counts and the data."""

    def count_top_rows(self) -> int:
        """The number of top rows."""
        raise NotImplementedError

    def count_child_rows(self, top_row: int) -> int:
        """The number of child rows of a top row."""
        raise NotImplementedError

    @staticmethod
    def is_top_row(index: ModelIndex) -> bool:
        """True for a top row (and for the invalid root index)."""
        return index.internalId() == _TOP_ROW_INTERNAL_ID

    @staticmethod
    def get_top_row(index: ModelIndex) -> int:
        """The top row of an index: its own row, or its parent's row for a child row."""
        return index.row() if TwoLevelTreeModel.is_top_row(index) else index.internalId() - 1

    def index(self, row: int, column: int, parent: ModelIndex = QModelIndex()) -> QModelIndex:
        if not self.hasIndex(row, column, parent):
            return QModelIndex()
        if not parent.isValid():
            return self.createIndex(row, column, _TOP_ROW_INTERNAL_ID)
        return self.createIndex(row, column, parent.row() + 1)

    def parent(self, index: ModelIndex = QModelIndex()) -> QModelIndex:
        if not index.isValid() or self.is_top_row(index):
            return QModelIndex()
        return self.createIndex(index.internalId() - 1, 0, _TOP_ROW_INTERNAL_ID)

    def rowCount(self, parent: ModelIndex = QModelIndex()) -> int:
        if not parent.isValid():
            return self.count_top_rows()
        if not self.is_top_row(parent):
            return 0  # child rows have no children
        return self.count_child_rows(parent.row())
