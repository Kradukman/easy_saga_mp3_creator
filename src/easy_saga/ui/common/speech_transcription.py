"""Speech to text of the rushes: one rush at a time for the whole app, the others wait their turn.

Whisper already uses the cores it is given: two transcriptions at once would each go at half speed. The lines found
are sent as they come (`segment_found`), so a rush can be read and clicked before its end. Quitting the app cancels
the running transcription; a cancelled one is never saved. Each finished rush records the model's speed on this
computer (shown in Tools > Rush analysis…).
"""

import time
from functools import partial
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from easy_saga.audio.audio_file_info import read_audio_file_info
from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.rush_transcript import build_rush_transcript
from easy_saga.ml.speech_transcriber import SpeechTranscriber
from easy_saga.ui.common.ai_models import (
    MeasuredSpeed,
    get_chosen_speech_model,
    get_shared_speech_transcriber,
    record_model_speed,
)
from easy_saga.ui.common.background_queue import CancellableTaskQueue, CancelCheck
from easy_saga.ui.common.background_task import BackgroundTask

_shared_transcription: "RushTranscription | None" = None


def get_rush_transcription() -> "RushTranscription":
    """The app's transcription queue (created on first use)."""
    global _shared_transcription
    if _shared_transcription is None:
        _shared_transcription = RushTranscription()
    return _shared_transcription


class _TranscriptionSignals(QObject):
    """Made on the GUI thread: what the worker emits reaches the GUI thread."""

    segment_found = Signal(object)  # SubtitleSegment
    progressed = Signal(int)  # percent


class RushTranscription(CancellableTaskQueue):
    """The queue of rushes to transcribe (`background_queue.py`); each signal carries the rush's path."""

    started = Signal(object)  # Path
    segment_found = Signal(object, object)  # (Path, SubtitleSegment)
    progressed = Signal(object, int)  # (Path, percent)
    finished = Signal(object, object)  # (Path, RushTranscript)

    def build_task(self, rush_path: Path, _payload: object, is_cancelled: CancelCheck) -> BackgroundTask:
        running_signals = _TranscriptionSignals()
        running_signals.segment_found.connect(partial(self._on_segment_found, rush_path))
        running_signals.progressed.connect(partial(self._on_progressed, rush_path))
        self.running_helpers = [running_signals]
        self._running_model_key = get_chosen_speech_model().key
        return BackgroundTask(
            _transcribe_rush, get_shared_speech_transcriber(), rush_path, running_signals, is_cancelled
        )

    def on_started(self, rush_path: Path) -> None:
        self.started.emit(rush_path)

    def on_succeeded(self, rush_path: Path, _payload: object, transcription_result: "_TranscriptionResult") -> None:
        language, segments, measured_speed = transcription_result
        if measured_speed is not None:
            record_model_speed(self._running_model_key, measured_speed)
        try:
            transcript = build_rush_transcript(rush_path, language, segments)
        except OSError as error:  # the file went away meanwhile
            self.failed.emit(rush_path, str(error))
        else:
            self.finished.emit(rush_path, transcript)

    def _on_segment_found(self, rush_path: Path, segment: SubtitleSegment) -> None:
        if rush_path == self.running_key:
            self.segment_found.emit(rush_path, segment)

    def _on_progressed(self, rush_path: Path, percent_done: int) -> None:
        if rush_path == self.running_key:
            self.progressed.emit(rush_path, percent_done)


_TranscriptionResult = tuple[str, tuple[SubtitleSegment, ...], MeasuredSpeed | None]


def _transcribe_rush(
    transcriber: SpeechTranscriber, rush_path: Path, running_signals: _TranscriptionSignals, is_cancelled: CancelCheck
) -> _TranscriptionResult:
    """Run in the background: only emits signals, never touches a widget.

    The speed is measured without the model's loading (done once per session), so it tells what a rush costs."""
    transcriber.load_model()
    start_time = time.monotonic()
    language, segments = transcriber.transcribe(
        rush_path, running_signals.segment_found.emit, running_signals.progressed.emit, is_cancelled
    )
    elapsed_seconds = time.monotonic() - start_time
    try:
        audio_seconds = read_audio_file_info(rush_path).duration_seconds
    except Exception:  # a format soundfile cannot read the header of: no speed this time
        return language, segments, None
    return language, segments, MeasuredSpeed(audio_seconds, elapsed_seconds)
