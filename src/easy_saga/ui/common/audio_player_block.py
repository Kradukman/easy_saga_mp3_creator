"""A small player for one audio file at a time: its name and status, then the waveform and the controller of every
audio block (`audio_block.py`, its parent).

`load(path)` reads the file's header and waveform peaks in the background (the latest request wins: browsing a list
quickly never shows an old file; the peaks come from the cache when the file did not change), then shows the
waveform; `play=True` starts it as soon as it is read. A file that cannot be read says so in the block. The volume
changes drawn on the waveform go to the owner (`gain_changed`), who gives them back when it loads the sound again
(`load(..., gain)`). The file is never changed. Used by the sound library; the Sound design tab's recommendations
inherit it (`recommendation_block.py`). The owner may add its own controls to `header_layout` (e.g. Auto play).
"""

from functools import partial
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLabel, QMenu, QWidget

from easy_saga.audio.audio_file_info import AudioFileInfo, read_audio_file_info
from easy_saga.audio.waveform_peaks import WaveformPeaks
from easy_saga.audio.waveform_peaks_cache import get_waveform_peaks
from easy_saga.core.episode.rushes.rush_gain import RushGain
from easy_saga.ui.common.audio_block import AudioBlock, get_waveform_cache_folder
from easy_saga.ui.common.background_task import BackgroundTask
from easy_saga.ui.common.theme.style_state import set_text_role

PLAYER_WAVEFORM_HEIGHT = 90


class AudioPlayerBlock(AudioBlock):
    """A small player for one audio file at a time, loaded in the background (see the module's docstring)."""

    gain_changed = Signal(object, object)  # (Path, RushGain): the sound's volume changes, once a drag is let go

    def __init__(self, parent: QWidget | None = None) -> None:
        self._audio_path: Path | None = None
        self._is_loading = False
        self._has_failed = False
        self._play_when_loaded = False
        self._gain_when_loaded = RushGain()
        self.file_name_label = QLabel()
        self.status_label = QLabel()
        super().__init__(PLAYER_WAVEFORM_HEIGHT, parent=parent)
        set_text_role(self.file_name_label, "section")
        set_text_role(self.status_label, "muted")
        self.header_layout.addWidget(self.file_name_label)
        self.header_layout.addWidget(self.status_label)
        self.header_layout.addWidget(self.volume_note_label, stretch=1)
        self.volume.gain_changed.connect(self._on_gain_changed)
        self.retranslate()

    def load(self, audio_path: Path, play: bool = False, gain: RushGain = RushGain()) -> None:
        """Show and get ready to play `audio_path` (read in the background) with its volume changes (`gain`);
        `play`: start once it is read."""
        if audio_path == self._audio_path and self.is_loaded():
            if play and not self.playback.is_playing():
                self.playback.seek(0.0)
                self.playback.toggle_play_pause()
            return
        self.forget_audio()
        self.volume.set_gain(RushGain())  # the previous sound's changes are not this one's
        self._audio_path = audio_path
        self._is_loading, self._has_failed, self._play_when_loaded = True, False, play
        self._gain_when_loaded = gain
        self.retranslate()
        load_task = BackgroundTask(_read_audio_file, audio_path, get_waveform_cache_folder())
        load_task.signals.succeeded.connect(partial(self._on_loaded, audio_path))
        load_task.signals.failed.connect(partial(self._on_load_failed, audio_path))
        load_task.start()

    def clear(self) -> None:
        """No file: the playback stops and the block says so."""
        self.forget_audio()
        self._audio_path, self._is_loading, self._has_failed = None, False, False
        self.retranslate()

    def get_audio_path(self) -> Path | None:
        """The file shown, or None."""
        return self._audio_path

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
        super().retranslate()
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

    def _on_loaded(self, audio_path: Path, read_file: tuple[AudioFileInfo, WaveformPeaks]) -> None:
        if audio_path != self._audio_path:
            return  # another file was asked for meanwhile
        audio_info, waveform_peaks = read_file
        self._is_loading = False
        self.show_audio(audio_path, waveform_peaks, audio_info.duration_seconds, self._gain_when_loaded)
        self.retranslate()
        if self._play_when_loaded:
            self.playback.toggle_play_pause()

    def _on_gain_changed(self, rush_gain: RushGain, is_finished: bool) -> None:
        if is_finished and self._audio_path is not None:
            self.gain_changed.emit(self._audio_path, rush_gain)

    def _on_load_failed(self, audio_path: Path, _error_message: str) -> None:
        if audio_path == self._audio_path:
            self._is_loading, self._has_failed = False, True
            self.retranslate()


def _read_audio_file(audio_path: Path, cache_folder: Path) -> tuple[AudioFileInfo, WaveformPeaks]:
    """Background task: the header and the waveform peaks of an audio file (saved peaks when it did not change)."""
    return read_audio_file_info(audio_path), get_waveform_peaks(audio_path, cache_folder)
