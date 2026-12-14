"""Play an audio file (a rush, a sound of the library): play / pause / stop / seek, with its volume changes heard.

Qt's media player cannot make a passage louder (its volume stops at 1.0, for the whole file), so the app plays the
rush itself: `GainedAudioReader` reads the file block by block and applies the gain, and Qt's `QAudioSink` pulls
the samples from a small device. The file is only read. A seek or a pause restarts the sink at the new place.
A device that does not take the file's rate or channels (Windows, some Linux devices) gets its own preferred ones:
the reader converts.
"""

from pathlib import Path

from PySide6.QtCore import QIODevice, QObject, QTimer, Signal
from PySide6.QtMultimedia import QAudio, QAudioDevice, QAudioFormat, QAudioSink, QMediaDevices

from easy_saga.audio.gained_audio_stream import GainedAudioReader, GainFactors, no_gain

_POSITION_INTERVAL_MS = 30  # how often the playhead moves while playing


class _ReaderDevice(QIODevice):
    """What the audio sink pulls its samples from: the reader's next frames."""

    def __init__(self, reader: GainedAudioReader, parent: QObject) -> None:
        super().__init__(parent)
        self._reader = reader
        self.open(QIODevice.OpenModeFlag.ReadOnly)

    def isSequential(self) -> bool:
        return True

    def readData(self, max_size: int) -> bytes:
        return self._reader.read(max_size // self._reader.bytes_per_frame)

    def writeData(self, _data: bytes) -> int:
        return -1

    def bytesAvailable(self) -> int:
        return self._reader.count_remaining_frames() * self._reader.bytes_per_frame + super().bytesAvailable()


class AudioPlayback(QObject):
    """One audio file at a time; tells where the playback is and whether it plays."""

    position_changed = Signal(float)  # seconds from the start
    playing_changed = Signal(bool)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._reader: GainedAudioReader | None = None
        self._gain_factors: GainFactors = no_gain
        self._audio_sink: QAudioSink | None = None
        self._is_playing = False
        self._position_seconds = 0.0  # where the playback starts (paused) or started (playing)
        self._position_timer = QTimer(self)
        self._position_timer.setInterval(_POSITION_INTERVAL_MS)
        self._position_timer.timeout.connect(self._on_position_timer)

    def load(self, audio_path: Path) -> None:
        """Get ready to play `audio_path` from its start (stops the previous file)."""
        self.unload()
        self._reader = GainedAudioReader(audio_path, self._gain_factors)
        self._position_seconds = 0.0
        self.position_changed.emit(0.0)

    def unload(self) -> None:
        """Stop and close the file."""
        self._stop_sink()
        if self._reader is not None:
            self._reader.close()
            self._reader = None

    def set_gain(self, gain_factors: GainFactors) -> None:
        """The rush's volume changes (heard from the next block, so a drag is heard while playing)."""
        self._gain_factors = gain_factors
        if self._reader is not None:
            self._reader.set_gain(gain_factors)

    def is_playing(self) -> bool:
        """True while playing."""
        return self._is_playing

    def get_position_seconds(self) -> float:
        """Where the playing is, in seconds (with what the sound card played since the last start)."""
        if self._is_playing and self._audio_sink is not None:
            return self._position_seconds + self._audio_sink.processedUSecs() / 1_000_000
        return self._position_seconds

    def toggle_play_pause(self) -> None:
        """Play, or pause when playing."""
        if self._is_playing:
            self.pause()
        else:
            self._play()

    def pause(self) -> None:
        """Pause, keeping the position."""
        if self._is_playing:
            self._position_seconds = self.get_position_seconds()
            self._stop_sink()

    def stop(self) -> None:
        """Stop and go back to the start."""
        self._stop_sink()
        self._position_seconds = 0.0
        self.position_changed.emit(0.0)

    def seek(self, seconds: float) -> None:
        """Go to `seconds`, playing or paused as before."""
        was_playing = self._is_playing
        self._stop_sink()
        self._position_seconds = max(0.0, seconds)
        self.position_changed.emit(self._position_seconds)
        if was_playing:
            self._play()

    def _play(self) -> None:
        if self._reader is None:
            return
        self._reader.seek(self._position_seconds)
        output_device = QMediaDevices.defaultAudioOutput()
        audio_sink = QAudioSink(output_device, self._build_format(output_device), self)
        audio_sink.stateChanged.connect(self._on_sink_state_changed)
        self._audio_sink = audio_sink
        self._is_playing = True
        audio_sink.start(_ReaderDevice(self._reader, audio_sink))
        self._position_timer.start()
        self.playing_changed.emit(True)

    def _build_format(self, output_device: QAudioDevice) -> QAudioFormat:
        """The file's rate and channels in float when the device takes them, else the device's own (the reader
        converts to them)."""
        self._reader.set_output_format(self._reader.sample_rate, self._reader.file_channel_count)  # as the file first
        audio_format = QAudioFormat()
        audio_format.setSampleRate(self._reader.sample_rate)
        audio_format.setChannelCount(self._reader.channel_count)
        audio_format.setSampleFormat(QAudioFormat.SampleFormat.Float)
        if output_device.isNull() or output_device.isFormatSupported(audio_format):
            return audio_format
        preferred_format = output_device.preferredFormat()
        audio_format.setSampleRate(preferred_format.sampleRate())
        audio_format.setChannelCount(min(max(preferred_format.channelCount(), 1), 2))
        self._reader.set_output_format(audio_format.sampleRate(), audio_format.channelCount())
        return audio_format

    def _stop_sink(self) -> None:
        self._position_timer.stop()
        if self._audio_sink is not None:
            audio_sink = self._audio_sink
            self._audio_sink = None
            audio_sink.stateChanged.disconnect(self._on_sink_state_changed)
            audio_sink.stop()
            audio_sink.deleteLater()
        if self._is_playing:
            self._is_playing = False
            self.playing_changed.emit(False)

    def _on_position_timer(self) -> None:
        self.position_changed.emit(self.get_position_seconds())

    def _on_sink_state_changed(self, sink_state: QAudio.State) -> None:
        """The reader gave its last samples (the sink is idle), or the sound device failed: the playback ends."""
        if sink_state in (QAudio.State.IdleState, QAudio.State.StoppedState):
            end_position = self.get_position_seconds()
            self._stop_sink()
            self._position_seconds = end_position
            self.position_changed.emit(end_position)
