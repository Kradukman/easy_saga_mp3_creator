"""The transcript of a rush as a short scrolling table: Start | End | Text, one row per line.

A click on a row (or Enter, or a double-click on its times) asks to go there; the row being played is highlighted.
The text can be corrected (F2, or a double-click on it, or Return on macOS); a right-click offers to edit or delete
the line.
"""

import bisect

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QMenu, QTableWidget, QTableWidgetItem

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.audio.time_code import format_time_code
from easy_saga.ui.common.retranslation import follow_changes

START_COLUMN, END_COLUMN, TEXT_COLUMN = range(3)
_VISIBLE_ROWS = 6
_ROW_PADDING = 6  # vertical room around each row (pixels)


class RushTranscriptView(QTableWidget):
    """The timed lines of one rush; only their text can be edited here."""

    segment_clicked = Signal(float)  # start of the clicked line (seconds)
    text_edited = Signal(int, str)  # (row, new text)
    delete_requested = Signal(int)  # row

    def __init__(self) -> None:
        super().__init__(0, 3)
        self._segment_starts: list[float] = []
        self._highlighted_row = -1
        self._is_filling = False  # rows written by the code are not the user's edits
        self._set_up_table()
        self.cellClicked.connect(self._on_cell_clicked)
        self.itemActivated.connect(self._on_item_activated)
        self.itemChanged.connect(self._on_item_changed)
        self.customContextMenuRequested.connect(self._show_row_menu)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def set_segments(self, segments: tuple[SubtitleSegment, ...]) -> None:
        self.setRowCount(0)
        self._segment_starts = []
        self._highlighted_row = -1
        for segment in segments:
            self.add_segment(segment)

    def add_segment(self, segment: SubtitleSegment) -> None:
        """One more row, at the end (a line found while the rush is still transcribed)."""
        row = self.rowCount()
        self._is_filling = True
        self.insertRow(row)
        self.setItem(row, START_COLUMN, _build_time_item(segment.start_seconds))
        self.setItem(row, END_COLUMN, _build_time_item(segment.end_seconds))
        self.setItem(row, TEXT_COLUMN, QTableWidgetItem(segment.text))
        self._is_filling = False
        self._segment_starts.append(segment.start_seconds)

    def edit_text(self, row: int) -> None:
        """Open the row's text for typing (a new hand-made line, or Edit text)."""
        text_item = self.item(row, TEXT_COLUMN)
        self.setCurrentItem(text_item)
        self.scrollToItem(text_item)
        self.editItem(text_item)

    def highlight_time(self, seconds: float) -> None:
        """Select the row being played (the last one starting at or before `seconds`)."""
        row = bisect.bisect_right(self._segment_starts, seconds) - 1
        if row == self._highlighted_row or self.state() == QAbstractItemView.State.EditingState:
            return
        self._highlighted_row = row
        if row < 0:
            self.clearSelection()
            return
        self.selectRow(row)
        self.scrollToItem(self.item(row, START_COLUMN), QAbstractItemView.ScrollHint.EnsureVisible)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """F2 edits the text of the current row on every platform (Qt's own edit key is Return on macOS)."""
        if event.key() == Qt.Key.Key_F2 and self.currentRow() >= 0:
            self.edit_text(self.currentRow())
            return
        super().keyPressEvent(event)

    def retranslate(self) -> None:
        self.setHorizontalHeaderLabels([self.tr("Start"), self.tr("End"), self.tr("Text")])

    def _set_up_table(self) -> None:
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.EditKeyPressed | QAbstractItemView.EditTrigger.DoubleClicked)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.setWordWrap(True)
        self.verticalHeader().setVisible(False)
        row_height = self.fontMetrics().lineSpacing() + _ROW_PADDING
        self.verticalHeader().setDefaultSectionSize(row_height)
        header = self.horizontalHeader()
        header.setSectionResizeMode(START_COLUMN, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(END_COLUMN, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(TEXT_COLUMN, QHeaderView.ResizeMode.Stretch)
        self.setFixedHeight((_VISIBLE_ROWS + 1) * row_height + 2 * self.frameWidth())

    def _get_row_start(self, row: int) -> float:
        return float(self.item(row, START_COLUMN).data(Qt.ItemDataRole.UserRole))

    def _on_cell_clicked(self, row: int, _column: int) -> None:
        self.segment_clicked.emit(self._get_row_start(row))

    def _on_item_activated(self, activated_item: QTableWidgetItem) -> None:
        """Enter, or a double-click on the times (a double-click on the text edits it)."""
        if activated_item.column() != TEXT_COLUMN:
            self.segment_clicked.emit(self._get_row_start(activated_item.row()))

    def _on_item_changed(self, changed_item: QTableWidgetItem) -> None:
        if not self._is_filling and changed_item.column() == TEXT_COLUMN:
            self.text_edited.emit(changed_item.row(), changed_item.text())

    def _show_row_menu(self, menu_position: QPoint) -> None:
        row = self.rowAt(menu_position.y())
        if row < 0:
            return
        row_menu = QMenu(self)
        row_menu.addAction(self.tr("Edit text"), lambda: self.edit_text(row))
        row_menu.addAction(self.tr("Delete line"), lambda: self.delete_requested.emit(row))
        row_menu.exec(self.viewport().mapToGlobal(menu_position))
        row_menu.deleteLater()


def _build_time_item(seconds: float) -> QTableWidgetItem:
    """A time cell: shown as hh:mm:ss.mmm, its seconds kept, not editable."""
    time_item = QTableWidgetItem(format_time_code(seconds))
    time_item.setData(Qt.ItemDataRole.UserRole, seconds)
    time_item.setFlags(time_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
    return time_item
