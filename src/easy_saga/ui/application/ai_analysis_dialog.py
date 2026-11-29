"""Tools > AI analysis…: explain the local AI, download its models, turn it on or off.

The dialog is not modal: the download goes on in the background while the user works, and even when the dialog is
closed (the app's shared model downloads, shown like in every Tools dialog: `ui/common/model_download_box.py`).
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QCheckBox, QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from easy_saga.ml.model_files import ALL_MODELS
from easy_saga.ui.common.ai_models import is_ai_analysis_enabled, set_ai_analysis_enabled
from easy_saga.ui.common.model_download_box import ModelDownloadBox
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme import spacing


class AiAnalysisDialog(QDialog):
    """Model list with their state, Download / Cancel, progress, and the on/off checkbox."""

    models_downloaded = Signal()
    ai_analysis_toggled = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.explanation_label = QLabel()
        self.explanation_label.setWordWrap(True)
        self.models_box = ModelDownloadBox(ALL_MODELS)
        self.models_box.models_ready.connect(self.models_downloaded)
        self.ai_analysis_checkbox = QCheckBox()
        self.ai_analysis_checkbox.setChecked(is_ai_analysis_enabled())
        self.ai_analysis_checkbox.toggled.connect(self._on_ai_analysis_toggled)
        self.close_button = QPushButton()
        self.close_button.clicked.connect(self.close)
        buttons_layout = QHBoxLayout()
        buttons_layout.addStretch()
        buttons_layout.addWidget(self.close_button)
        dialog_layout = QVBoxLayout(self)
        spacing.apply_dialog_margins(dialog_layout)
        dialog_layout.addWidget(self.explanation_label)
        dialog_layout.addWidget(self.models_box)
        dialog_layout.addWidget(self.ai_analysis_checkbox)
        dialog_layout.addLayout(buttons_layout)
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
        self.ai_analysis_checkbox.setText(self.tr("Analyze scripts with AI"))
        self.close_button.setText(self.tr("Close"))

    def _on_ai_analysis_toggled(self, is_enabled: bool) -> None:
        set_ai_analysis_enabled(is_enabled)
        self.ai_analysis_toggled.emit(is_enabled)
