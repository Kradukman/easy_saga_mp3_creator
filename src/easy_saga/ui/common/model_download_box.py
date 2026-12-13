"""How a group of models is shown in a Tools dialog, the same everywhere (AI analysis, Sound analysis; a rush
analysis row uses the same texts): one line per model with its size and state, Download models / Cancel download, the
progress of the group in MB, and what happened ("The models are ready.", "Download failed: …").

The downloads are the app's shared ones (`model_download.py`): closing the dialog does not stop them.
"""

from collections.abc import Callable

from PySide6.QtCore import QCoreApplication, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget

from easy_saga.ml.model_files import ModelSpec, is_model_downloaded
from easy_saga.ui.common.ai_models import get_models_folder
from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.model_download import get_model_download
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.style_state import set_style_role

BYTES_PER_MEGABYTE = 1024 * 1024


def describe_model_state(is_downloaded: bool, error_message: str = "") -> str:
    """ "downloaded", "not downloaded" or "download failed: …"."""
    if is_downloaded:
        return QCoreApplication.translate("ModelDownload", "downloaded")
    if error_message:
        return QCoreApplication.translate("ModelDownload", "download failed: {0}").format(error_message)
    return QCoreApplication.translate("ModelDownload", "not downloaded")


def describe_download_progress(downloaded_bytes: int, total_bytes: int) -> str:
    """ "Downloading… 120 / 480 MB"."""
    return QCoreApplication.translate("ModelDownload", "Downloading… {0} / {1} MB").format(
        downloaded_bytes // BYTES_PER_MEGABYTE, total_bytes // BYTES_PER_MEGABYTE
    )


class ModelDownloadBox(QWidget):
    """A group of models in a Tools dialog: their state, the download button and its progress."""

    models_ready = Signal()  # every model of the box is downloaded

    def __init__(self, models: tuple[ModelSpec, ...], name_model: Callable[[ModelSpec], str] | None = None) -> None:
        super().__init__()
        self._models = models
        self._name_model = name_model or (lambda model_spec: model_spec.name)
        self._model_download = get_model_download()
        self._downloaded_bytes: dict[str, int] = {}
        self._total_bytes = 0
        self._status_text = ""
        self.models_label = QLabel()
        self.download_button = QPushButton()
        set_style_role(self.download_button, "primary")
        self.download_button.clicked.connect(self._on_download_clicked)
        self.progress_bar = QProgressBar()
        self.status_label = build_hint_label()
        button_row = QHBoxLayout()
        button_row.addWidget(self.download_button)
        button_row.addWidget(self.progress_bar, stretch=1)
        box_layout = QVBoxLayout(self)
        box_layout.setContentsMargins(0, 0, 0, 0)
        box_layout.addWidget(self.models_label)
        box_layout.addLayout(button_row)
        box_layout.addWidget(self.status_label)
        self._model_download.progressed.connect(self._on_progressed)
        self._model_download.finished.connect(self._on_finished)
        self._model_download.failed.connect(self._on_failed)
        self.show_state()
        follow_changes(self, on_language_change=self.show_state)

    def set_models(self, models: tuple[ModelSpec, ...]) -> None:
        """Show other models (another choice of the user); a download already started goes on."""
        self._models = models
        self._status_text = ""
        self.show_state()

    def are_ready(self) -> bool:
        """True when every model of the box is on disk."""
        return all(is_model_downloaded(model_spec, get_models_folder()) for model_spec in self._models)

    def is_downloading(self) -> bool:
        """True while a model of the box downloads."""
        return any(self._model_download.is_downloading(model_spec) for model_spec in self._models)

    def show_state(self) -> None:
        """Show each model's size and state, and the button that fits."""
        model_lines = [
            self.tr("• {0} ({1} MB): {2}").format(
                self._name_model(model_spec),
                round(model_spec.size_bytes / BYTES_PER_MEGABYTE),
                describe_model_state(is_model_downloaded(model_spec, get_models_folder())),
            )
            for model_spec in self._models
        ]
        self.models_label.setText("\n".join(model_lines))
        is_downloading = self.is_downloading()
        self.download_button.setText(self.tr("Cancel download") if is_downloading else self.tr("Download models"))
        self.download_button.setVisible(not self.are_ready())
        self.progress_bar.setVisible(is_downloading)
        self.status_label.setText(self._status_text)
        self.status_label.setVisible(bool(self._status_text))

    def _on_download_clicked(self) -> None:
        if self.is_downloading():
            for model_spec in self._models:
                self._model_download.cancel(model_spec)
            return
        missing_models = [
            model_spec for model_spec in self._models if not is_model_downloaded(model_spec, get_models_folder())
        ]
        self._downloaded_bytes = {}
        self._total_bytes = sum(model_spec.size_bytes for model_spec in missing_models)
        for model_spec in missing_models:
            self._model_download.start(model_spec)
        self.progress_bar.setMaximum(max(1, self._total_bytes // BYTES_PER_MEGABYTE))
        self.progress_bar.setValue(0)
        self._status_text = describe_download_progress(0, self._total_bytes)
        self.show_state()

    def _on_progressed(self, model_spec: ModelSpec, downloaded_bytes: int, _total_bytes: int) -> None:
        if model_spec in self._models:
            self._downloaded_bytes[model_spec.name] = downloaded_bytes
            downloaded_total = sum(self._downloaded_bytes.values())
            self.progress_bar.setValue(downloaded_total // BYTES_PER_MEGABYTE)
            self._status_text = describe_download_progress(downloaded_total, self._total_bytes)
            self.status_label.setText(self._status_text)
            self.status_label.setVisible(True)

    def _on_finished(self, model_spec: ModelSpec) -> None:
        if model_spec not in self._models:
            return
        if self.are_ready():
            self._status_text = self.tr("The models are ready.")
            self.show_state()
            self.models_ready.emit()
        else:
            self.show_state()

    def _on_failed(self, model_spec: ModelSpec, error_message: str) -> None:
        if model_spec in self._models:
            self._status_text = (
                self.tr("Download failed: {0}").format(error_message)
                if error_message
                else self.tr("Download cancelled.")
            )
            self.show_state()
