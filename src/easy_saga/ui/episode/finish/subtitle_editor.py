"""Every change the user makes to the finished episode's subtitles, from the table and the waveform: the changes of
`core/.../subtitle_editing.py`, then the table shown again and `subtitles_changed` (saved with the episode)."""

from collections.abc import Callable

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QDialog

from easy_saga.core.episode.finish.final_subtitles import FinalSubtitles
from easy_saga.core.episode.finish.finish_script_items import FinishScriptItem
from easy_saga.core.episode.finish.subtitle_editing import (
    can_split_row,
    with_added_row,
    with_row_linked,
    with_row_split,
    with_row_text,
    with_row_times,
    with_row_unlinked,
    with_rows_checked,
    with_rows_joined,
    with_rows_kind,
    with_rows_speaker,
    without_row,
)
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.ui.common.dialog_picker_dialog import DialogPickerDialog
from easy_saga.ui.episode.finish.subtitle_table import SubtitleTable


class SubtitleEditor(QObject):
    """Every change the user makes to the finished episode's subtitles, from the table and the waveform."""

    subtitles_changed = Signal(object)  # FinalSubtitles: changed by the user

    def __init__(self, table: SubtitleTable, read_playhead: Callable[[], float]) -> None:
        super().__init__(table)
        self.table = table
        self._read_playhead = read_playhead
        self.subtitles = FinalSubtitles()
        self._script_items: tuple[FinishScriptItem, ...] = ()
        table.set_split_checker(lambda row_index: can_split_row(self.subtitles.rows[row_index], read_playhead()))
        table.text_edited.connect(lambda row_index, text: self._change(with_row_text(self.subtitles, row_index, text)))
        table.times_edited.connect(
            lambda row_index, start, end: self._change(with_row_times(self.subtitles, row_index, start, end))
        )
        table.kind_chosen.connect(lambda indexes, kind: self._change(with_rows_kind(self.subtitles, indexes, kind)))
        table.speaker_chosen.connect(
            lambda indexes, speaker: self._change(with_rows_speaker(self.subtitles, indexes, speaker))
        )
        table.checked_chosen.connect(
            lambda indexes, is_checked: self._change(with_rows_checked(self.subtitles, indexes, is_checked))
        )
        table.delete_requested.connect(lambda row_index: self._change(without_row(self.subtitles, row_index)))
        table.join_requested.connect(lambda row_index: self._change(with_rows_joined(self.subtitles, row_index)))
        table.split_requested.connect(self._split_at_playhead)
        table.link_requested.connect(self.link_row)
        table.unlink_requested.connect(lambda row_index: self._change(with_row_unlinked(self.subtitles, row_index)))

    def show_subtitles(self, subtitles: FinalSubtitles) -> None:
        """The subtitles as saved or analysed (no `subtitles_changed`)."""
        self.subtitles = subtitles
        self.table.set_rows_of(subtitles.rows)

    def set_script_items(self, script_items: tuple[FinishScriptItem, ...]) -> None:
        """What a row can be linked to (the script's dialogs and sounds), and the characters it can be given."""
        self._script_items = script_items
        speakers = sorted({item.speaker for item in script_items if item.speaker}, key=str.casefold)
        self.table.set_character_names(tuple(speakers))

    def add_row(self, start_seconds: float, end_seconds: float) -> None:
        """A new row for a passage of the waveform, its text opened for typing."""
        self._change(with_added_row(self.subtitles, start_seconds, end_seconds))
        new_index = next(
            index
            for index, row in enumerate(self.subtitles.rows)
            if row.start_seconds == start_seconds and not row.text
        )
        self.table.edit_text(new_index)

    def check_all(self) -> None:
        """Mark every row checked."""
        self._change(with_rows_checked(self.subtitles, list(range(len(self.subtitles.rows))), True))

    def link_row(self, row_index: int) -> None:
        """Choose the script line the row shows (a search over the script's dialogs and sounds)."""
        lines = tuple(DialogLine(item.line_index, item.speaker, "", item.shown_text) for item in self._script_items)
        row = self.subtitles.rows[row_index]
        picker = DialogPickerDialog(lines, row.heard_text or row.text, self.table)
        chosen_dialog = picker.get_chosen_dialog() if picker.exec() == QDialog.DialogCode.Accepted else None
        picker.deleteLater()  # parented to the table: else one more hidden dialog stays for each pick
        if chosen_dialog is None:
            return
        chosen_line_index = chosen_dialog.line_index
        chosen_item = next(item for item in self._script_items if item.line_index == chosen_line_index)
        self._change(with_row_linked(self.subtitles, row_index, chosen_item))

    def _split_at_playhead(self, row_index: int) -> None:
        playhead_seconds = self._read_playhead()
        if can_split_row(self.subtitles.rows[row_index], playhead_seconds):
            self._change(with_row_split(self.subtitles, row_index, playhead_seconds))

    def _change(self, subtitles: FinalSubtitles) -> None:
        self.show_subtitles(subtitles)
        self.subtitles_changed.emit(subtitles)
