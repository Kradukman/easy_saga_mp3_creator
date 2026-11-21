"""The download of the speech-to-text model, shared by every Rushes tab (one download for the whole app).

Nothing is downloaded until the user asks (the Download button of a rush). The files are checked with their
SHA-256 (`ml/model_files.py`); a cancel or an error leaves no partial file.
"""

import threading

from PySide6.QtCore import QObject, Signal

from easy_saga.ml.model_files import SPEECH_MODEL, download_model
from easy_saga.ui.common.ai_models import get_models_folder, is_speech_model_downloaded
from easy_saga.ui.common.background_task import BackgroundTask, ProgressSignals

_shared_download: "SpeechModelDownload | None" = None


def get_speech_model_download() -> "SpeechModelDownload":
    """The app's download of the speech model (created on first use)."""
    global _shared_download
    if _shared_download is None:
        _shared_download = SpeechModelDownload()
    return _shared_download


class SpeechModelDownload(QObject):
    """Download / cancel of the speech model, with its progress."""

    progressed = Signal(int, int)  # downloaded bytes, total bytes
    finished = Signal()  # the model is ready
    failed = Signal(str)  # error message ("" when the user cancelled)

    def __init__(self) -> None:
        super().__init__()
        self._cancel_event: threading.Event | None = None
        self._progress_signals = ProgressSignals()
        self._progress_signals.progress_changed.connect(self.progressed)

    def is_ready(self) -> bool:
        return is_speech_model_downloaded()

    def is_downloading(self) -> bool:
        return self._cancel_event is not None

    def get_size_bytes(self) -> int:
        return SPEECH_MODEL.size_bytes

    def start(self) -> None:
        """Download the model in the background (nothing happens if it is ready or already downloading)."""
        if self.is_ready() or self.is_downloading():
            return
        self._cancel_event = threading.Event()
        download_task = BackgroundTask(
            download_model,
            SPEECH_MODEL,
            get_models_folder(),
            self._progress_signals.progress_changed.emit,
            self._cancel_event.is_set,
        )
        download_task.signals.succeeded.connect(self._on_succeeded)
        download_task.signals.failed.connect(self._on_failed)
        download_task.start()

    def cancel(self) -> None:
        if self._cancel_event is not None:
            self._cancel_event.set()

    def _on_succeeded(self, _result: object) -> None:
        self._cancel_event = None
        self.finished.emit()

    def _on_failed(self, error_message: str) -> None:
        was_cancelled = self._cancel_event is not None and self._cancel_event.is_set()
        self._cancel_event = None
        self.failed.emit("" if was_cancelled else error_message)
