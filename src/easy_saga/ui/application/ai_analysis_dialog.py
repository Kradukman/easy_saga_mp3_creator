"""Tools > AI analysis…: explain the local AI, choose its LLM, download its models, turn it on or off.

The dialog is not modal: the download goes on in the background while the user works, and even when the dialog is
closed (the app's shared model downloads, shown like in every Tools dialog: `ui/common/model_download_box.py`).
The LLM (Qwen 2.5 0.5B, or 1.5B: better French, slower) serves every feature that asks it: the directions' types, the
sound library's translated words and the dictated sentences' check.
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from easy_saga.ml.model_files import (
    BETTER_LANGUAGE_MODEL,
    EMBEDDING_MODEL,
    LANGUAGE_MODEL_CHOICES,
    LanguageModelChoice,
    ModelSpec,
)
from easy_saga.ui.common.ai_models import (
    get_chosen_language_model,
    is_ai_analysis_enabled,
    set_ai_analysis_enabled,
    set_chosen_language_model,
)
from easy_saga.ui.common.model_download_box import BYTES_PER_MEGABYTE, ModelDownloadBox
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme import spacing


class AiAnalysisDialog(QDialog):
    """The LLM choice, the model list with their state, Download / Cancel, progress, and the on/off checkbox."""

    models_downloaded = Signal()
    ai_analysis_toggled = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.explanation_label = QLabel()
        self.explanation_label.setWordWrap(True)
        self.language_model_label = QLabel()
        self.language_model_buttons = QButtonGroup(self)
        self._language_model_radios: dict[str, QRadioButton] = {}
        for language_model in LANGUAGE_MODEL_CHOICES:
            model_radio = QRadioButton()
            model_radio.setChecked(language_model == get_chosen_language_model())
            model_radio.toggled.connect(
                lambda is_checked, chosen_model=language_model: self._on_language_model_chosen(chosen_model, is_checked)
            )
            self.language_model_buttons.addButton(model_radio)
            self._language_model_radios[language_model.key] = model_radio
        self.models_box = ModelDownloadBox(self._list_chosen_models())
        self.models_box.models_ready.connect(self.models_downloaded)
        self.ai_analysis_checkbox = QCheckBox()
        self.ai_analysis_checkbox.setChecked(is_ai_analysis_enabled())
        self.ai_analysis_checkbox.toggled.connect(self._on_ai_analysis_toggled)
        self.close_buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)  # as every dialog
        self.close_buttons.rejected.connect(self.close)
        self._lay_out()
        self.setMinimumWidth(480)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def retranslate(self) -> None:
        self.setWindowTitle(self.tr("AI analysis"))
        self.explanation_label.setText(
            self.tr(
                "Small AI models, run on this computer only (nothing is sent online), give a second "
                "opinion on the directions the rules could not decide: indication, sound design or music. "
                "They learn from your own type corrections. The models are downloaded once."
            )
        )
        self.language_model_label.setText(
            self.tr("Language model (also translates the sound library's words and checks dictated sentences):")
        )
        for language_model in LANGUAGE_MODEL_CHOICES:
            self._language_model_radios[language_model.key].setText(self._describe_language_model(language_model))
        self.ai_analysis_checkbox.setText(self.tr("Analyze scripts with AI"))

    def _lay_out(self) -> None:
        dialog_layout = QVBoxLayout(self)
        spacing.apply_dialog_margins(dialog_layout)
        dialog_layout.addWidget(self.explanation_label)
        dialog_layout.addWidget(self.language_model_label)
        for model_radio in self._language_model_radios.values():
            dialog_layout.addWidget(model_radio)
        dialog_layout.addWidget(self.models_box)
        dialog_layout.addWidget(self.ai_analysis_checkbox)
        dialog_layout.addWidget(self.close_buttons)

    def _describe_language_model(self, language_model: LanguageModelChoice) -> str:
        size_in_megabytes = round(language_model.spec.size_bytes / BYTES_PER_MEGABYTE)
        if language_model == BETTER_LANGUAGE_MODEL:
            return self.tr("Qwen 2.5 1.5B: better, above all in French; about 3 times slower ({0} MB)").format(
                size_in_megabytes
            )
        return self.tr("Qwen 2.5 0.5B: quick ({0} MB)").format(size_in_megabytes)

    @staticmethod
    def _list_chosen_models() -> tuple[ModelSpec, ...]:
        return (EMBEDDING_MODEL, get_chosen_language_model().spec)

    def _on_language_model_chosen(self, language_model: LanguageModelChoice, is_checked: bool) -> None:
        if not is_checked:
            return
        set_chosen_language_model(language_model.key)
        self.models_box.set_models(self._list_chosen_models())

    def _on_ai_analysis_toggled(self, is_enabled: bool) -> None:
        set_ai_analysis_enabled(is_enabled)
        self.ai_analysis_toggled.emit(is_enabled)
