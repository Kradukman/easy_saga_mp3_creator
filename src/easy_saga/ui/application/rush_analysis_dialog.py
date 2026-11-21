"""Tools > Speech to text…: the models that transcribe the rushes, their download, and which one is used.

Like Tools > AI analysis…: not modal, a download goes on while the user works (even with the dialog closed).
Each model has its own row: a choice, what it is good at, its state, and Download / Cancel with a progress bar.
"""

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from easy_saga.ml.model_files import (
    ENGLISH_SPEECH,
    SPEECH_MODEL_CHOICES,
    ModelSpec,
    SpeechModelChoice,
    is_model_downloaded,
)
from easy_saga.ui.common.ai_models import get_chosen_speech_model, get_models_folder, set_chosen_speech_model
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.speech_model_download import SpeechModelDownload, get_speech_model_download
from easy_saga.ui.common.theme import spacing, style_state

_BYTES_PER_MEGABYTE = 1024 * 1024
_STATE_COLUMN, _BUTTON_COLUMN = 1, 2


class RushAnalysisDialog(QDialog):
    """One row per speech model; the chosen one transcribes the rushes."""

    speech_model_ready = Signal()  # the chosen model can be used now (downloaded, or another one chosen)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._model_download = get_speech_model_download()
        self.explanation_label = QLabel()
        self.explanation_label.setWordWrap(True)
        self.choice_buttons = QButtonGroup(self)
        self.model_rows: dict[str, _SpeechModelRow] = {}
        self.close_button = QPushButton()
        self.close_button.clicked.connect(self.close)
        self._build_layout()
        self._connect_download()
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def retranslate(self) -> None:
        self.setWindowTitle(self.tr("Speech to text"))
        self.explanation_label.setText(
            self.tr(
                "The rushes are transcribed on this computer only (nothing is sent online), with time codes. "
                "Choose the model that fits the language of your saga; it is downloaded once."
            )
        )
        self.close_button.setText(self.tr("Close"))
        for model_row in self.model_rows.values():
            model_row.retranslate()

    def _build_layout(self) -> None:
        models_layout = QGridLayout()
        models_layout.setHorizontalSpacing(spacing.SPACING_M)
        models_layout.setVerticalSpacing(spacing.SPACING_S)
        chosen_key = get_chosen_speech_model().key
        for row_index, speech_model in enumerate(SPEECH_MODEL_CHOICES):
            model_row = _SpeechModelRow(self, speech_model, self._model_download)
            model_row.choice_button.setChecked(speech_model.key == chosen_key)
            model_row.choice_button.toggled.connect(
                lambda is_checked, key=speech_model.key: self._on_chosen(key, is_checked)
            )
            self.choice_buttons.addButton(model_row.choice_button)
            model_row.add_to(models_layout, row_index * 3)
            self.model_rows[speech_model.key] = model_row
        dialog_layout = QVBoxLayout(self)
        spacing.apply_dialog_margins(dialog_layout)
        dialog_layout.addWidget(self.explanation_label)
        dialog_layout.addLayout(models_layout)
        buttons_layout = QHBoxLayout()
        buttons_layout.addStretch()
        buttons_layout.addWidget(self.close_button)
        dialog_layout.addLayout(buttons_layout)
        self.setMinimumWidth(560)

    def _connect_download(self) -> None:
        self._model_download.progressed.connect(self._on_download_progressed)
        self._model_download.finished.connect(self._on_download_finished)
        self._model_download.failed.connect(self._on_download_failed)

    def _find_row(self, model_spec: ModelSpec) -> "_SpeechModelRow | None":
        return next((row for row in self.model_rows.values() if row.speech_model.spec == model_spec), None)

    def _on_chosen(self, choice_key: str, is_checked: bool) -> None:
        if not is_checked:
            return
        set_chosen_speech_model(choice_key)
        if self._model_download.is_chosen_model_ready():
            self.speech_model_ready.emit()

    def _on_download_progressed(self, model_spec: ModelSpec, downloaded_bytes: int, total_bytes: int) -> None:
        if (model_row := self._find_row(model_spec)) is not None:
            model_row.show_progress(downloaded_bytes, total_bytes)

    def _on_download_finished(self, model_spec: ModelSpec) -> None:
        if (model_row := self._find_row(model_spec)) is not None:
            model_row.show_state()
        if get_chosen_speech_model().spec == model_spec:
            self.speech_model_ready.emit()

    def _on_download_failed(self, model_spec: ModelSpec, error_message: str) -> None:
        if (model_row := self._find_row(model_spec)) is not None:
            model_row.show_state(error_message)


class _SpeechModelRow(QObject):
    """The widgets of one model: choice, state, Download / Cancel, progress (laid out in the dialog's grid)."""

    def __init__(self, dialog: QDialog, speech_model: SpeechModelChoice, model_download: SpeechModelDownload) -> None:
        super().__init__(dialog)
        self.speech_model = speech_model
        self._model_download = model_download
        self._error_message = ""
        self.choice_button = QRadioButton()
        self.details_label = QLabel()
        self.details_label.setWordWrap(True)
        style_state.set_text_role(self.details_label, "muted")
        self.state_label = QLabel()
        self.action_button = QPushButton()
        self.action_button.clicked.connect(self._on_action_clicked)
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)

    def add_to(self, grid_layout: QGridLayout, first_row: int) -> None:
        grid_layout.addWidget(self.choice_button, first_row, 0)
        grid_layout.addWidget(self.state_label, first_row, _STATE_COLUMN)
        grid_layout.addWidget(self.action_button, first_row, _BUTTON_COLUMN)
        grid_layout.addWidget(self.details_label, first_row + 1, 0, 1, 3)
        grid_layout.addWidget(self.progress_bar, first_row + 2, 0, 1, 3)

    def retranslate(self) -> None:
        size_in_megabytes = round(self.speech_model.spec.size_bytes / _BYTES_PER_MEGABYTE)
        if self.speech_model == ENGLISH_SPEECH:
            self.choice_button.setText(self.tr("English: Distil-Whisper large-v3.5 ({0} MB)").format(size_in_megabytes))
            self.details_label.setText(
                self.tr("Recommended for English: about 1.5× faster, as accurate in English. English only.")
            )
        else:
            self.choice_button.setText(
                self.tr("Multilingual: Whisper large-v3-turbo ({0} MB)").format(size_in_megabytes)
            )
            self.details_label.setText(
                self.tr("Recommended for French and every other language; the language is detected per rush.")
            )
        self.show_state(self._error_message)

    def show_state(self, error_message: str = "") -> None:
        self._error_message = error_message
        is_downloaded = is_model_downloaded(self.speech_model.spec, get_models_folder())
        is_downloading = self._model_download.is_downloading(self.speech_model.spec)
        if is_downloaded:
            state_text = self.tr("downloaded")
        elif error_message:
            state_text = self.tr("download failed: {0}").format(error_message)
        else:
            state_text = self.tr("not downloaded")
        self.state_label.setText(state_text)
        self.action_button.setText(self.tr("Cancel") if is_downloading else self.tr("Download"))
        self.action_button.setVisible(not is_downloaded)
        self.progress_bar.setVisible(is_downloading)

    def show_progress(self, downloaded_bytes: int, total_bytes: int) -> None:
        self.progress_bar.setVisible(True)
        self.progress_bar.setMaximum(max(1, total_bytes // _BYTES_PER_MEGABYTE))
        self.progress_bar.setValue(downloaded_bytes // _BYTES_PER_MEGABYTE)
        self.state_label.setText(
            self.tr("{0} / {1} MB").format(downloaded_bytes // _BYTES_PER_MEGABYTE, total_bytes // _BYTES_PER_MEGABYTE)
        )
        self.action_button.setText(self.tr("Cancel"))

    def _on_action_clicked(self) -> None:
        model_spec = self.speech_model.spec
        if self._model_download.is_downloading(model_spec):
            self._model_download.cancel(model_spec)
        else:
            self._model_download.start(model_spec)
            self.show_state()
