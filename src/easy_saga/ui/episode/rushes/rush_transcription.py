"""Speech to text of the rushes: one rush at a time for the whole app, the others wait their turn.

Whisper already uses the cores it is given: two transcriptions at once would each go at half speed. The lines found
are sent as they come (`segment_found`), so a rush can be read and clicked before its end. Quitting the app cancels
the running transcription; a cancelled one is never saved. Each finished rush records the model's speed on this
computer (shown in Tools > Rush analysis…).
"""

import threading
import time
from functools import partial
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

from easy_saga.audio.audio_file_info import read_audio_file_info
from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.rush_transcript import build_rush_transcript
from easy_saga.ml.speech_transcriber import CancelCheck, SpeechTranscriber
from easy_saga.ui.common.ai_models import (
    MeasuredSpeed,
    get_chosen_speech_model,
    get_shared_speech_transcriber,
    record_speech_speed,
)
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


class RushTranscription(QObject):
    """The queue of rushes to transcribe; each signal carries the rush's path."""

    waiting = Signal(object)  # Path: queued behind another rush
    started = Signal(object)  # Path
    segment_found = Signal(object, object)  # (Path, SubtitleSegment)
    progressed = Signal(object, int)  # (Path, percent)
    finished = Signal(object, object)  # (Path, RushTranscript)
    failed = Signal(object, str)  # (Path, error message)
    cancelled = Signal(object)  # Path

    def __init__(self) -> None:
        super().__init__()
        self._waiting_paths: list[Path] = []
        self._running_path: Path | None = None
        self._cancel_event = threading.Event()
        self._running_signals: _TranscriptionSignals | None = None
        QApplication.instance().aboutToQuit.connect(self.cancel_all)

    def is_busy_with(self, rush_path: Path) -> bool:
        """True while the rush is transcribed or waiting for its turn."""
        return rush_path == self._running_path or rush_path in self._waiting_paths

    def request(self, rush_path: Path) -> None:
        """Transcribe the rush now, or after the ones before it."""
        if self.is_busy_with(rush_path):
            return
        self._waiting_paths.append(rush_path)
        if self._running_path is not None:
            self.waiting.emit(rush_path)
        self._start_next()

    def cancel(self, rush_path: Path) -> None:
        """Stop the rush's transcription, or take it out of the queue."""
        if rush_path in self._waiting_paths:
            self._waiting_paths.remove(rush_path)
            self.cancelled.emit(rush_path)
        elif rush_path == self._running_path:
            self._cancel_event.set()

    def cancel_all(self) -> None:
        """The app quits: empty the queue and stop the running transcription."""
        self._waiting_paths.clear()
        self._cancel_event.set()

    def _start_next(self) -> None:
        if self._running_path is not None or not self._waiting_paths:
            return
        rush_path = self._waiting_paths.pop(0)
        self._running_path = rush_path
        self._cancel_event = threading.Event()
        running_signals = _TranscriptionSignals()
        running_signals.segment_found.connect(partial(self._on_segment_found, rush_path))
        running_signals.progressed.connect(partial(self._on_progressed, rush_path))
        self._running_signals = running_signals
        transcription_task = BackgroundTask(
            _transcribe_rush,
            get_shared_speech_transcriber(),
            rush_path,
            running_signals,
            self._cancel_event.is_set,
        )
        transcription_task.signals.succeeded.connect(
            partial(self._on_succeeded, rush_path, get_chosen_speech_model().key)
        )
        transcription_task.signals.failed.connect(partial(self._on_failed, rush_path))
        self.started.emit(rush_path)
        transcription_task.start()

    def _on_segment_found(self, rush_path: Path, segment: SubtitleSegment) -> None:
        if rush_path == self._running_path:
            self.segment_found.emit(rush_path, segment)

    def _on_progressed(self, rush_path: Path, percent_done: int) -> None:
        if rush_path == self._running_path:
            self.progressed.emit(rush_path, percent_done)

    def _on_succeeded(self, rush_path: Path, model_key: str, transcription_result: "_TranscriptionResult") -> None:
        language, segments, measured_speed = transcription_result
        self._end_running()
        if measured_speed is not None:
            record_speech_speed(model_key, measured_speed)
        try:
            transcript = build_rush_transcript(rush_path, language, segments)
        except OSError as error:  # the file went away meanwhile
            self.failed.emit(rush_path, str(error))
        else:
            self.finished.emit(rush_path, transcript)
        self._start_next()

    def _on_failed(self, rush_path: Path, error_message: str) -> None:
        was_cancelled = self._cancel_event.is_set()
        self._end_running()
        if was_cancelled:
            self.cancelled.emit(rush_path)
        else:
            self.failed.emit(rush_path, error_message)
        self._start_next()

    def _end_running(self) -> None:
        self._running_path = None
        self._running_signals = None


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
