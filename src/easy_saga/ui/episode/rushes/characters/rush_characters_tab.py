"""Rushes ▸ Characters: the characters, the chosen one's dialogs with their number of takes, and the takes of the
chosen dialog as clip blocks (listen, set the kind, correct the text, unlink).

Built like Script ▸ Characters (characters and their lines on the left), with the takes on the right instead of
the review areas. It reads and writes the Rushes tab's transcripts: an edit made here goes through
`RushesTab.set_transcript`, so it is shown there too and saved.
"""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut, QShowEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from easy_saga.core.episode.rushes.dialog_matching import (
    ClipPlace,
    DialogLine,
    find_similar_clips,
    list_takes_by_dialog,
)
from easy_saga.core.episode.rushes.rush_transcript import (
    ClipLink,
    RushTranscript,
    TakeKind,
    resolve_clip_link,
    with_clip_kind,
    with_clip_linked,
    with_clip_unlinked,
    with_segment_text,
    with_segment_times,
)
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.search_field import SearchField
from easy_saga.ui.common.theme.spacing import apply_page_margins
from easy_saga.ui.episode.rushes.characters.clip_block import ClipBlock
from easy_saga.ui.episode.rushes.characters.clip_takes_panel import ClipTakesPanel
from easy_saga.ui.episode.rushes.dialog_picker_dialog import DialogPickerDialog
from easy_saga.ui.episode.rushes.rushes_tab import RushesTab
from easy_saga.ui.episode.rushes.take_kind_presentation import format_dialog_label

CHARACTER_NAME_COLUMN, CHARACTER_DIALOGS_COLUMN, CHARACTER_TAKES_COLUMN = range(3)
LINE_SCENE_COLUMN, LINE_TEXT_COLUMN, LINE_TAKES_COLUMN = range(3)
_SPLITTER_SIZES = [420, 680]


class RushCharactersTab(QWidget):
    """The takes of each dialog of the script, by character."""

    def __init__(self, rushes_tab: RushesTab) -> None:
        super().__init__()
        self._rushes_tab = rushes_tab
        self._dialog_lines: tuple[DialogLine, ...] = ()
        self._takes_by_dialog: dict[int, list[ClipPlace]] = {}
        self._shown_dialogs: list[DialogLine] = []  # the rows of the lines table
        self._chosen_dialog: DialogLine | None = None
        self._active_block: ClipBlock | None = None
        self._is_writing = False  # an edit made here: no need to rebuild what shows it already
        self._needs_refresh = True
        self._build_widgets()
        self._build_layout()
        rushes_tab.rushes_changed.connect(self._on_rushes_changed)
        rushes_tab.dialog_lines_changed.connect(self._on_rushes_changed)
        play_pause_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Space), self)
        play_pause_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        play_pause_shortcut.activated.connect(self._toggle_active_clip)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def refresh(self) -> None:
        """Count the takes again and show the same character and dialog (if they are still there)."""
        self._needs_refresh = False
        self._dialog_lines = self._rushes_tab.dialog_linking.dialog_lines
        self._takes_by_dialog = list_takes_by_dialog(self._rushes_tab.get_rush_transcripts(), self._dialog_lines)
        chosen_speaker = self.get_chosen_speaker()
        self._fill_characters_table()
        self.select_character(chosen_speaker)
        self._show_chosen_dialog_takes()

    def get_chosen_speaker(self) -> str:
        row = self.characters_table.currentRow()
        return self.characters_table.item(row, CHARACTER_NAME_COLUMN).text() if row >= 0 else ""

    def select_character(self, speaker: str) -> None:
        for row in range(self.characters_table.rowCount()):
            if self.characters_table.item(row, CHARACTER_NAME_COLUMN).text() == speaker:
                self.characters_table.selectRow(row)
                return
        self._fill_lines_table("")

    def choose_dialog(self, row: int) -> None:
        """Show the takes of the dialog on this row of the lines table."""
        if 0 <= row < len(self._shown_dialogs):
            self._chosen_dialog = self._shown_dialogs[row]
            self._show_chosen_dialog_takes()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if self._needs_refresh:
            self.refresh()

    def hideEvent(self, event) -> None:
        for clip_block in self.takes_panel.clip_blocks:
            clip_block.pause()
        super().hideEvent(event)

    def retranslate(self) -> None:
        self.character_search_field.setPlaceholderText(self.tr("Search a character"))
        self.characters_table.setHorizontalHeaderLabels([self.tr("Character"), self.tr("Dialogs"), self.tr("Takes")])
        self.lines_table.setHorizontalHeaderLabels([self.tr("Scene"), self.tr("Dialog"), self.tr("Takes")])

    # ----- Tables ---------------------------------------------------------------------

    def _build_widgets(self) -> None:
        self.character_search_field = SearchField()
        self.character_search_field.textChanged.connect(self._filter_characters)
        self.characters_table = _build_table(3, CHARACTER_NAME_COLUMN)
        self.characters_table.itemSelectionChanged.connect(self._on_character_chosen)
        self.lines_table = _build_table(3, LINE_TEXT_COLUMN)
        self.lines_table.cellClicked.connect(lambda row, _column: self.choose_dialog(row))
        self.takes_panel = ClipTakesPanel()
        self.takes_panel.similar_clips_table.link_here_requested.connect(self._link_here)

    def _build_layout(self) -> None:
        characters_column = QSplitter(Qt.Orientation.Vertical)
        characters_column.addWidget(_stack_vertically(self.character_search_field, self.characters_table))
        characters_column.addWidget(self.lines_table)
        main_splitter = QSplitter(Qt.Orientation.Horizontal)
        main_splitter.addWidget(characters_column)
        main_splitter.addWidget(self.takes_panel)
        main_splitter.setSizes(_SPLITTER_SIZES)
        tab_layout = QVBoxLayout(self)
        apply_page_margins(tab_layout)
        tab_layout.addWidget(main_splitter)

    def _fill_characters_table(self) -> None:
        dialog_counts: dict[str, int] = {}
        take_counts: dict[str, int] = {}
        for dialog_line in self._dialog_lines:
            dialog_counts[dialog_line.speaker] = dialog_counts.get(dialog_line.speaker, 0) + 1
            take_counts[dialog_line.speaker] = take_counts.get(dialog_line.speaker, 0) + len(
                self._takes_by_dialog.get(dialog_line.line_index, ())
            )
        self.characters_table.blockSignals(True)
        self.characters_table.setRowCount(0)
        for speaker, dialog_count in dialog_counts.items():  # in the order they first speak
            _append_row(self.characters_table, (speaker, str(dialog_count), str(take_counts[speaker])))
        self.characters_table.blockSignals(False)
        self._filter_characters(self.character_search_field.text())

    def _fill_lines_table(self, speaker: str) -> None:
        self._shown_dialogs = [dialog_line for dialog_line in self._dialog_lines if dialog_line.speaker == speaker]
        self.lines_table.setRowCount(0)
        for dialog_line in self._shown_dialogs:
            take_count = len(self._takes_by_dialog.get(dialog_line.line_index, ()))
            _append_row(self.lines_table, (dialog_line.scene_title, dialog_line.text, str(take_count)))
        if self._chosen_dialog in self._shown_dialogs:
            self.lines_table.selectRow(self._shown_dialogs.index(self._chosen_dialog))

    def _filter_characters(self, search_text: str) -> None:
        for row in range(self.characters_table.rowCount()):
            speaker = self.characters_table.item(row, CHARACTER_NAME_COLUMN).text()
            self.characters_table.setRowHidden(row, search_text.lower() not in speaker.lower())

    def _on_character_chosen(self) -> None:
        speaker = self.get_chosen_speaker()
        if self._chosen_dialog is not None and self._chosen_dialog.speaker != speaker:
            self._chosen_dialog = None
            self._show_chosen_dialog_takes()
        self._fill_lines_table(speaker)

    # ----- Takes ----------------------------------------------------------------------

    def _show_chosen_dialog_takes(self) -> None:
        self._active_block = None
        if self._chosen_dialog is None or self._chosen_dialog not in self._dialog_lines:
            self._chosen_dialog = None
            self.takes_panel.clear()
            return
        clip_blocks = [
            self._build_clip_block(Path(rush_path), row)
            for rush_path, row in self._takes_by_dialog.get(self._chosen_dialog.line_index, ())
        ]
        shown_blocks = [clip_block for clip_block in clip_blocks if clip_block is not None]
        self.takes_panel.show_takes(format_dialog_label(self._chosen_dialog), shown_blocks)
        self.takes_panel.set_similar_clips(self._list_similar_clips(self._chosen_dialog))

    def _list_similar_clips(self, dialog_line: DialogLine) -> list[tuple[str, int, float, str, str]]:
        """The clips close to `dialog_line` but not its takes, with the dialog each one is linked to now."""
        transcripts = self._rushes_tab.get_rush_transcripts()
        transcripts_by_path = {transcript.rush_path: transcript for transcript in transcripts}
        dialog_texts = {other_line.line_index: other_line.text for other_line in self._dialog_lines}
        dialogs_by_index = {other_line.line_index: other_line for other_line in self._dialog_lines}
        similar_clips = []
        for rush_path, row, _similarity in find_similar_clips(dialog_line, transcripts):
            transcript = transcripts_by_path[rush_path]
            clip_link = transcript.clip_marks[row].link
            linked_index = resolve_clip_link(clip_link, dialog_texts) if clip_link is not None else None
            linked_label = format_dialog_label(dialogs_by_index[linked_index]) if linked_index is not None else ""
            segment = transcript.segments[row]
            similar_clips.append((rush_path, row, segment.start_seconds, segment.text, linked_label))
        return similar_clips

    def _link_here(self, rush_path: str, row: int) -> None:
        """Link here: the similar clip becomes a take of the chosen dialog."""
        if self._chosen_dialog is not None:
            self._link_clip(Path(rush_path), row, self._chosen_dialog)

    def _move_clip(self, clip_block: ClipBlock) -> None:
        """Move to another line…: the picker opens on the dialog closest to the clip's words."""
        dialog_picker = DialogPickerDialog(self._dialog_lines, clip_block.segment.text, self)
        if dialog_picker.exec() and (chosen_dialog := dialog_picker.get_chosen_dialog()) is not None:
            self._link_clip(clip_block.rush_path, clip_block.row, chosen_dialog)
        dialog_picker.deleteLater()

    def _link_clip(self, rush_path: Path, row: int, dialog_line: DialogLine) -> None:
        transcript = self._rushes_tab.get_transcript(rush_path)
        if transcript is None:
            return
        clip_link = ClipLink(dialog_line.line_index, dialog_line.text)
        self._is_writing = True
        self._rushes_tab.set_transcript(with_clip_linked(transcript, row, clip_link))
        self._is_writing = False
        self.refresh()

    def _build_clip_block(self, rush_path: Path, row: int) -> ClipBlock | None:
        transcript = self._rushes_tab.get_transcript(rush_path)
        rush_block = self._rushes_tab.find_block(rush_path)
        if transcript is None or rush_block is None:
            return None
        audio_info = rush_block.get_audio_info()
        clip_block = ClipBlock(
            rush_path,
            row,
            transcript.segments[row],
            transcript.clip_marks[row],
            rush_block.get_waveform_peaks(),
            audio_info.duration_seconds if audio_info is not None else 0.0,
        )
        clip_block.kind_chosen.connect(lambda take_kind: self._set_kind(clip_block, take_kind))
        clip_block.unlink_requested.connect(lambda: self._unlink(clip_block))
        clip_block.move_requested.connect(lambda: self._move_clip(clip_block))
        clip_block.text_edited.connect(lambda text: self._set_text(clip_block, text))
        clip_block.times_changed.connect(lambda start, end: self._set_times(clip_block, start, end))
        clip_block.playback_started.connect(lambda: self._pause_other_blocks(clip_block))
        clip_block.activated.connect(lambda: setattr(self, "_active_block", clip_block))
        return clip_block

    def _set_kind(self, clip_block: ClipBlock, take_kind: TakeKind | None) -> None:
        self._edit(clip_block, lambda transcript: with_clip_kind(transcript, clip_block.row, take_kind))

    def _set_text(self, clip_block: ClipBlock, text: str) -> None:
        self._edit(clip_block, lambda transcript: with_segment_text(transcript, clip_block.row, text))

    def _set_times(self, clip_block: ClipBlock, start_seconds: float, end_seconds: float) -> None:
        """The clip trimmed or extended: its new times go to the rush's transcript (and its SRT)."""
        self._edit(
            clip_block, lambda transcript: with_segment_times(transcript, clip_block.row, start_seconds, end_seconds)
        )

    def _unlink(self, clip_block: ClipBlock) -> None:
        """The clip is not a take of this dialog: it leaves the list."""
        self._edit(clip_block, lambda transcript: with_clip_unlinked(transcript, clip_block.row))
        self.refresh()

    def _edit(self, clip_block: ClipBlock, edit_transcript: Callable[[RushTranscript], RushTranscript]) -> None:
        """Apply an edit to the clip's rush transcript, through the Rushes tab (shown there, saved)."""
        transcript = self._rushes_tab.get_transcript(clip_block.rush_path)
        if transcript is None:
            return
        self._is_writing = True
        self._rushes_tab.set_transcript(edit_transcript(transcript))
        self._is_writing = False

    def _pause_other_blocks(self, playing_block: ClipBlock) -> None:
        for clip_block in self.takes_panel.clip_blocks:
            if clip_block is not playing_block:
                clip_block.pause()

    def _toggle_active_clip(self) -> None:
        target_block = self._active_block or next(iter(self.takes_panel.clip_blocks), None)
        if target_block is not None:
            target_block.toggle_play_pause()

    def _on_rushes_changed(self) -> None:
        if self._is_writing:
            return
        self._needs_refresh = True
        if self.isVisible():
            self.refresh()


def _build_table(column_count: int, stretched_column: int) -> QTableWidget:
    table = QTableWidget(0, column_count)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.verticalHeader().setVisible(False)
    table.setWordWrap(True)
    header = table.horizontalHeader()
    for column in range(column_count):
        header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
    header.setSectionResizeMode(stretched_column, QHeaderView.ResizeMode.Stretch)
    return table


def _append_row(table: QTableWidget, texts: tuple[str, ...]) -> None:
    row = table.rowCount()
    table.insertRow(row)
    for column, text in enumerate(texts):
        table.setItem(row, column, QTableWidgetItem(text))


def _stack_vertically(*widgets: QWidget) -> QWidget:
    container = QWidget()
    container_layout = QVBoxLayout(container)
    container_layout.setContentsMargins(0, 0, 0, 0)
    for widget in widgets:
        container_layout.addWidget(widget)
    return container
