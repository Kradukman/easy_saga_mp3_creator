"""The transcript of a rush as a short scrolling table: Start | End | Text | Voice | Kind | Dialog, one row per clip.

A click on a row (or Enter, or a double-click on its times) asks to go there; the row being played is highlighted.
The text can be corrected (F2, or a double-click on it, or Return on macOS); a right-click offers to edit or delete
the line, to copy its time codes, to join it with the next line or split it at the playhead, to choose its kind of
take, to link it to a script dialog or unlink it, and to put it in another voice; a click on the Kind cell opens
the kinds at once. Cmd/Ctrl+C copies the current
cell. A kind or a dialog found automatically is shown in italics; the user's choices in plain text. The Voice column
shows once the rush's voices are found; the clips of a voice set aside are greyed, their kind "Outtake".
Consecutive lines that seem to be one take (the speech to text cut a dialog) share a tinted background and a tooltip
that says which dialog: two such groups side by side alternate two tints.
"""

import bisect

from collections.abc import Callable

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QFont, QKeyEvent, QKeySequence, QPalette
from PySide6.QtWidgets import QAbstractItemView, QApplication, QHeaderView, QMenu, QTableWidget, QTableWidgetItem

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.audio.time_code import format_time_code
from easy_saga.core.episode.rushes.rush_transcript import TakeKind
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.active_theme import current_tokens
from easy_saga.ui.episode.rushes.take_kind_presentation import (
    SET_ASIDE_KINDS_IN_MENU_ORDER,
    TAKE_KINDS_IN_MENU_ORDER,
    get_take_kind_icon,
    get_take_kind_name,
)

START_COLUMN, END_COLUMN, TEXT_COLUMN, VOICE_COLUMN, KIND_COLUMN, DIALOG_COLUMN = range(6)
_COLUMN_COUNT = 6
_VISIBLE_ROWS = 6
_ROW_PADDING = 6  # vertical room around each row (pixels)


class RushTranscriptView(QTableWidget):
    """The timed lines of one rush; only their text can be edited here."""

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
        super().__init__(0, _COLUMN_COUNT)
        self._segment_starts: list[float] = []
        self._row_kinds: list[TakeKind | None] = []
        self._row_is_linked: list[bool] = []
        self._row_voices: list[int | None] = []
        self._row_is_outtake: list[bool] = []
        self._voices: tuple[int, ...] = ()
        self._outtake_voices: frozenset[int] = frozenset()
        self.kind_menu: QMenu | None = None  # the last one opened by a click on a Kind cell
        self._highlighted_row = -1
        self._split_takes: list[tuple[int, int, str]] = []  # (first row, last row, tooltip)
        self._is_filling = False  # rows written by the code are not the user's edits
        self._can_split: Callable[[int], bool] = lambda _row: False  # is the playhead inside this row's clip?
        self._set_up_table()
        self.cellClicked.connect(self._on_cell_clicked)
        self.itemActivated.connect(self._on_item_activated)
        self.itemChanged.connect(self._on_item_changed)
        self.customContextMenuRequested.connect(self._show_row_menu)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate, on_palette_change=self._paint_split_takes)

    def set_segments(self, segments: tuple[SubtitleSegment, ...]) -> None:
        self.setRowCount(0)
        self._segment_starts = []
        self._row_kinds = []
        self._row_is_linked = []
        self._row_voices = []
        self._row_is_outtake = []
        self._highlighted_row = -1
        self._split_takes = []  # the rows are new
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
        self.setItem(row, VOICE_COLUMN, _build_read_only_item(""))
        self.setItem(row, KIND_COLUMN, _build_read_only_item(""))
        self.setItem(row, DIALOG_COLUMN, _build_read_only_item(""))
        self._is_filling = False
        self._segment_starts.append(segment.start_seconds)
        self._row_kinds.append(None)
        self._row_is_linked.append(False)
        self._row_voices.append(None)
        self._row_is_outtake.append(False)

    def set_split_takes(self, split_takes: list[tuple[int, int, str]]) -> None:
        """The groups of lines that seem to be one take: (first row, last row, tooltip)."""
        self._clear_split_takes()
        self._split_takes = [split_take for split_take in split_takes if split_take[1] < self.rowCount()]
        self._paint_split_takes()

    def _clear_split_takes(self) -> None:
        for first_row, last_row, _tooltip in self._split_takes:
            for row in range(first_row, min(last_row + 1, self.rowCount())):
                for column in range(_COLUMN_COUNT):
                    self.item(row, column).setData(Qt.ItemDataRole.BackgroundRole, None)
                self.item(row, TEXT_COLUMN).setToolTip("")

    def _paint_split_takes(self) -> None:
        """Each group in a tint of the theme; a group right after another one in the other tint."""
        theme_tokens = current_tokens()
        tints = (theme_tokens.color("accent_soft"), theme_tokens.color("surface_alt"))
        tint_index, previous_last_row = 0, -2
        for first_row, last_row, tooltip in self._split_takes:
            tint_index = 1 - tint_index if first_row == previous_last_row + 1 else 0
            for row in range(first_row, last_row + 1):
                for column in range(_COLUMN_COUNT):
                    self.item(row, column).setData(Qt.ItemDataRole.BackgroundRole, tints[tint_index])
                self.item(row, TEXT_COLUMN).setToolTip(tooltip)
            previous_last_row = last_row

    def set_voices(self, voices: tuple[int, ...], outtake_voices: frozenset[int]) -> None:
        """The rush's voices (none until they are found: the Voice column is hidden) and those set aside."""
        self._voices = voices
        self._outtake_voices = outtake_voices
        self.setColumnHidden(VOICE_COLUMN, not voices)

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
        self._is_filling = True
        self.item(row, VOICE_COLUMN).setText(str(voice) if voice is not None else "")
        kind_item = self.item(row, KIND_COLUMN)
        is_set_aside_by_voice = is_outtake and (is_kind_automatic or take_kind is None)
        shown_kind = TakeKind.OUTTAKE if is_set_aside_by_voice else take_kind
        kind_item.setText(get_take_kind_name(shown_kind) if shown_kind is not None else "")
        kind_item.setIcon(get_take_kind_icon(shown_kind))
        _set_italic(kind_item, is_kind_automatic or is_set_aside_by_voice)
        kind_item.setToolTip(kind_reason)
        dialog_label = "" if is_outtake else dialog_label
        dialog_item = self.item(row, DIALOG_COLUMN)
        dialog_item.setText(dialog_label)
        open_hint = self.tr("Double-click: show it in the script")
        dialog_item.setToolTip(f"{dialog_label}\n{open_hint}" if dialog_label else "")
        _set_italic(dialog_item, is_link_automatic)
        self._grey_row(row, is_outtake)
        self._is_filling = False
        self._row_kinds[row] = take_kind
        self._row_is_linked[row] = bool(dialog_label)
        self._row_voices[row] = voice
        self._row_is_outtake[row] = is_outtake

    def _grey_row(self, row: int, is_greyed: bool) -> None:
        muted_color = self.palette().color(QPalette.ColorRole.PlaceholderText) if is_greyed else None
        for column in range(_COLUMN_COUNT):
            self.item(row, column).setData(Qt.ItemDataRole.ForegroundRole, muted_color)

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

    def set_split_checker(self, can_split: Callable[[int], bool]) -> None:
        """Tells whether "Split at the playhead" can cut a row (the playhead is inside its clip)."""
        self._can_split = can_split

    def copy_time_codes(self, row: int) -> None:
        QApplication.clipboard().setText(self._get_time_codes(row))

    def copy_line(self, row: int) -> None:
        QApplication.clipboard().setText(f"{self._get_time_codes(row)}  {self.item(row, TEXT_COLUMN).text()}")

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """F2 edits the text of the current row on every platform (Qt's own edit key is Return on macOS);
        Cmd/Ctrl+C copies the current cell (a time code, a text, a dialog)."""
        if event.key() == Qt.Key.Key_F2 and self.currentRow() >= 0:
            self.edit_text(self.currentRow())
            return
        if event.matches(QKeySequence.StandardKey.Copy) and self.currentItem() is not None:
            QApplication.clipboard().setText(self.currentItem().text())
            return
        super().keyPressEvent(event)

    def retranslate(self) -> None:
        self.setHorizontalHeaderLabels(
            [self.tr("Start"), self.tr("End"), self.tr("Text"), self.tr("Voice"), self.tr("Kind"), self.tr("Dialog")]
        )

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
        header.setSectionResizeMode(VOICE_COLUMN, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(KIND_COLUMN, QHeaderView.ResizeMode.ResizeToContents)
        self.setColumnHidden(VOICE_COLUMN, True)  # until the voices are found
        header.setSectionResizeMode(DIALOG_COLUMN, QHeaderView.ResizeMode.Stretch)
        self.setFixedHeight((_VISIBLE_ROWS + 1) * row_height + 2 * self.frameWidth())

    def _get_row_start(self, row: int) -> float:
        return float(self.item(row, START_COLUMN).data(Qt.ItemDataRole.UserRole))

    def _get_time_codes(self, row: int) -> str:
        return f"{self.item(row, START_COLUMN).text()} – {self.item(row, END_COLUMN).text()}"

    def _on_cell_clicked(self, row: int, column: int) -> None:
        """Go there; on the Kind cell, the kinds open at once under it."""
        self.segment_clicked.emit(self._get_row_start(row))
        if column == KIND_COLUMN:
            cell_rect = self.visualRect(self.model().index(row, KIND_COLUMN))
            self.kind_menu = self.build_kind_menu(row)
            self.kind_menu.aboutToHide.connect(self.kind_menu.deleteLater)
            self.kind_menu.popup(self.viewport().mapToGlobal(cell_rect.bottomLeft()))

    def _on_item_activated(self, activated_item: QTableWidgetItem) -> None:
        """Enter, or a double-click: on the dialog of a linked clip, show it in the script; on the times, go there
        (a double-click on the text edits it)."""
        row = activated_item.row()
        if activated_item.column() == DIALOG_COLUMN and self._row_is_linked[row]:
            self.dialog_open_requested.emit(row)
        elif activated_item.column() != TEXT_COLUMN:
            self.segment_clicked.emit(self._get_row_start(row))

    def _on_item_changed(self, changed_item: QTableWidgetItem) -> None:
        if not self._is_filling and changed_item.column() == TEXT_COLUMN:
            self.text_edited.emit(changed_item.row(), changed_item.text())

    def _show_row_menu(self, menu_position: QPoint) -> None:
        row = self.rowAt(menu_position.y())
        if row < 0:
            return
        row_menu = self.build_row_menu(row)
        row_menu.exec(self.viewport().mapToGlobal(menu_position))
        row_menu.deleteLater()

    def build_row_menu(self, row: int) -> QMenu:
        """The right-click menu of a clip: its text, its kind of take, its dialog."""
        row_menu = QMenu(self)
        row_menu.addAction(self.tr("Copy time codes"), lambda: self.copy_time_codes(row))
        row_menu.addAction(self.tr("Copy line"), lambda: self.copy_line(row))
        row_menu.addSeparator()
        row_menu.addAction(self.tr("Edit text"), lambda: self.edit_text(row))
        join_action = row_menu.addAction(self.tr("Join with the next line"), lambda: self.join_requested.emit(row))
        join_action.setEnabled(row < self.rowCount() - 1)
        split_action = row_menu.addAction(self.tr("Split at the playhead"), lambda: self.split_requested.emit(row))
        split_action.setEnabled(self._can_split(row))
        row_menu.addAction(self.tr("Delete line"), lambda: self.delete_requested.emit(row))
        row_menu.addSeparator()
        self._add_voice_menu(row_menu, row)
        kind_menu = self.build_kind_menu(row, row_menu)
        kind_menu.setTitle(self.tr("Kind"))
        row_menu.addMenu(kind_menu)
        link_action = row_menu.addAction(self.tr("Link to a dialog…"), lambda: self.link_requested.emit(row))
        link_action.setEnabled(not self._row_is_outtake[row])
        unlink_action = row_menu.addAction(self.tr("Unlink"), lambda: self.unlink_requested.emit(row))
        unlink_action.setEnabled(self._row_is_linked[row])
        if self._row_is_outtake[row]:
            link_action.setToolTip(
                self.tr(
                    "An outtake is never a take: give it a kind of take, make its voice play, "
                    "or put it in another voice"
                )
            )
        row_menu.setToolTipsVisible(True)
        return row_menu

    def build_kind_menu(self, row: int, parent: QMenu | None = None) -> QMenu:
        """The kinds of a clip, its own checked: the kinds of take, then those set aside (Outtake, Blooper),
        then No kind. Opened by a click on the Kind cell, and in the row menu."""
        kind_menu = QMenu(parent or self)
        for kind_group in (TAKE_KINDS_IN_MENU_ORDER, SET_ASIDE_KINDS_IN_MENU_ORDER):
            for take_kind in kind_group:
                kind_action = kind_menu.addAction(get_take_kind_icon(take_kind), get_take_kind_name(take_kind))
                kind_action.setCheckable(True)
                kind_action.setChecked(self._row_kinds[row] == take_kind)
                kind_action.triggered.connect(lambda _checked, kind=take_kind: self.kind_chosen.emit(row, kind))
            kind_menu.addSeparator()
        kind_menu.addAction(self.tr("No kind"), lambda: self.kind_chosen.emit(row, None))
        return kind_menu

    def _add_voice_menu(self, row_menu: QMenu, row: int) -> None:
        """Voice ▸ Voice 1 / Voice 2 (outtakes)…: the clip was grouped with the wrong voice (once they are found)."""
        if not self._voices:
            return
        voice_menu = row_menu.addMenu(self.tr("Voice"))
        for voice in self._voices:
            voice_name = self.tr("Voice {0}").format(voice)
            if voice in self._outtake_voices:
                voice_name = self.tr("{0} (outtakes)").format(voice_name)
            voice_action = voice_menu.addAction(voice_name)
            voice_action.setCheckable(True)
            voice_action.setChecked(self._row_voices[row] == voice)
            voice_action.triggered.connect(lambda _checked, chosen=voice: self.voice_chosen.emit(row, chosen))


def _build_time_item(seconds: float) -> QTableWidgetItem:
    """A time cell: shown as hh:mm:ss.mmm, its seconds kept, not editable."""
    time_item = QTableWidgetItem(format_time_code(seconds))
    time_item.setData(Qt.ItemDataRole.UserRole, seconds)
    time_item.setFlags(time_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
    return time_item


def _build_read_only_item(text: str) -> QTableWidgetItem:
    read_only_item = QTableWidgetItem(text)
    read_only_item.setFlags(read_only_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
    return read_only_item


def _set_italic(table_item: QTableWidgetItem, is_italic: bool) -> None:
    item_font = QFont(table_item.font())
    item_font.setItalic(is_italic)
    table_item.setFont(item_font)
