"""The finished episode's player in Finish ▸ SRT Analysis: the sound library's player (`AudioPlayerBlock`) with what
subtitles need: the playhead's time given to the owner (the table follows it), and a passage selected on the
waveform made a new subtitle (right-click ▸ Add a subtitle for the selection; the volume entries stay)."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QMenu

from easy_saga.ui.common.audio_player_block import AudioPlayerBlock


class FinalAudioPlayer(AudioPlayerBlock):
    """The finished episode's player: its playhead followed by the subtitles, a selected passage made a subtitle."""

    position_changed = Signal(float)  # seconds: the playback moved
    subtitle_requested = Signal(float, float)  # (start, end) of the selected passage

    def on_position(self, seconds: float) -> None:
        super().on_position(seconds)
        self.position_changed.emit(seconds)

    def read_playhead(self) -> float:
        """The playhead's time, in seconds (0 before the audio is loaded)."""
        return self.playback.get_position_seconds() if self.is_loaded() else 0.0

    def build_waveform_menu(self) -> QMenu:
        waveform_menu = super().build_waveform_menu()
        selection = self.waveform_view.get_selection()
        first_action = waveform_menu.actions()[0] if waveform_menu.actions() else None
        add_action = waveform_menu.addAction(self.tr("Add a subtitle for the selection"))
        add_action.setEnabled(self.is_loaded() and selection is not None)
        if selection is None:
            add_action.setToolTip(self.tr("Select a passage first: drag on the waveform"))
        else:
            add_action.triggered.connect(lambda: self.subtitle_requested.emit(*selection))
        if first_action is not None:  # the subtitle first, then the volume's entries
            waveform_menu.removeAction(add_action)
            waveform_menu.insertAction(first_action, add_action)
            waveform_menu.insertSeparator(first_action)
        waveform_menu.setToolTipsVisible(True)
        return waveform_menu
