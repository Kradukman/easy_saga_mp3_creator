"""Clips whose text is close to the chosen dialog but which are not its takes: where they are, what they say, how
alike they are, which dialog they are linked to now, and Play / Link here (the quick fix of a wrong or missing link),
as buttons on each row and in its right-click menu. Lines that seem to be one take once joined are one row: Link
here joins them first. A `DataTable` (`ui/common/tables/`): resizable columns, sortable, Cmd/Ctrl+C."""

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QMenu, QPushButton, QWidget

from easy_saga.audio.time_code import format_time_code
from easy_saga.ui.common.tables.data_table import DataTable
from easy_saga.ui.common.tables.table_column import TableColumn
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


class SimilarClipsTable(DataTable):
    """One row per similar clip; Link here makes it a take of the chosen dialog."""

    link_here_requested = Signal(str, int, int)  # (rush path, first row, last row in its transcript)
    play_requested = Signal(str, float, float)  # (rush path, start, end seconds)

    def __init__(self) -> None:
        super().__init__(self._build_columns(), lambda clip: (clip.rush_path, clip.first_row, clip.last_row))
        self.add_row_actions = self._add_clip_actions

    def set_similar_clips(self, similar_clips: list[SimilarClipRow]) -> None:
        """Show the clips, each row with its Play and Link here buttons."""
        self.set_rows(similar_clips)
        for row in range(self.proxy_model.rowCount()):  # the buttons: the visible way to Play / Link here
            button_index = self.proxy_model.index(row, BUTTON_COLUMN)
            self.view.setIndexWidget(button_index, self._build_buttons(self.get_row_at(button_index)))

    def get_row_buttons(self, row: int) -> QWidget | None:
        """The Play / Link here buttons of a shown row."""
        return self.view.indexWidget(self.proxy_model.index(row, BUTTON_COLUMN))

    def _build_columns(self) -> list[TableColumn]:
        return [
            TableColumn(lambda: self.tr("Rush"), lambda clip: Path(clip.rush_path).name),
            TableColumn(
                lambda: self.tr("Start"),
                lambda clip: format_time_code(clip.start_seconds),
                sort_value=lambda clip: clip.start_seconds,
            ),
            TableColumn(lambda: self.tr("Text"), lambda clip: clip.text, width_cap=420),
            TableColumn(
                lambda: self.tr("Similarity"),
                lambda clip: f"{round(clip.similarity * 100)} %",
                sort_value=lambda clip: clip.similarity,
                alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            ),
            TableColumn(lambda: self.tr("Linked to"), lambda clip: clip.linked_label or self.tr("not linked")),
            TableColumn(lambda: "", lambda clip: "", sort_value=lambda clip: 0, width_cap=220),
        ]

    def _add_clip_actions(self, clip_menu: QMenu, clip: SimilarClipRow) -> None:
        clip_menu.addAction(self.tr("Play"), lambda: self._play(clip))
        link_here_action = clip_menu.addAction(self.tr("Link here"), lambda: self._link_here(clip))
        link_here_action.setToolTip(self._describe_link_here(clip))

    def _build_buttons(self, clip: SimilarClipRow) -> QWidget:
        """Play (the passage) and Link here (joins the lines first when there are several)."""
        play_button = QPushButton(self.tr("Play"))
        play_button.clicked.connect(lambda: self._play(clip))
        link_here_button = QPushButton(self.tr("Link here"))
        link_here_button.setToolTip(self._describe_link_here(clip))
        link_here_button.clicked.connect(lambda: self._link_here(clip))
        buttons = QWidget()
        buttons_layout = QHBoxLayout(buttons)
        buttons_layout.setContentsMargins(0, 0, 0, 0)
        buttons_layout.setSpacing(SPACING_S)
        buttons_layout.addWidget(play_button)
        buttons_layout.addWidget(link_here_button)
        return buttons

    def _describe_link_here(self, clip: SimilarClipRow) -> str:
        if clip.last_row > clip.first_row:
            return self.tr("Join these lines into one, then make it a take of this dialog")
        return ""

    def _play(self, clip: SimilarClipRow) -> None:
        self.play_requested.emit(clip.rush_path, clip.start_seconds, clip.end_seconds)

    def _link_here(self, clip: SimilarClipRow) -> None:
        self.link_here_requested.emit(clip.rush_path, clip.first_row, clip.last_row)
