"""Play the rush: Qt's media player, seen as play / pause / stop / seek in seconds.

Qt ignores a position asked while it still loads the file, then reports 0: such a position is kept and applied
once the file is loaded, so a click (on the waveform, a transcript line…) is never lost.
"""

from pathlib import Path

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer


class RushPlayback(QObject):
    """One audio file at a time; tells where the playback is and whether it plays."""

    position_changed = Signal(float)  # seconds from the start
    playing_changed = Signal(bool)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._audio_output = QAudioOutput(self)
        self._media_player = QMediaPlayer(self)
        self._media_player.setAudioOutput(self._audio_output)
        self._media_player.positionChanged.connect(self._on_position_changed)
        self._media_player.playbackStateChanged.connect(self._on_playback_state_changed)
        self._media_player.mediaStatusChanged.connect(self._on_media_status_changed)
        self._pending_position_ms: int | None = None  # asked before the file was loaded

    def load(self, audio_path: Path) -> None:
        """Get ready to play `audio_path` from its start (stops the previous file)."""
        self._pending_position_ms = None
        self._media_player.stop()
        self._media_player.setSource(QUrl.fromLocalFile(str(audio_path)))
        self.position_changed.emit(0.0)

    def unload(self) -> None:
        self._media_player.stop()
        self._media_player.setSource(QUrl())

    def is_playing(self) -> bool:
        return self._media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState

    def get_position_seconds(self) -> float:
        if self._pending_position_ms is not None:
            return self._pending_position_ms / 1000
        return self._media_player.position() / 1000

    def toggle_play_pause(self) -> None:
        if self.is_playing():
            self._media_player.pause()
        else:
            self._media_player.play()

    def pause(self) -> None:
        if self.is_playing():
            self._media_player.pause()

    def stop(self) -> None:
        """Stop and go back to the start."""
        self._media_player.stop()
        self._set_position_ms(0)
        self.position_changed.emit(0.0)

    def seek(self, seconds: float) -> None:
        """Go to `seconds`, playing or paused as before."""
        self._set_position_ms(max(0, round(seconds * 1000)))
        self.position_changed.emit(max(0.0, seconds))

    def _set_position_ms(self, position_milliseconds: int) -> None:
        if self._is_media_loaded():
            self._pending_position_ms = None
            self._media_player.setPosition(position_milliseconds)
        else:
            self._pending_position_ms = position_milliseconds  # applied in _on_media_status_changed

    def _is_media_loaded(self) -> bool:
        return self._media_player.mediaStatus() in (
            QMediaPlayer.MediaStatus.LoadedMedia,
            QMediaPlayer.MediaStatus.BufferingMedia,
            QMediaPlayer.MediaStatus.BufferedMedia,
            QMediaPlayer.MediaStatus.EndOfMedia,
        )

    def _on_media_status_changed(self, _media_status: QMediaPlayer.MediaStatus) -> None:
        if self._pending_position_ms is not None and self._is_media_loaded():
            pending_position_ms = self._pending_position_ms
            self._pending_position_ms = None
            self._media_player.setPosition(pending_position_ms)

    def _on_position_changed(self, position_milliseconds: int) -> None:
        if self._pending_position_ms is not None:
            return  # the player still loads: it would report 0, not the position asked
        self.position_changed.emit(position_milliseconds / 1000)

    def _on_playback_state_changed(self, _playback_state: QMediaPlayer.PlaybackState) -> None:
        self.playing_changed.emit(self.is_playing())
