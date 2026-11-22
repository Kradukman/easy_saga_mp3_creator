"""Clips whose text is close to the chosen dialog but which are not its takes: where they are, what they say, how
alike they are, which dialog they are linked to now, and Play / Link here buttons (the quick fix of a wrong or
missing link). Lines that seem to be one take once joined are one row: Link here joins them first."""

from dataclasses import dataclass

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from easy_saga.audio.time_code import format_time_code
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.spacing import SPACING_S

RUSH_COLUMN, START_COLUMN, TEXT_COLUMN, SIMILARITY_COLUMN, LINKED_TO_COLUMN, BUTTON_COLUMN = range(6)


@dataclass(frozen=True)
class SimilarClipRow:
    """One row: the lines (`first_row` to `last_row` of the rush's transcript), their passage and texts."""

    rush_path: str
    first_row: int
    last_row: int
    start_seconds: float
    end_seconds: float
    text: str
    similarity: float
    linked_label: str  # the dialog it is linked to now, "" if none


class SimilarClipsTable(QTableWidget):
    """One row per similar clip; Link here makes it a take of the chosen dialog."""

    link_here_requested = Signal(str, int, int)  # (rush path, first row, last row in its transcript)
    play_requested = Signal(str, float, float)  # (rush path, start, end seconds)

    def __init__(self) -> None:
        super().__init__(0, 6)
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.verticalHeader().setVisible(False)
        header = self.horizontalHeader()
        for column in (RUSH_COLUMN, START_COLUMN, SIMILARITY_COLUMN, LINKED_TO_COLUMN, BUTTON_COLUMN):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(TEXT_COLUMN, QHeaderView.ResizeMode.Stretch)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def set_similar_clips(self, similar_clips: list[SimilarClipRow]) -> None:
        self.setRowCount(0)
        for similar_clip in similar_clips:
            table_row = self.rowCount()
            self.insertRow(table_row)
            self.setItem(table_row, RUSH_COLUMN, QTableWidgetItem(similar_clip.rush_path.rsplit("/", 1)[-1]))
            self.setItem(table_row, START_COLUMN, QTableWidgetItem(format_time_code(similar_clip.start_seconds)))
            self.setItem(table_row, TEXT_COLUMN, QTableWidgetItem(similar_clip.text))
            self.setItem(table_row, SIMILARITY_COLUMN, QTableWidgetItem(f"{round(similar_clip.similarity * 100)} %"))
            linked_label = similar_clip.linked_label or self.tr("not linked")
            self.setItem(table_row, LINKED_TO_COLUMN, QTableWidgetItem(linked_label))
            self.setCellWidget(table_row, BUTTON_COLUMN, self._build_buttons(similar_clip))

    def retranslate(self) -> None:
        self.setHorizontalHeaderLabels(
            [self.tr("Rush"), self.tr("Start"), self.tr("Text"), self.tr("Similarity"), self.tr("Linked to"), ""]
        )

    def _build_buttons(self, similar_clip: SimilarClipRow) -> QWidget:
        """Play (the passage) and Link here (joins the lines first when there are several)."""
        play_button = QPushButton(self.tr("Play"))
        play_button.clicked.connect(
            lambda: self.play_requested.emit(
                similar_clip.rush_path, similar_clip.start_seconds, similar_clip.end_seconds
            )
        )
        link_here_button = QPushButton(self.tr("Link here"))
        if similar_clip.last_row > similar_clip.first_row:
            link_here_button.setToolTip(self.tr("Join these lines into one, then make it a take of this dialog"))
        link_here_button.clicked.connect(
            lambda: self.link_here_requested.emit(similar_clip.rush_path, similar_clip.first_row, similar_clip.last_row)
        )
        buttons = QWidget()
        buttons_layout = QHBoxLayout(buttons)
        buttons_layout.setContentsMargins(0, 0, 0, 0)
        buttons_layout.setSpacing(SPACING_S)
        buttons_layout.addWidget(play_button)
        buttons_layout.addWidget(link_here_button)
        return buttons
