"""The transcript of a rush as a short scrolling table: Start | End | Text | Voice | Kind | Dialog, one row per clip.

A `DataTable` (`ui/common/tables/`), like every table of the app: resizable columns, Cmd/Ctrl+C copies the current
cell. A click on a row (or Enter, or a double-click on its times) asks to go there; the row being played is chosen.
The text can be corrected in place (F2, or a double-click on it, or Return on macOS). Re-assign, as everywhere: a
click on the Kind cell opens the kinds (color dots), a click on the Voice cell the voices; both lists are also in the
right-click menu, with: copy the time codes or the line, edit or delete the line, join it with the next one or split
it at the playhead, link it to a script dialog or unlink it. A kind or a dialog found automatically is in italics.
The Voice column shows once the rush's voices are found; the clips of a voice set aside are greyed, their kind
"Outtake". Consecutive lines that seem to be one take (the speech to text cut a dialog) share a tinted background and
a tooltip that says which dialog: two such groups side by side alternate two tints.
"""

import bisect
from collections.abc import Callable
from dataclasses import dataclass, replace

from PySide6.QtCore import QModelIndex, Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent, QKeySequence, QPalette, QShortcut, QStandardItem
from PySide6.QtWidgets import QAbstractItemView, QApplication, QMenu

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.audio.time_code import format_time_code
from easy_saga.core.episode.rushes.rush_transcript import TakeKind
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.tables.data_table import DataTable
from easy_saga.ui.common.tables.table_column import Choice, ColumnChoices, TableColumn
from easy_saga.ui.common.take_colors import get_take_colors_notifier
from easy_saga.ui.common.take_kind_presentation import (
    get_take_kind_icon,
    get_take_kind_name,
    list_kind_choices,
)
from easy_saga.ui.common.theme.active_theme import current_tokens

START_COLUMN, END_COLUMN, TEXT_COLUMN, VOICE_COLUMN, KIND_COLUMN, DIALOG_COLUMN = range(6)
_VISIBLE_ROWS = 6
_ROW_PADDING = 6  # vertical room around each row (pixels)


@dataclass(frozen=True)
class TranscriptRow:
    """One clip as the table shows it (`row`: its place in the transcript, the row's key)."""

    row: int
    start_seconds: float
    end_seconds: float
    text: str
    voice: int | None = None
    kind: TakeKind | None = None
    is_kind_automatic: bool = False
    dialog_label: str = ""
    is_link_automatic: bool = False
    is_outtake: bool = False
    kind_reason: str = ""
    split_tint: QColor | None = None  # a group of lines that seem to be one take
    split_tooltip: str = ""

    @property
    def is_set_aside_by_voice(self) -> bool:
        """True when the clip is set aside because of its voice (not by the user)."""
        return self.is_outtake and (self.is_kind_automatic or self.kind is None)

    @property
    def shown_kind(self) -> TakeKind | None:
        """Set aside by its voice, a clip reads "Outtake" (in italics)."""
        return TakeKind.OUTTAKE if self.is_set_aside_by_voice else self.kind


class RushTranscriptView(DataTable):
    """The timed lines of one rush; their text, kind and voice can be changed here."""

    segment_clicked = Signal(float)  # start of the clicked line (seconds)
    text_edited = Signal(int, str)  # (row, new text)
    delete_requested = Signal(int)  # row
    kind_chosen = Signal(int, object)  # (row, TakeKind or None)
    link_requested = Signal(int)  # row: "Link to a dialog…"
    unlink_requested = Signal(int)  # row
    dialog_open_requested = Signal(int)  # row: its dialog shown in the script (a double-click on the Dialog cell)
    join_requested = Signal(int)  # row: "Join with the next line"
    split_requested = Signal(int)  # row: "Split at the playhead"
    voice_chosen = Signal(int, int)  # (row, voice): "Voice ▸ Voice 2"

    def __init__(self) -> None:
        self._voices: tuple[int, ...] = ()
        self._outtake_voices: frozenset[int] = frozenset()
        self._segment_starts: list[float] = []
        self._highlighted_row = -1
        self._split_takes: list[tuple[int, int, str]] = []  # (first row, last row, tooltip)
        self._can_split: Callable[[int], bool] = lambda _row: False  # is the playhead inside this row's clip?
        super().__init__(self._build_columns(), lambda line: line.row, row_colors=self._get_row_colors)
        self.add_row_actions = self._add_line_actions
        self.view.clicked.connect(self._on_cell_clicked_to_seek)
        self.view.activated.connect(self._on_cell_activated_in_transcript)
        self.view.doubleClicked.connect(self._on_cell_activated_in_transcript)
        row_height = self.fontMetrics().lineSpacing() + _ROW_PADDING
        self.view.verticalHeader().setDefaultSectionSize(row_height)
        self.setFixedHeight((_VISIBLE_ROWS + 1) * row_height + 2 * self.view.frameWidth())
        # F2 edits the text on every platform (Qt's own edit key is Return on macOS).
        edit_shortcut = QShortcut(QKeySequence(Qt.Key.Key_F2), self)
        edit_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        edit_shortcut.activated.connect(self._edit_current_text)
        follow_changes(self, on_palette_change=self._paint_split_takes)
        get_take_colors_notifier().colors_changed.connect(self.view.viewport().update)  # the kinds' dots

    @property
    def kind_menu(self) -> QMenu | None:
        """The kinds' list opened by the last click on a Kind cell."""
        return self.choice_menu

    # ----- Rows -------------------------------------------------------------------------

    def set_segments(self, segments: tuple[SubtitleSegment, ...]) -> None:
        """Show the transcript's lines, one row each."""
        self._highlighted_row = -1
        self._split_takes = []  # the rows are new
        self._segment_starts = [segment.start_seconds for segment in segments]
        self.set_rows(
            [
                TranscriptRow(row, segment.start_seconds, segment.end_seconds, segment.text)
                for row, segment in enumerate(segments)
            ]
        )

    def add_segment(self, segment: SubtitleSegment) -> None:
        """One more row, at the end (a line found while the rush is still transcribed)."""
        self._segment_starts.append(segment.start_seconds)
        self.append_row(TranscriptRow(len(self.rows), segment.start_seconds, segment.end_seconds, segment.text))

    def set_row_marks(
        self,
        row: int,
        take_kind: TakeKind | None,
        is_kind_automatic: bool,
        dialog_label: str,
        is_link_automatic: bool,
        voice: int | None = None,
        is_outtake: bool = False,
        kind_reason: str = "",
    ) -> None:
        """Show what the clip on `row` is: its voice, its kind and its dialog (automatic ones in italics). A clip set
        aside (by its kind, or its voice) is greyed and has no dialog; set aside by its voice, its kind reads
        "Outtake" in italics. `kind_reason`: why the kind was found (the Kind cell's tooltip)."""
        marked_line = replace(
            self.rows[row],
            voice=voice,
            kind=take_kind,
            is_kind_automatic=is_kind_automatic,
            dialog_label="" if is_outtake else dialog_label,
            is_link_automatic=is_link_automatic,
            is_outtake=is_outtake,
            kind_reason=kind_reason,
        )
        self.replace_row(marked_line)

    def set_split_takes(self, split_takes: list[tuple[int, int, str]]) -> None:
        """The groups of lines that seem to be one take: (first row, last row, tooltip)."""
        self._split_takes = [split_take for split_take in split_takes if split_take[1] < len(self.rows)]
        self._paint_split_takes()

    def set_voices(self, voices: tuple[int, ...], outtake_voices: frozenset[int]) -> None:
        """The rush's voices (none until they are found: the Voice column is hidden) and those set aside."""
        self._voices = voices
        self._outtake_voices = outtake_voices
        self.refresh_hidden_columns()

    def set_split_checker(self, can_split: Callable[[int], bool]) -> None:
        """Tells whether "Split at the playhead" can cut a row (the playhead is inside its clip)."""
        self._can_split = can_split

    # ----- What the panel asks ----------------------------------------------------------

    def item(self, row: int, column: int) -> QStandardItem:
        """The cell of a transcript row (its text, tooltip, font…), whatever the sort."""
        return self.get_source_item(row, column)

    def rowCount(self) -> int:
        return len(self.rows)

    def currentRow(self) -> int:
        return self.chosen_row.row if self.chosen_row is not None else -1

    def isColumnHidden(self, column: int) -> bool:
        return self.view.isColumnHidden(column)

    def select_row(self, row: int) -> None:
        """Choose a row and show it."""
        self.choose_row_by_key(row)
        self.view.scrollTo(self.view.currentIndex(), QAbstractItemView.ScrollHint.EnsureVisible)

    def get_cell_index(self, row: int, column: int) -> QModelIndex:
        """The view's index of a transcript row's cell (for clicks)."""
        return self.proxy_model.mapFromSource(self.model.index(row, column))

    def edit_text(self, row: int) -> None:
        """Open the row's text for typing (a new hand-made line, or Edit text)."""
        text_index = self.get_cell_index(row, TEXT_COLUMN)
        self.view.setCurrentIndex(text_index)
        self.view.scrollTo(text_index)
        self.view.edit(text_index)

    def highlight_time(self, seconds: float) -> None:
        """Choose the row being played (the last one starting at or before `seconds`)."""
        row = bisect.bisect_right(self._segment_starts, seconds) - 1
        if row == self._highlighted_row or self.view.state() == QAbstractItemView.State.EditingState:
            return
        self._highlighted_row = row
        if row < 0:
            self.choose_row_by_key(None)
            return
        self.select_row(row)

    def copy_time_codes(self, row: int) -> None:
        """Copy the row's start and end times."""
        QApplication.clipboard().setText(self._get_time_codes(self.rows[row]))

    def copy_line(self, row: int) -> None:
        """Copy the row's times and text."""
        line = self.rows[row]
        QApplication.clipboard().setText(f"{self._get_time_codes(line)}  {line.text}")

    def build_row_menu(self, row: int | TranscriptRow) -> QMenu:
        """A line's right-click menu (the line or its row in the transcript)."""
        return super().build_row_menu(self.rows[row] if isinstance(row, int) else row)

    def build_kind_menu(self, row: int) -> QMenu:
        """The kinds of a clip (the same list as a click on its Kind cell)."""
        return self.build_choice_menu(self.columns[KIND_COLUMN].choices, self.rows[row])

    # ----- Inside -----------------------------------------------------------------------

    def _build_columns(self) -> list[TableColumn]:
        return [
            TableColumn(lambda: self.tr("Start"), lambda line: format_time_code(line.start_seconds),
                        sort_value=lambda line: line.start_seconds),
            TableColumn(lambda: self.tr("End"), lambda line: format_time_code(line.end_seconds),
                        sort_value=lambda line: line.end_seconds),
            TableColumn(lambda: self.tr("Text"), lambda line: line.text, tooltip=lambda line: line.split_tooltip,
                        edit_text=lambda line, text: self.text_edited.emit(line.row, text), width_cap=420,
                        is_wrappable=True),
            TableColumn(lambda: self.tr("Voice"), lambda line: str(line.voice) if line.voice is not None else "",
                        sort_value=lambda line: line.voice if line.voice is not None else -1,
                        choices=ColumnChoices(lambda: self.tr("Voice"), self._list_voice_choices,
                                              lambda line, voice: self.voice_chosen.emit(line.row, voice)),
                        is_hidden=lambda: not self._voices),
            TableColumn(lambda: self.tr("Kind"),
                        lambda line: get_take_kind_name(line.shown_kind) if line.shown_kind is not None else "",
                        tooltip=lambda line: line.kind_reason,
                        is_italic=lambda line: line.is_kind_automatic or line.is_set_aside_by_voice,
                        icon=lambda line: get_take_kind_icon(line.shown_kind),
                        choices=ColumnChoices(lambda: self.tr("Kind"), lambda line: list_kind_choices(line.kind),
                                              lambda line, kind: self.kind_chosen.emit(line.row, kind))),
            TableColumn(lambda: self.tr("Dialog"), lambda line: line.dialog_label, tooltip=self._describe_dialog,
                        is_italic=lambda line: line.is_link_automatic, width_cap=420, is_wrappable=True),
        ]  # fmt: skip

    def _list_voice_choices(self, line: TranscriptRow) -> list[Choice]:
        """Voice 1 / Voice 2 (outtakes)…: the clip was grouped with the wrong voice."""
        voice_choices = []
        for voice in self._voices:
            voice_name = self.tr("Voice {0}").format(voice)
            if voice in self._outtake_voices:
                voice_name = self.tr("{0} (outtakes)").format(voice_name)
            voice_choices.append(Choice(voice_name, voice, is_current=line.voice == voice))
        return voice_choices

    def _describe_dialog(self, line: TranscriptRow) -> str:
        if not line.dialog_label:
            return ""
        return f"{line.dialog_label}\n{self.tr('Double-click: show it in the script')}"

    def _get_row_colors(self, line: TranscriptRow) -> tuple[QColor | None, QColor | None]:
        """A split take's tint; the clips set aside greyed."""
        muted_color = self.palette().color(QPalette.ColorRole.PlaceholderText) if line.is_outtake else None
        return line.split_tint, muted_color

    def _paint_split_takes(self) -> None:
        """Each group in a tint of the theme; a group right after another one in the other tint."""
        theme_tokens = current_tokens()
        tints = (theme_tokens.color("accent_soft"), theme_tokens.color("surface_alt"))
        tinted: dict[int, tuple[QColor, str]] = {}
        tint_index, previous_last_row = 0, -2
        for first_row, last_row, tooltip in self._split_takes:
            tint_index = 1 - tint_index if first_row == previous_last_row + 1 else 0
            for row in range(first_row, last_row + 1):
                tinted[row] = (tints[tint_index], tooltip)
            previous_last_row = last_row
        for line in list(self.rows):
            split_tint, split_tooltip = tinted.get(line.row, (None, ""))
            if (split_tint, split_tooltip) != (line.split_tint, line.split_tooltip):
                self.replace_row(replace(line, split_tint=split_tint, split_tooltip=split_tooltip))

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_F2:
            self._edit_current_text()
            return
        super().keyPressEvent(event)

    def _edit_current_text(self) -> None:
        current_index = self.view.currentIndex()
        if current_index.isValid():
            self.edit_text(self.get_row_at(current_index).row)

    def _get_time_codes(self, line: TranscriptRow) -> str:
        return f"{format_time_code(line.start_seconds)} – {format_time_code(line.end_seconds)}"

    def _on_cell_clicked_to_seek(self, proxy_index: QModelIndex) -> None:
        """A click on a row goes there (on the Kind or Voice cell, their list opens too)."""
        line = self.get_row_at(proxy_index)
        if line is not None:
            self.segment_clicked.emit(line.start_seconds)

    def _on_cell_activated_in_transcript(self, proxy_index: QModelIndex) -> None:
        """Enter, or a double-click: on the dialog of a linked clip, show it in the script; on the times, go there
        (a double-click on the text edits it)."""
        line = self.get_row_at(proxy_index)
        if line is None:
            return
        if proxy_index.column() == DIALOG_COLUMN and line.dialog_label:
            self.dialog_open_requested.emit(line.row)
        elif proxy_index.column() in (START_COLUMN, END_COLUMN):
            self.segment_clicked.emit(line.start_seconds)

    def _add_line_actions(self, row_menu: QMenu, line: TranscriptRow) -> None:
        """After the Voice and Kind lists: the line's text, its place, its dialog."""
        row = line.row
        row_menu.addAction(self.tr("Copy time codes"), lambda: self.copy_time_codes(row))
        row_menu.addAction(self.tr("Copy line"), lambda: self.copy_line(row))
        row_menu.addSeparator()
        row_menu.addAction(self.tr("Edit text"), lambda: self.edit_text(row))
        join_action = row_menu.addAction(self.tr("Join with the next line"), lambda: self.join_requested.emit(row))
        join_action.setEnabled(row < len(self.rows) - 1)
        split_action = row_menu.addAction(self.tr("Split at the playhead"), lambda: self.split_requested.emit(row))
        split_action.setEnabled(self._can_split(row))
        row_menu.addAction(self.tr("Delete line"), lambda: self.delete_requested.emit(row))
        row_menu.addSeparator()
        link_action = row_menu.addAction(self.tr("Link to a dialog…"), lambda: self.link_requested.emit(row))
        link_action.setEnabled(not line.is_outtake)
        unlink_action = row_menu.addAction(self.tr("Unlink"), lambda: self.unlink_requested.emit(row))
        unlink_action.setEnabled(bool(line.dialog_label))
        if line.is_outtake:
            link_action.setToolTip(
                self.tr(
                    "An outtake is never a take: give it a kind of take, make its voice play, "
                    "or put it in another voice"
                )
            )
