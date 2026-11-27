"""A small player for one audio file at a time: its name, its waveform and the controller, as in a rush's block.

`load(path)` reads the file's header and waveform peaks in the background (the latest request wins: browsing a list
quickly never shows an old file), then shows the waveform; `play=True` starts it as soon as it is read. The waveform,
the playback and the controller are the Rushes tab's (`waveform_view.py`, `audio_playback.py`, `transport_bar.py`):
a click on the waveform seeks, the wheel zooms, the time code field moves the playhead. A file that cannot be read
says so in the block.

A drag up or down on the waveform changes the volume of the selection, or of the whole sound (`audio_volume.py`, as
in a rush): drawn, heard, noted "Volume changed", reset from the waveform's right-click menu. The owner keeps it
(`gain_changed`) and gives it back when it loads the sound again (`load(..., gain)`). The file is never changed.
"""

from functools import partial
from pathlib import Path

from PySide6.QtCore import QPoint, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMenu, QVBoxLayout, QWidget

from easy_saga.audio.audio_file_info import AudioFileInfo, read_audio_file_info
from easy_saga.audio.waveform_peaks import WaveformPeaks, compute_waveform_peaks
from easy_saga.core.episode.rushes.rush_gain import RushGain
from easy_saga.ui.common.audio_playback import AudioPlayback
from easy_saga.ui.common.audio_volume import AudioVolume
from easy_saga.ui.common.background_task import BackgroundTask
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.spacing import SPACING_S
from easy_saga.ui.common.theme.style_state import set_style_role, set_text_role
from easy_saga.ui.common.transport_bar import TransportBar
from easy_saga.ui.common.waveform_view import WaveformView

PLAYER_WAVEFORM_HEIGHT = 90


class AudioPlayerBlock(QFrame):
    gain_changed = Signal(object, object)  # (Path, RushGain): the sound's volume changes, once a drag is let go

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        set_style_role(self, "card")
        self._audio_path: Path | None = None
        self._audio_info: AudioFileInfo | None = None
        self._is_loading = False
        self._has_failed = False
        self._play_when_loaded = False
        self._gain_when_loaded = RushGain()
        self.file_name_label = QLabel()
        set_text_role(self.file_name_label, "section")
        self.status_label = QLabel()
        set_text_role(self.status_label, "muted")
        self.waveform_view = WaveformView()
        self.waveform_view.setFixedHeight(PLAYER_WAVEFORM_HEIGHT)
        self.transport_bar = TransportBar()
        self.playback = AudioPlayback(self)
        self.volume_note_label = QLabel()
        set_text_role(self.volume_note_label, "muted")
        self.volume = AudioVolume(self.waveform_view, self.playback, self.volume_note_label)
        self.header_layout = QHBoxLayout()  # the owner may add its own controls at the right (e.g. Auto play)
        self._build_layout()
        self._connect_parts()
        self._show_waveform(False)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def load(self, audio_path: Path, play: bool = False, gain: RushGain = RushGain()) -> None:
        """Show and get ready to play `audio_path` (read in the background) with its volume changes (`gain`);
        `play`: start once it is read."""
        if audio_path == self._audio_path and self._audio_info is not None:
            if play and not self.playback.is_playing():
                self.playback.seek(0.0)
                self.playback.toggle_play_pause()
            return
        self.playback.unload()
        self.volume.set_gain(RushGain())  # the previous sound's changes are not this one's
        self._audio_path, self._audio_info = audio_path, None
        self._is_loading, self._has_failed, self._play_when_loaded = True, False, play
        self._gain_when_loaded = gain
        self._show_waveform(False)
        self.retranslate()
        load_task = BackgroundTask(_read_audio_file, audio_path)
        load_task.signals.succeeded.connect(partial(self._on_loaded, audio_path))
        load_task.signals.failed.connect(partial(self._on_load_failed, audio_path))
        load_task.start()

    def clear(self) -> None:
        """No file: the playback stops and the block says so."""
        self.release()
        self._audio_path, self._audio_info, self._is_loading, self._has_failed = None, None, False, False
        self._show_waveform(False)
        self.retranslate()

    def is_loaded(self) -> bool:
        return self._audio_info is not None

    def get_audio_path(self) -> Path | None:
        return self._audio_path

    def toggle_play_pause(self) -> None:
        if self.is_loaded():
            self.playback.toggle_play_pause()

    def release(self) -> None:
        """Stop the sound and free the file."""
        self.playback.unload()

    def build_waveform_menu(self) -> QMenu:
        """The waveform's right-click menu: reset the volume of the selection or of the whole sound."""
        waveform_menu = QMenu(self)
        self.volume.add_reset_entries(
            waveform_menu,
            self.waveform_view.get_selection(),
            whole_file_text=self.tr("Reset volume of the whole sound"),
        )
        return waveform_menu

    def retranslate(self) -> None:
        self.volume.retranslate()
        if self._audio_path is None:
            self.file_name_label.setText(self.tr("No sound selected"))
            self.file_name_label.setToolTip("")
        else:
            self.file_name_label.setText(self._audio_path.name)
            self.file_name_label.setToolTip(str(self._audio_path))
        if self._has_failed:
            self.status_label.setText(self.tr("Cannot read this file."))
        elif self._is_loading:
            self.status_label.setText(self.tr("Loading…"))
        else:
            self.status_label.setText("")

    def _build_layout(self) -> None:
        self.header_layout.addWidget(self.file_name_label)
        self.header_layout.addWidget(self.status_label)
        self.header_layout.addWidget(self.volume_note_label, stretch=1)
        block_layout = QVBoxLayout(self)
        block_layout.setSpacing(SPACING_S)
        block_layout.addLayout(self.header_layout)
        block_layout.addWidget(self.waveform_view)
        block_layout.addWidget(self.transport_bar)

    def _connect_parts(self) -> None:
        self.playback.position_changed.connect(self._on_position_changed)
        self.playback.playing_changed.connect(self.transport_bar.set_playing)
        self.waveform_view.seek_requested.connect(self.playback.seek)
        self.transport_bar.play_pause_clicked.connect(self.toggle_play_pause)
        self.transport_bar.stop_clicked.connect(self.playback.stop)
        self.transport_bar.zoom_in_clicked.connect(self.waveform_view.zoom_in)
        self.transport_bar.zoom_out_clicked.connect(self.waveform_view.zoom_out)
        self.transport_bar.fit_clicked.connect(self.waveform_view.fit_whole_file)
        self.transport_bar.time_code_entered.connect(self._go_to_time)
        self.volume.gain_changed.connect(self._on_gain_changed)
        self.waveform_view.context_menu_requested.connect(self._show_waveform_menu)

    def _on_loaded(self, audio_path: Path, read_file: tuple[AudioFileInfo, WaveformPeaks]) -> None:
        if audio_path != self._audio_path:
            return  # another file was asked for meanwhile
        self._audio_info, waveform_peaks = read_file
        self._is_loading = False
        self.waveform_view.show_peaks(waveform_peaks, self._audio_info.duration_seconds)
        self.transport_bar.set_duration(self._audio_info.duration_seconds)
        self.playback.load(audio_path)
        self.volume.set_gain(self._gain_when_loaded)
        self._show_waveform(True)
        self.retranslate()
        if self._play_when_loaded:
            self.playback.toggle_play_pause()

    def _on_gain_changed(self, rush_gain: RushGain, is_finished: bool) -> None:
        if is_finished and self._audio_path is not None:
            self.gain_changed.emit(self._audio_path, rush_gain)

    def _show_waveform_menu(self, global_position: QPoint) -> None:
        if self.is_loaded():
            waveform_menu = self.build_waveform_menu()
            waveform_menu.exec(global_position)
            waveform_menu.deleteLater()

    def _on_load_failed(self, audio_path: Path, _error_message: str) -> None:
        if audio_path == self._audio_path:
            self._is_loading, self._has_failed = False, True
            self.retranslate()

    def _on_position_changed(self, seconds: float) -> None:
        self.transport_bar.set_position(seconds)
        self.waveform_view.set_playhead(seconds, self.playback.is_playing())

    def _go_to_time(self, seconds: float) -> None:
        if self.is_loaded():
            self.playback.seek(seconds)
            self.waveform_view.center_on(seconds)

    def _show_waveform(self, is_shown: bool) -> None:
        self.waveform_view.setVisible(is_shown)
        self.transport_bar.setVisible(is_shown)


def _read_audio_file(audio_path: Path) -> tuple[AudioFileInfo, WaveformPeaks]:
    """Background task: the header and the waveform peaks of an audio file."""
    return read_audio_file_info(audio_path), compute_waveform_peaks(audio_path)
