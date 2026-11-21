"""Clips whose text is close to the chosen dialog but which are not its takes: where they are, what they say, which
dialog they are linked to now, and a Link here button (the quick fix of a wrong automatic link)."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QPushButton, QTableWidget, QTableWidgetItem

from easy_saga.audio.time_code import format_time_code
from easy_saga.ui.common.retranslation import follow_changes

RUSH_COLUMN, START_COLUMN, TEXT_COLUMN, LINKED_TO_COLUMN, BUTTON_COLUMN = range(5)


class SimilarClipsTable(QTableWidget):
    """One row per similar clip; Link here makes it a take of the chosen dialog."""

    link_here_requested = Signal(str, int)  # (rush path, row in its transcript)

    def __init__(self) -> None:
        super().__init__(0, 5)
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.verticalHeader().setVisible(False)
        header = self.horizontalHeader()
        for column in (RUSH_COLUMN, START_COLUMN, LINKED_TO_COLUMN, BUTTON_COLUMN):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(TEXT_COLUMN, QHeaderView.ResizeMode.Stretch)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def set_similar_clips(self, similar_clips: list[tuple[str, int, float, str, str]]) -> None:
        """Rows of (rush path, row, start seconds, text, label of the dialog it is linked to or "")."""
        self.setRowCount(0)
        for rush_path, clip_row, start_seconds, text, linked_label in similar_clips:
            table_row = self.rowCount()
            self.insertRow(table_row)
            self.setItem(table_row, RUSH_COLUMN, QTableWidgetItem(rush_path.rsplit("/", 1)[-1]))
            self.setItem(table_row, START_COLUMN, QTableWidgetItem(format_time_code(start_seconds)))
            self.setItem(table_row, TEXT_COLUMN, QTableWidgetItem(text))
            self.setItem(table_row, LINKED_TO_COLUMN, QTableWidgetItem(linked_label or self.tr("not linked")))
            link_here_button = QPushButton(self.tr("Link here"))
            link_here_button.clicked.connect(
                lambda _checked, path=rush_path, row=clip_row: self.link_here_requested.emit(path, row)
            )
            self.setCellWidget(table_row, BUTTON_COLUMN, link_here_button)

    def retranslate(self) -> None:
        self.setHorizontalHeaderLabels([self.tr("Rush"), self.tr("Start"), self.tr("Text"), self.tr("Linked to"), ""])
