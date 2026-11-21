"""The transcript of a rush as a short scrolling list: one line per segment, "00:01:02  text".

A click on a line (or Enter, or a double-click) asks to go there; the line being played is highlighted.
"""

import bisect

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QAbstractItemView, QListWidget, QListWidgetItem

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.audio.time_code import format_time_code

_VISIBLE_LINES = 6
_LINE_PADDING = 6  # vertical room around each line (pixels)


class RushTranscriptView(QListWidget):
    """The timed lines of one rush."""

    segment_clicked = Signal(float)  # start of the clicked line (seconds)

    def __init__(self) -> None:
        super().__init__()
        self._segment_starts: list[float] = []
        self._highlighted_row = -1
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setWordWrap(True)
        self.setFixedHeight(_VISIBLE_LINES * (self.fontMetrics().lineSpacing() + _LINE_PADDING))
        self.itemClicked.connect(self._on_item_clicked)
        self.itemActivated.connect(self._on_item_clicked)  # Enter or a double-click

    def set_segments(self, segments: tuple[SubtitleSegment, ...]) -> None:
        self.clear()
        self._segment_starts = []
        self._highlighted_row = -1
        for segment in segments:
            self.add_segment(segment)

    def add_segment(self, segment: SubtitleSegment) -> None:
        """One more line, at the end (a line found while the rush is still transcribed)."""
        line_item = QListWidgetItem(f"{_format_short_time(segment.start_seconds)}  {segment.text}")
        line_item.setData(Qt.ItemDataRole.UserRole, segment.start_seconds)
        self.addItem(line_item)
        self._segment_starts.append(segment.start_seconds)

    def highlight_time(self, seconds: float) -> None:
        """Select the line being played (the last one starting at or before `seconds`)."""
        row = bisect.bisect_right(self._segment_starts, seconds) - 1
        if row == self._highlighted_row:
            return
        self._highlighted_row = row
        if row < 0:
            self.clearSelection()
            return
        self.setCurrentRow(row)
        self.scrollToItem(self.item(row), QAbstractItemView.ScrollHint.EnsureVisible)

    def _on_item_clicked(self, line_item: QListWidgetItem) -> None:
        self.segment_clicked.emit(float(line_item.data(Qt.ItemDataRole.UserRole)))


def _format_short_time(seconds: float) -> str:
    """hh:mm:ss: a line's start, without milliseconds."""
    whole_seconds_code, _milliseconds = format_time_code(seconds).split(".")
    return whole_seconds_code
