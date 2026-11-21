"""Find the voices of the rushes: one rush at a time for the whole app, the others wait their turn.

For a rush, each clip gets a voice signature (`ml/voice_embedder.py`, the chosen voice model), then the clips are
grouped by voice (`core/episode/rushes/voice_grouping.py`). The result carries the clips it was found for: a
transcript edited meanwhile is not given voices that no longer fit. Each finished rush records the model's speed on
this computer (shown in Tools > Rush analysis…). Quitting the app cancels the running search.
"""

import threading
import time
from collections.abc import Callable
from functools import partial
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.voice_grouping import group_voices
from easy_saga.ml.speech_transcriber import CancelCheck
from easy_saga.ml.voice_embedder import VoiceEmbedder
from easy_saga.ui.common.ai_models import (
    MeasuredSpeed,
    get_chosen_voice_model,
    get_shared_voice_embedder,
    record_model_speed,
)
from easy_saga.ui.common.background_task import BackgroundTask, ProgressSignals

_shared_voices: "RushVoices | None" = None

Segments = tuple[SubtitleSegment, ...]


def get_rush_voices() -> "RushVoices":
    """The app's queue of rushes whose voices are looked for (created on first use)."""
    global _shared_voices
    if _shared_voices is None:
        _shared_voices = RushVoices()
    return _shared_voices


class RushVoices(QObject):
    """The queue; each signal carries the rush's path."""

    waiting = Signal(object)  # Path: queued behind another rush
    progressed = Signal(object, int)  # (Path, percent; the model loads at 0)
    finished = Signal(object, object, object)  # (Path, the clips they were found for, a voice per clip)
    failed = Signal(object, str)  # (Path, error message)
    cancelled = Signal(object)  # Path

    def __init__(self) -> None:
        super().__init__()
        self._waiting: list[tuple[Path, Segments]] = []
        self._running_path: Path | None = None
        self._cancel_event = threading.Event()
        self._progress_signals: ProgressSignals | None = None  # kept while it runs: the progress reaches the GUI
        QApplication.instance().aboutToQuit.connect(self.cancel_all)

    def is_busy_with(self, rush_path: Path) -> bool:
        return rush_path == self._running_path or any(path == rush_path for path, _segments in self._waiting)

    def request(self, rush_path: Path, segments: Segments) -> None:
        """Find the voices of these clips of the rush now, or after the rushes before it."""
        if self.is_busy_with(rush_path):
            return
        self._waiting.append((rush_path, segments))
        if self._running_path is not None:
            self.waiting.emit(rush_path)
        self._start_next()

    def cancel(self, rush_path: Path) -> None:
        if any(path == rush_path for path, _segments in self._waiting):
            self._waiting = [(path, segments) for path, segments in self._waiting if path != rush_path]
            self.cancelled.emit(rush_path)
        elif rush_path == self._running_path:
            self._cancel_event.set()

    def cancel_all(self) -> None:
        self._waiting.clear()
        self._cancel_event.set()

    def _start_next(self) -> None:
        if self._running_path is not None or not self._waiting:
            return
        rush_path, segments = self._waiting.pop(0)
        self._running_path = rush_path
        self._cancel_event = threading.Event()
        progress_signals = ProgressSignals()
        progress_signals.progress_changed.connect(partial(self._on_progressed, rush_path))
        self._progress_signals = progress_signals
        search_task = BackgroundTask(
            _find_voices,
            get_shared_voice_embedder(),
            rush_path,
            segments,
            progress_signals.progress_changed.emit,
            self._cancel_event.is_set,
        )
        search_task.signals.succeeded.connect(
            partial(self._on_succeeded, rush_path, segments, get_chosen_voice_model().key)
        )
        search_task.signals.failed.connect(partial(self._on_failed, rush_path))
        self.progressed.emit(rush_path, 0)
        search_task.start()

    def _on_progressed(self, rush_path: Path, percent_done: int, _total: int) -> None:
        if rush_path == self._running_path:
            self.progressed.emit(rush_path, percent_done)

    def _on_succeeded(
        self, rush_path: Path, segments: Segments, model_key: str, result: tuple[tuple[int, ...], MeasuredSpeed]
    ) -> None:
        voices, measured_speed = result
        self._end_running()
        record_model_speed(model_key, measured_speed)
        self.finished.emit(rush_path, segments, voices)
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
        self._progress_signals = None


def _find_voices(
    embedder: VoiceEmbedder,
    rush_path: Path,
    segments: Segments,
    on_progress: Callable[[int, int], None],
    is_cancelled: CancelCheck,
) -> tuple[tuple[int, ...], MeasuredSpeed]:
    """Run in the background: the voice of each clip, and how long it took for how much audio."""
    start_time = time.monotonic()
    signatures = embedder.compute_signatures(
        rush_path,
        [(segment.start_seconds, segment.end_seconds) for segment in segments],
        lambda percent_done: on_progress(percent_done, 100),
        is_cancelled,
    )
    voices = group_voices(signatures, [segment.end_seconds - segment.start_seconds for segment in segments])
    audio_seconds = sum(segment.end_seconds - segment.start_seconds for segment in segments)
    return voices, MeasuredSpeed(audio_seconds, time.monotonic() - start_time)
