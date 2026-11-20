"""Play the rush: Qt's media player, seen as play / pause / stop / seek in seconds."""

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

    def load(self, audio_path: Path) -> None:
        """Get ready to play `audio_path` from its start (stops the previous file)."""
        self._media_player.stop()
        self._media_player.setSource(QUrl.fromLocalFile(str(audio_path)))
        self.position_changed.emit(0.0)

    def unload(self) -> None:
        self._media_player.stop()
        self._media_player.setSource(QUrl())

    def is_playing(self) -> bool:
        return self._media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState

    def get_position_seconds(self) -> float:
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
        self._media_player.setPosition(0)
        self.position_changed.emit(0.0)

    def seek(self, seconds: float) -> None:
        """Go to `seconds`, playing or paused as before."""
        self._media_player.setPosition(max(0, round(seconds * 1000)))
        self.position_changed.emit(max(0.0, seconds))

    def _on_position_changed(self, position_milliseconds: int) -> None:
        self.position_changed.emit(position_milliseconds / 1000)

    def _on_playback_state_changed(self, _playback_state: QMediaPlayer.PlaybackState) -> None:
        self.playing_changed.emit(self.is_playing())
