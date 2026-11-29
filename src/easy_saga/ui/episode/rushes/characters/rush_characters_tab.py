"""Rushes ▸ Characters: the characters, the chosen one's dialogs with their number of takes, and the takes of the
chosen dialog as clip blocks (listen, set the kind, correct the text, unlink).

Built like Script ▸ Characters: the lists on the left (`character_dialog_lists.py`), a column of folding sections on
the right (`clip_takes_panel.py`: the takes, the similar clips). It reads and writes the Rushes tab's transcripts:
an edit made here goes through `RushesTab.set_transcript`, so it is shown there too and saved.
A dialog without a take shows its possible takes (`new_clip_linking.list_possible_takes`): single clips, and lines
that seem to be one take once joined; Play plays the passage in its rush, Link here joins the lines and links them.
"""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QHideEvent, QKeySequence, QShortcut, QShowEvent
from PySide6.QtWidgets import QSplitter, QVBoxLayout, QWidget

from easy_saga.core.episode.rushes.dialog_matching import ClipPlace, list_takes_by_dialog
from easy_saga.core.episode.rushes.new_clip_linking import SplitTake, find_split_takes, list_possible_takes
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.core.episode.rushes.rush_gain import RushGain
from easy_saga.core.episode.rushes.rush_transcript import (
    ClipLink,
    RushTranscript,
    TakeKind,
    resolve_clip_link,
    SET_ASIDE_KINDS,
    with_clip_kind,
    with_clip_linked,
    with_clip_unlinked,
    with_segment_text,
    with_segment_times,
    with_segments_joined,
)
from easy_saga.ui.common.theme.spacing import apply_page_margins
from easy_saga.ui.episode.rushes.characters.character_dialog_lists import CharacterDialogLists
from easy_saga.ui.episode.rushes.characters.clip_block import ClipBlock
from easy_saga.ui.episode.rushes.characters.clip_takes_panel import ClipTakesPanel
from easy_saga.ui.episode.rushes.characters.similar_clips_table import SimilarClipRow
from easy_saga.ui.episode.rushes.dialog_picker_dialog import DialogPickerDialog
from easy_saga.ui.episode.rushes.rushes_tab import RushesTab
from easy_saga.ui.episode.rushes.take_kind_presentation import format_dialog_label

_SPLITTER_SIZES = [650, 450]  # as Script ▸ Characters


class RushCharactersTab(QWidget):
    """The takes of each dialog of the script, by character."""

    def __init__(self, rushes_tab: RushesTab) -> None:
        super().__init__()
        self._rushes_tab = rushes_tab
        self._dialog_lines: tuple[DialogLine, ...] = ()
        self._takes_by_dialog: dict[int, list[ClipPlace]] = {}
        self._clips_by_dialog: dict[int, list[ClipPlace]] = {}
        self._active_block: ClipBlock | None = None
        self._is_writing = False  # an edit made here: no need to rebuild what shows it already
        self._needs_refresh = True
        # The split takes of each rush, for the transcripts they were found in (found again when those change).
        self._split_takes_found_in: tuple[RushTranscript, ...] = ()
        self._split_takes_by_path: dict[str, list[SplitTake]] = {}
        self.dialog_lists = CharacterDialogLists()
        self.dialog_lists.dialog_chosen.connect(lambda _dialog_line: self._show_chosen_dialog_takes())
        self.takes_panel = ClipTakesPanel()
        self.takes_panel.similar_clips_table.link_here_requested.connect(self._link_here)
        self.takes_panel.similar_clips_table.play_requested.connect(self._play_passage)
        main_splitter = QSplitter(Qt.Orientation.Horizontal)
        main_splitter.addWidget(self.dialog_lists)
        main_splitter.addWidget(self.takes_panel)
        main_splitter.setSizes(_SPLITTER_SIZES)
        tab_layout = QVBoxLayout(self)
        apply_page_margins(tab_layout)
        tab_layout.addWidget(main_splitter)
        rushes_tab.rushes_changed.connect(self._on_rushes_changed)
        rushes_tab.dialog_lines_changed.connect(self._on_rushes_changed)
        play_pause_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Space), self)
        play_pause_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        play_pause_shortcut.activated.connect(self._toggle_active_clip)

    def refresh(self) -> None:
        """Count the takes again and show the same character and dialog (if they are still there)."""
        self._needs_refresh = False
        self._dialog_lines = self._rushes_tab.dialog_linking.dialog_lines
        transcripts = self._rushes_tab.get_rush_transcripts()
        self._takes_by_dialog = list_takes_by_dialog(transcripts, self._dialog_lines)
        # The clip blocks also show a dialog's improvisations (not counted as takes), in recording order.
        self._clips_by_dialog = list_takes_by_dialog(transcripts, self._dialog_lines, is_improvisation_included=True)
        self.dialog_lists.set_dialogs(self._dialog_lines, self._takes_by_dialog)
        self._show_chosen_dialog_takes()

    def count_characters(self) -> int:
        """Characters who have dialogs (the count on the feature's Characters button)."""
        return len({dialog_line.speaker for dialog_line in self._rushes_tab.dialog_linking.dialog_lines})

    def select_character(self, speaker: str) -> None:
        self.dialog_lists.select_character(speaker)

    def choose_dialog(self, row: int) -> None:
        """Show the takes of the dialog on this row of the dialogs list."""
        self.dialog_lists.choose_dialog_at(row)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if self._needs_refresh:
            self.refresh()

    def hideEvent(self, event: QHideEvent) -> None:
        for clip_block in self.takes_panel.clip_blocks:
            clip_block.pause()
        super().hideEvent(event)

    # ----- Takes ----------------------------------------------------------------------

    def _show_chosen_dialog_takes(self) -> None:
        self._active_block = None
        chosen_dialog = self.dialog_lists.chosen_dialog
        if chosen_dialog is None or chosen_dialog not in self._dialog_lines:
            self.takes_panel.clear()
            return
        clip_blocks = [
            self._build_clip_block(Path(rush_path), row)
            for rush_path, row in self._clips_by_dialog.get(chosen_dialog.line_index, ())
        ]
        shown_blocks = [clip_block for clip_block in clip_blocks if clip_block is not None]
        self.takes_panel.show_takes(format_dialog_label(chosen_dialog), shown_blocks)
        self.takes_panel.set_similar_clips(self._list_similar_clips(chosen_dialog))

    def _list_similar_clips(self, dialog_line: DialogLine) -> list[SimilarClipRow]:
        """The possible takes of `dialog_line` (clips close to it, lines to join), with the dialog each is linked to."""
        transcripts = self._rushes_tab.get_rush_transcripts()
        transcripts_by_path = {transcript.rush_path: transcript for transcript in transcripts}
        dialog_texts = {other_line.line_index: other_line.text for other_line in self._dialog_lines}
        dialogs_by_index = {other_line.line_index: other_line for other_line in self._dialog_lines}
        similar_clips = []
        for possible_take in list_possible_takes(
            dialog_line, transcripts, self._get_split_takes(transcripts), self._dialog_lines
        ):
            transcript = transcripts_by_path[possible_take.rush_path]
            rows = range(possible_take.first_row, possible_take.last_row + 1)
            clip_link = transcript.clip_marks[possible_take.first_row].link
            linked_index = resolve_clip_link(clip_link, dialog_texts) if clip_link is not None else None
            linked_label = format_dialog_label(dialogs_by_index[linked_index]) if linked_index is not None else ""
            similar_clips.append(
                SimilarClipRow(
                    possible_take.rush_path,
                    possible_take.first_row,
                    possible_take.last_row,
                    transcript.segments[rows[0]].start_seconds,
                    transcript.segments[rows[-1]].end_seconds,
                    " + ".join(transcript.segments[row].text for row in rows),
                    possible_take.similarity,
                    linked_label,
                )
            )
        return similar_clips

    def _get_split_takes(self, transcripts: tuple[RushTranscript, ...]) -> dict[str, list[SplitTake]]:
        """The lines of each rush that seem to be one take (found once for these transcripts)."""
        if transcripts != self._split_takes_found_in:
            self._split_takes_found_in = transcripts
            self._split_takes_by_path = {
                transcript.rush_path: find_split_takes(transcript, self._dialog_lines) for transcript in transcripts
            }
        return self._split_takes_by_path

    def _link_here(self, rush_path: str, first_row: int, last_row: int) -> None:
        """Link here: the similar clip (the lines joined first) becomes a take of the chosen dialog."""
        if self.dialog_lists.chosen_dialog is not None:
            self._link_clip(Path(rush_path), first_row, self.dialog_lists.chosen_dialog, last_row)

    def _play_passage(self, rush_path: str, start_seconds: float, end_seconds: float) -> None:
        """Play a possible take in its rush (the clip blocks of the takes stop)."""
        rush_block = self._rushes_tab.find_block(Path(rush_path))
        if rush_block is None:
            return
        for clip_block in self.takes_panel.clip_blocks:
            clip_block.pause()
        rush_block.play_clip(start_seconds, end_seconds)

    def _move_clip(self, clip_block: ClipBlock) -> None:
        """Move to another line…: the picker opens on the dialog closest to the clip's words."""
        dialog_picker = DialogPickerDialog(self._dialog_lines, clip_block.segment.text, self)
        if dialog_picker.exec() and (chosen_dialog := dialog_picker.get_chosen_dialog()) is not None:
            self._link_clip(clip_block.rush_path, clip_block.row, chosen_dialog)
        dialog_picker.deleteLater()

    def _link_clip(self, rush_path: Path, row: int, dialog_line: DialogLine, last_row: int | None = None) -> None:
        """Clip `row` (joined first with the lines up to `last_row`) linked by the user to `dialog_line`."""
        transcript = self._rushes_tab.get_transcript(rush_path)
        if transcript is None:
            return
        if last_row is not None and last_row > row:
            transcript = with_segments_joined(transcript, row, last_row)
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
            self._rushes_tab.get_rush_gain(rush_path),
        )
        clip_block.kind_chosen.connect(lambda take_kind: self._set_kind(clip_block, take_kind))
        clip_block.unlink_requested.connect(lambda: self._unlink(clip_block))
        clip_block.move_requested.connect(lambda: self._move_clip(clip_block))
        clip_block.text_edited.connect(lambda text: self._set_text(clip_block, text))
        clip_block.gain_changed.connect(
            lambda rush_gain, is_finished: self._set_rush_gain(clip_block, rush_gain, is_finished)
        )
        clip_block.times_changed.connect(lambda start, end: self._set_times(clip_block, start, end))
        clip_block.playback_started.connect(lambda: self._pause_other_blocks(clip_block))
        clip_block.activated.connect(lambda: setattr(self, "_active_block", clip_block))
        return clip_block

    def _set_kind(self, clip_block: ClipBlock, take_kind: TakeKind | None) -> None:
        self._edit(clip_block, lambda transcript: with_clip_kind(transcript, clip_block.row, take_kind))
        if take_kind in SET_ASIDE_KINDS:  # Outtake, Blooper: no longer a take of the dialog, it leaves the list
            self.refresh()

    def _set_text(self, clip_block: ClipBlock, text: str) -> None:
        self._edit(clip_block, lambda transcript: with_segment_text(transcript, clip_block.row, text))

    def _set_times(self, clip_block: ClipBlock, start_seconds: float, end_seconds: float) -> None:
        """The clip trimmed or extended: its new times go to the rush's transcript (and its SRT)."""
        self._edit(
            clip_block, lambda transcript: with_segment_times(transcript, clip_block.row, start_seconds, end_seconds)
        )

    def _set_rush_gain(self, changed_block: ClipBlock, rush_gain: RushGain, is_finished: bool) -> None:
        """A clip's volume changed: the rush's gain, also in its other clips and its block of the Rushes tab."""
        for clip_block in self.takes_panel.clip_blocks:
            if clip_block is not changed_block and clip_block.rush_path == changed_block.rush_path:
                clip_block.volume.set_gain(rush_gain)
        self._is_writing = True
        self._rushes_tab.set_rush_gain(changed_block.rush_path, rush_gain, is_finished)
        self._is_writing = False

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
