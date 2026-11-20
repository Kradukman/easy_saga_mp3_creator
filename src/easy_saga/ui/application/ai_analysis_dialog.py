"""Tools > AI analysis…: explain the local AI, download its models, turn it on or off.

The dialog is not modal: the download goes on in the background while the user works,
and even when the dialog is closed.
"""

import threading

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QCheckBox, QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget

from easy_saga.ui.common.theme import style_state
from easy_saga.ui.common.theme import spacing
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ml.model_files import ALL_MODELS, DownloadCancelledError, download_all_models, is_model_downloaded
from easy_saga.ui.common.ai_models import (
    are_ai_models_downloaded,
    get_models_folder,
    is_ai_analysis_enabled,
    set_ai_analysis_enabled,
)
from easy_saga.ui.common.background_task import BackgroundTask, ProgressSignals

_BYTES_PER_MEGABYTE = 1024 * 1024


class AiAnalysisDialog(QDialog):
    """Model list with their state, Download / Cancel, progress, and the on/off checkbox."""

    models_downloaded = Signal()
    ai_analysis_toggled = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._download_cancel_event: threading.Event | None = None
        self._download_progress_signals = ProgressSignals()
        self._download_progress_signals.progress_changed.connect(self._on_download_progress)
        self._build_widgets()
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def _build_widgets(self) -> None:
        self.explanation_label = QLabel()
        self.explanation_label.setWordWrap(True)
        self.models_label = QLabel()
        self.download_progress_bar = QProgressBar()
        self.download_progress_bar.setVisible(False)
        self.download_status_label = QLabel()
        self.download_status_label.setWordWrap(True)
        self.download_button = QPushButton()
        self.download_button.clicked.connect(self._on_download_clicked)
        self.cancel_download_button = QPushButton()
        self.cancel_download_button.clicked.connect(self._on_cancel_download_clicked)
        self.cancel_download_button.setVisible(False)
        self.ai_analysis_checkbox = QCheckBox()
        self.ai_analysis_checkbox.setChecked(is_ai_analysis_enabled())
        self.ai_analysis_checkbox.toggled.connect(self._on_ai_analysis_toggled)
        self.close_button = QPushButton()
        self.close_button.clicked.connect(self.close)

        buttons_layout = QHBoxLayout()
        buttons_layout.addWidget(self.download_button)
        buttons_layout.addWidget(self.cancel_download_button)
        buttons_layout.addStretch()
        buttons_layout.addWidget(self.close_button)
        style_state.set_style_role(self.download_button, "primary")
        dialog_layout = QVBoxLayout(self)
        spacing.apply_dialog_margins(dialog_layout)
        for widget in (
            self.explanation_label,
            self.models_label,
            self.download_progress_bar,
            self.download_status_label,
        ):
            dialog_layout.addWidget(widget)
        dialog_layout.addWidget(self.ai_analysis_checkbox)
        dialog_layout.addLayout(buttons_layout)
        self.setMinimumWidth(480)

    def retranslate(self) -> None:
        self.setWindowTitle(self.tr("AI analysis"))
        self.explanation_label.setText(
            self.tr(
                "Small AI models, run on this computer only (nothing is sent online), give a second "
                "opinion on the directions the rules could not decide: indication, sound design or music. "
                "They learn from your own type corrections. The models are downloaded once."
            )
        )
        self.download_button.setText(self.tr("Download models"))
        self.cancel_download_button.setText(self.tr("Cancel download"))
        self.ai_analysis_checkbox.setText(self.tr("Analyze scripts with AI"))
        self.close_button.setText(self.tr("Close"))
        self._show_models_state()

    def _show_models_state(self) -> None:
        """One line per model with its size and whether it is downloaded."""
        models_folder = get_models_folder()
        model_lines = []
        for model_spec in ALL_MODELS:
            state_text = (
                self.tr("downloaded") if is_model_downloaded(model_spec, models_folder) else self.tr("not downloaded")
            )
            size_in_megabytes = round(model_spec.size_bytes / _BYTES_PER_MEGABYTE)
            model_lines.append(self.tr("• {0} ({1} MB): {2}").format(model_spec.name, size_in_megabytes, state_text))
        self.models_label.setText("\n".join(model_lines))
        is_downloading = self._download_cancel_event is not None
        self.download_button.setVisible(not are_ai_models_downloaded() and not is_downloading)

    # ----- Download -------------------------------------------------------

    def _on_download_clicked(self) -> None:
        """Download in the background; the user may close the dialog meanwhile."""
        self._download_cancel_event = threading.Event()
        download_task = BackgroundTask(
            download_all_models,
            get_models_folder(),
            self._download_progress_signals.progress_changed.emit,
            self._download_cancel_event.is_set,
        )
        download_task.signals.succeeded.connect(self._on_download_succeeded)
        download_task.signals.failed.connect(self._on_download_failed)
        self.download_progress_bar.setValue(0)
        self.download_progress_bar.setVisible(True)
        self.cancel_download_button.setVisible(True)
        self.download_status_label.setText(self.tr("Downloading…"))
        self._show_models_state()
        download_task.start()

    def _on_cancel_download_clicked(self) -> None:
        if self._download_cancel_event is not None:
            self._download_cancel_event.set()

    def _on_download_progress(self, downloaded_bytes: int, total_bytes: int) -> None:
        self.download_progress_bar.setMaximum(total_bytes // _BYTES_PER_MEGABYTE)
        self.download_progress_bar.setValue(downloaded_bytes // _BYTES_PER_MEGABYTE)
        self.download_status_label.setText(
            self.tr("Downloading… {0} / {1} MB").format(
                downloaded_bytes // _BYTES_PER_MEGABYTE, total_bytes // _BYTES_PER_MEGABYTE
            )
        )

    def _on_download_succeeded(self, _result: object) -> None:
        self._end_download(self.tr("The models are ready."))
        self.models_downloaded.emit()

    def _on_download_failed(self, error_message: str) -> None:
        was_cancelled = self._download_cancel_event is not None and self._download_cancel_event.is_set()
        if was_cancelled or error_message == DownloadCancelledError.__name__:
            self._end_download(self.tr("Download cancelled."))
        else:
            self._end_download(self.tr("Download failed: {0}").format(error_message))

    def _end_download(self, status_text: str) -> None:
        self._download_cancel_event = None
        self.download_progress_bar.setVisible(False)
        self.cancel_download_button.setVisible(False)
        self.download_status_label.setText(status_text)
        self._show_models_state()

    def _on_ai_analysis_toggled(self, is_enabled: bool) -> None:
        set_ai_analysis_enabled(is_enabled)
        self.ai_analysis_toggled.emit(is_enabled)
