"""The downloads of the AI models, shared by the whole app (Tools ▸ AI analysis…, Rush analysis…, Sound analysis…):
one download per model, going on when a dialog is closed. The boxes that show them are `model_download_box.py`.

Nothing is downloaded until the user asks. Each model has its own download; the files are checked with their
SHA-256 (`ml/model_files.py`), and a cancel or an error leaves no partial file.
"""

import threading
from functools import partial

from PySide6.QtCore import QObject, Signal

from easy_saga.ml.model_files import ModelSpec, download_model
from easy_saga.ui.common.ai_models import get_models_folder, is_speech_model_downloaded
from easy_saga.ui.common.background_task import BackgroundTask, ProgressSignals

_shared_download: "ModelDownload | None" = None


def get_model_download() -> "ModelDownload":
    """The app's model downloads (created on first use)."""
    global _shared_download
    if _shared_download is None:
        _shared_download = ModelDownload()
    return _shared_download


class ModelDownload(QObject):
    """Download / cancel of each model, with its progress; each signal carries the model."""

    progressed = Signal(object, int, int)  # (ModelSpec, downloaded bytes, total bytes)
    finished = Signal(object)  # ModelSpec now ready
    failed = Signal(object, str)  # (ModelSpec, error message; "" when the user cancelled)

    def __init__(self) -> None:
        super().__init__()
        self._cancel_events: dict[str, threading.Event] = {}
        # Kept while their download runs: the progress reaches the GUI thread through them.
        self._progress_signals: dict[str, ProgressSignals] = {}

    def is_chosen_model_ready(self) -> bool:
        """The chosen speech model is downloaded: the rushes can be transcribed."""
        return is_speech_model_downloaded()

    def is_downloading(self, model_spec: ModelSpec) -> bool:
        """True while the model is downloading."""
        return model_spec.name in self._cancel_events

    def start(self, model_spec: ModelSpec) -> None:
        """Download the model in the background (nothing happens if it is already downloading)."""
        if self.is_downloading(model_spec):
            return
        cancel_event = threading.Event()
        progress_signals = ProgressSignals()
        progress_signals.progress_changed.connect(partial(self.progressed.emit, model_spec))
        self._cancel_events[model_spec.name] = cancel_event
        self._progress_signals[model_spec.name] = progress_signals
        download_task = BackgroundTask(
            download_model, model_spec, get_models_folder(), progress_signals.progress_changed.emit, cancel_event.is_set
        )
        download_task.signals.succeeded.connect(partial(self._on_succeeded, model_spec))
        download_task.signals.failed.connect(partial(self._on_failed, model_spec))
        download_task.start()

    def cancel(self, model_spec: ModelSpec) -> None:
        """Cancel the model's download (nothing when it is not downloading)."""
        if model_spec.name in self._cancel_events:
            self._cancel_events[model_spec.name].set()

    def _end(self, model_spec: ModelSpec) -> bool:
        """Forget the model's download; True if the user cancelled it."""
        cancel_event = self._cancel_events.pop(model_spec.name, None)
        self._progress_signals.pop(model_spec.name, None)
        return cancel_event is not None and cancel_event.is_set()

    def _on_succeeded(self, model_spec: ModelSpec, _result: object) -> None:
        self._end(model_spec)
        self.finished.emit(model_spec)

    def _on_failed(self, model_spec: ModelSpec, error_message: str) -> None:
        was_cancelled = self._end(model_spec)
        self.failed.emit(model_spec, "" if was_cancelled else error_message)
