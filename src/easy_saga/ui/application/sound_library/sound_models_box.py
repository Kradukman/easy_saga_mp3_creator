"""The sound models in Tools ▸ Sound analysis…: their size, whether they are downloaded, Download / Cancel and the
progress of both together. The download goes on in the background, even when the dialog is closed (the app's shared
model downloads, `ui/common/speech_model_download.py`, which download any model)."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QGroupBox, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout

from easy_saga.ml.model_files import CED_SOUND_MODEL, SOUND_MODELS, ModelSpec, is_model_downloaded
from easy_saga.ui.application.sound_library.sound_models import are_sound_models_downloaded
from easy_saga.ui.common.ai_models import get_models_folder
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.speech_model_download import get_speech_model_download
from easy_saga.ui.common.theme.style_state import set_style_role, set_text_role

_BYTES_PER_MEGABYTE = 1024 * 1024


class SoundModelsBox(QGroupBox):
    models_downloaded = Signal()  # both models are ready: the sounds can be analysed

    def __init__(self) -> None:
        super().__init__()
        self._model_download = get_speech_model_download()
        self._downloaded_bytes: dict[str, int] = {}
        self._error_message = ""
        self.explanation_label = QLabel()
        self.explanation_label.setWordWrap(True)
        set_text_role(self.explanation_label, "muted")
        self.models_label = QLabel()
        self.download_button = QPushButton()
        set_style_role(self.download_button, "primary")
        self.download_button.clicked.connect(self._on_download_clicked)
        self.progress_bar = QProgressBar()
        button_row = QHBoxLayout()
        button_row.addWidget(self.download_button)
        button_row.addWidget(self.progress_bar, stretch=1)
        box_layout = QVBoxLayout(self)
        box_layout.addWidget(self.explanation_label)
        box_layout.addWidget(self.models_label)
        box_layout.addLayout(button_row)
        self._model_download.progressed.connect(self._on_download_progressed)
        self._model_download.finished.connect(self._on_download_finished)
        self._model_download.failed.connect(self._on_download_failed)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def is_downloading(self) -> bool:
        return any(self._model_download.is_downloading(model_spec) for model_spec in SOUND_MODELS)

    def retranslate(self) -> None:
        self.setTitle(self.tr("Models"))
        self.explanation_label.setText(
            self.tr(
                "Two models, run on this computer only, listen to each sound: CED names what it hears among 527 "
                "kinds of sounds (AudioSet), CLAP tells how close the sound is to any word, yours included."
            )
        )
        self.show_state()

    def show_state(self) -> None:
        models_folder = get_models_folder()
        model_lines = []
        for model_spec in SOUND_MODELS:
            model_name = self.tr("CED (sound tagging)") if model_spec == CED_SOUND_MODEL else self.tr("CLAP (any word)")
            state_text = (
                self.tr("downloaded") if is_model_downloaded(model_spec, models_folder) else self.tr("not downloaded")
            )
            size_in_megabytes = round(model_spec.size_bytes / _BYTES_PER_MEGABYTE)
            model_lines.append(self.tr("• {0}, {1} MB: {2}").format(model_name, size_in_megabytes, state_text))
        if self._error_message:
            model_lines.append(self.tr("Download failed: {0}").format(self._error_message))
        self.models_label.setText("\n".join(model_lines))
        is_downloading = self.is_downloading()
        self.download_button.setText(self.tr("Cancel") if is_downloading else self.tr("Download models"))
        self.download_button.setVisible(not are_sound_models_downloaded())
        self.progress_bar.setVisible(is_downloading)

    def _on_download_clicked(self) -> None:
        if self.is_downloading():
            for model_spec in SOUND_MODELS:
                self._model_download.cancel(model_spec)
            return
        self._error_message = ""
        self._downloaded_bytes = {}
        missing_models = [spec for spec in SOUND_MODELS if not is_model_downloaded(spec, get_models_folder())]
        for model_spec in missing_models:
            self._model_download.start(model_spec)
        self.progress_bar.setMaximum(sum(spec.size_bytes for spec in missing_models) // _BYTES_PER_MEGABYTE)
        self.progress_bar.setValue(0)
        self.show_state()

    def _on_download_progressed(self, model_spec: ModelSpec, downloaded_bytes: int, _total_bytes: int) -> None:
        if model_spec in SOUND_MODELS:
            self._downloaded_bytes[model_spec.name] = downloaded_bytes
            self.progress_bar.setValue(sum(self._downloaded_bytes.values()) // _BYTES_PER_MEGABYTE)

    def _on_download_finished(self, model_spec: ModelSpec) -> None:
        if model_spec not in SOUND_MODELS:
            return
        self.show_state()
        if are_sound_models_downloaded():
            self.models_downloaded.emit()

    def _on_download_failed(self, model_spec: ModelSpec, error_message: str) -> None:
        if model_spec in SOUND_MODELS:
            self._error_message = error_message
            self.show_state()
