"""The edits made on a take's block (`clip_block.py`) in Rushes ▸ Characters and Rushes ▸ Takes, in one place.

Every edit goes through `RushesTab.set_transcript`, so it is shown in the Rushes tab and saved. `is_writing` is True
while this object writes: the tab that made the edit shows it already and need not rebuild itself.
`clips_changed`: an edit changed which clips are whose takes (set aside, unlinked, linked or moved to a dialog).
"""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QWidget

from easy_saga.core.episode.rushes.rush_gain import RushGain
from easy_saga.core.episode.rushes.rush_transcript import (
    SET_ASIDE_KINDS,
    ClipLink,
    RushTranscript,
    TakeKind,
    with_clip_kind,
    with_clip_linked,
    with_clip_unlinked,
    with_segment_text,
    with_segment_times,
    with_segments_joined,
)
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.ui.common.dialog_picker_dialog import DialogPickerDialog
from easy_saga.ui.episode.rushes.clip_block import ClipBlock
from easy_saga.ui.episode.rushes.rushes_tab import RushesTab

ClipBlocksGetter = Callable[[], list[ClipBlock]]  # the blocks a tab shows (a rush's volume change goes to all)
Clip = tuple[Path, int]  # (rush path, row of the clip in its transcript)


class ClipEditing(QObject):
    """The edits made on a take's block in Rushes ▸ Characters and Rushes ▸ Takes, in one place."""

    clips_changed = Signal()  # a clip was set aside, unlinked, linked or moved: the lists change

    def __init__(self, rushes_tab: RushesTab, dialog_parent: QWidget, list_shown_blocks: ClipBlocksGetter) -> None:
        super().__init__(dialog_parent)
        self._rushes_tab = rushes_tab
        self._dialog_parent = dialog_parent
        self._list_shown_blocks = list_shown_blocks
        self.is_writing = False

    def build_clip_block(self, rush_path: Path, row: int) -> ClipBlock | None:
        """The block of clip `row` of this rush, its edits connected (None: the rush is not there)."""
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
        clip_block.kind_chosen.connect(lambda take_kind: self.set_kind(clip_block.rush_path, clip_block.row, take_kind))
        clip_block.unlink_requested.connect(lambda: self.unlink_clip(clip_block.rush_path, clip_block.row))
        clip_block.move_requested.connect(
            lambda: self.move_clip(clip_block.rush_path, clip_block.row, clip_block.segment.text)
        )
        clip_block.text_edited.connect(lambda text: self._set_text(clip_block, text))
        clip_block.gain_changed.connect(
            lambda rush_gain, is_finished: self._set_rush_gain(clip_block, rush_gain, is_finished)
        )
        clip_block.times_changed.connect(lambda start, end: self._set_times(clip_block, start, end))
        return clip_block

    def set_kind(self, rush_path: Path, row: int, take_kind: TakeKind | None) -> None:
        """The user chose the clip's kind (None: no kind); Outtake, Blooper set it aside: `clips_changed`."""
        self.set_kinds([(rush_path, row)], take_kind)

    def set_kinds(self, clips: list[Clip], take_kind: TakeKind | None) -> None:
        """The same kind for several clips (each rush written once)."""
        self._edit_clips(clips, lambda transcript, row: with_clip_kind(transcript, row, take_kind))
        if take_kind in SET_ASIDE_KINDS:
            self.clips_changed.emit()

    def link_clip(self, rush_path: Path, row: int, dialog_line: DialogLine, last_row: int | None = None) -> None:
        """Clip `row` (joined first with the lines up to `last_row`) linked by the user to `dialog_line`."""
        transcript = self._rushes_tab.get_transcript(rush_path)
        if transcript is None:
            return
        if last_row is not None and last_row > row:
            transcript = with_segments_joined(transcript, row, last_row)
        clip_link = ClipLink(dialog_line.line_index, dialog_line.text)
        self._write(with_clip_linked(transcript, row, clip_link))
        self.clips_changed.emit()

    def move_clip(self, rush_path: Path, row: int, clip_text: str) -> None:
        """Move to another line…: the picker opens on the dialog closest to the clip's words."""
        dialog_lines = self._rushes_tab.dialog_linking.dialog_lines
        dialog_picker = DialogPickerDialog(dialog_lines, clip_text, self._dialog_parent)
        if dialog_picker.exec() and (chosen_dialog := dialog_picker.get_chosen_dialog()) is not None:
            self.link_clip(rush_path, row, chosen_dialog)
        dialog_picker.deleteLater()

    def _set_text(self, clip_block: ClipBlock, text: str) -> None:
        self._edit(clip_block.rush_path, lambda transcript: with_segment_text(transcript, clip_block.row, text))
        self._read_segment_again(clip_block)

    def _set_times(self, clip_block: ClipBlock, start_seconds: float, end_seconds: float) -> None:
        """The clip trimmed or extended: its new times go to the rush's transcript (and its SRT)."""
        self._edit(
            clip_block.rush_path,
            lambda transcript: with_segment_times(transcript, clip_block.row, start_seconds, end_seconds),
        )
        self._read_segment_again(clip_block)

    def _read_segment_again(self, clip_block: ClipBlock) -> None:
        """The block holds its clip as it is saved."""
        transcript = self._rushes_tab.get_transcript(clip_block.rush_path)
        if transcript is not None and clip_block.row < len(transcript.segments):
            clip_block.segment = transcript.segments[clip_block.row]

    def _set_rush_gain(self, changed_block: ClipBlock, rush_gain: RushGain, is_finished: bool) -> None:
        """A clip's volume changed: the rush's gain, also in its other clips and its block of the Rushes tab."""
        for clip_block in self._list_shown_blocks():
            if clip_block is not changed_block and clip_block.rush_path == changed_block.rush_path:
                clip_block.volume.set_gain(rush_gain)
        self.is_writing = True
        self._rushes_tab.set_rush_gain(changed_block.rush_path, rush_gain, is_finished)
        self.is_writing = False

    def unlink_clip(self, rush_path: Path, row: int) -> None:
        """The clip is not a take of its dialog: it leaves the lists."""
        self.unlink_clips([(rush_path, row)])

    def unlink_clips(self, clips: list[Clip]) -> None:
        """Several clips unlinked at once (each rush written once)."""
        self._edit_clips(clips, with_clip_unlinked)
        self.clips_changed.emit()

    def _edit_clips(self, clips: list[Clip], edit_clip: Callable[[RushTranscript, int], RushTranscript]) -> None:
        """Apply `edit_clip` to each clip, one write per rush."""
        rows_by_rush: dict[Path, list[int]] = {}
        for rush_path, row in clips:
            rows_by_rush.setdefault(rush_path, []).append(row)
        for rush_path, rows in rows_by_rush.items():
            self._edit(rush_path, lambda transcript, rows=rows: _edit_rows(transcript, rows, edit_clip))

    def _edit(self, rush_path: Path, edit_transcript: Callable[[RushTranscript], RushTranscript]) -> None:
        """Apply an edit to the clip's rush transcript, through the Rushes tab (shown there, saved)."""
        transcript = self._rushes_tab.get_transcript(rush_path)
        if transcript is not None:
            self._write(edit_transcript(transcript))

    def _write(self, transcript: RushTranscript) -> None:
        self.is_writing = True
        self._rushes_tab.set_transcript(transcript)
        self.is_writing = False


def _edit_rows(
    transcript: RushTranscript, rows: list[int], edit_clip: Callable[[RushTranscript, int], RushTranscript]
) -> RushTranscript:
    for row in rows:
        transcript = edit_clip(transcript, row)
    return transcript
