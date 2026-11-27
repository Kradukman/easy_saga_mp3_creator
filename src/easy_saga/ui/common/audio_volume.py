"""The volume changes of an audio file (a rush, a clip, a library sound): drawn on its waveform, heard through its
playback, listed in a note, reset from the waveform's right-click menu. Never written into the audio file.

The waveform view asks for a change (a drag up or down); this collaborator applies it to the rush's gain (core
functions), shows and plays it, and tells the owner (`gain_changed`) so it is saved.
"""

from functools import partial

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QLabel, QMenu

from easy_saga.audio.time_code import format_time_code
from easy_saga.core.episode.rushes.rush_gain import (
    RushGain,
    get_gain_factors,
    is_gain_changed_between,
    with_gain_added,
    with_gain_reset,
)
from easy_saga.ui.common.audio_playback import AudioPlayback
from easy_saga.ui.common.waveform_view import WaveformView


class AudioVolume(QObject):
    """The gain of one rush as one block shows and plays it."""

    gain_changed = Signal(object, bool)  # (the new RushGain, is the change finished: a drag let go, a reset)

    def __init__(self, waveform_view: WaveformView, playback: AudioPlayback, note_label: QLabel) -> None:
        super().__init__(waveform_view)
        self._waveform_view = waveform_view
        self._playback = playback
        self._note_label = note_label
        self.rush_gain = RushGain()
        waveform_view.gain_change_requested.connect(self._on_gain_change_requested)
        self._show_note()

    def set_gain(self, rush_gain: RushGain) -> None:
        """The rush's gain (saved, or changed elsewhere): drawn and played."""
        self.rush_gain = rush_gain
        self._waveform_view.set_gain(rush_gain)
        self._playback.set_gain(partial(get_gain_factors, rush_gain))
        self._show_note()

    def add_reset_entries(
        self,
        waveform_menu: QMenu,
        selection: tuple[float, float] | None,
        is_clip: bool = False,
        whole_file_text: str | None = None,
    ) -> None:
        """Reset volume of the selection (of the clip, in a clip block) and of the whole file ("Reset volume of the
        rush" unless `whole_file_text` says otherwise), when there is one to reset."""
        if is_clip:
            reset_selection_text = self.tr("Reset volume of the clip")
        else:
            reset_selection_text = self.tr("Reset volume of the selection")
        reset_selection_action = waveform_menu.addAction(reset_selection_text)
        reset_selection_action.setEnabled(selection is not None and is_gain_changed_between(self.rush_gain, *selection))
        if selection is not None:
            reset_selection_action.triggered.connect(
                lambda: self._change(with_gain_reset(self.rush_gain, *selection), True)
            )
        reset_rush_action = waveform_menu.addAction(whole_file_text or self.tr("Reset volume of the rush"))
        reset_rush_action.setEnabled(self.rush_gain.is_changed())
        reset_rush_action.triggered.connect(lambda: self._change(RushGain(), True))

    def retranslate(self) -> None:
        self._show_note()

    def _on_gain_change_requested(
        self, start_seconds: float, end_seconds: float, added_db: float, is_finished: bool
    ) -> None:
        self._change(with_gain_added(self.rush_gain, start_seconds, end_seconds, added_db), is_finished)

    def _change(self, rush_gain: RushGain, is_finished: bool) -> None:
        self.set_gain(rush_gain)
        self.gain_changed.emit(rush_gain, is_finished)

    def _show_note(self) -> None:
        """Volume changed, its tooltip listing the passages and their gains.

        The note keeps its room even when empty: showing it during a drag must not move the waveform under the mouse
        (a header that wraps would grow a row)."""
        note_text = self.tr("Volume changed")
        self._note_label.setMinimumWidth(self._note_label.fontMetrics().horizontalAdvance(note_text))
        self._note_label.setText(note_text if self.rush_gain.is_changed() else "")
        passage_lines = [
            f"{format_time_code(passage.start_seconds)} – {format_time_code(passage.end_seconds)}: "
            f"{passage.gain_db:+.1f} dB"
            for passage in self.rush_gain.passages
        ]
        self._note_label.setToolTip("\n".join(passage_lines))
