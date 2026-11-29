"""The sound models in Tools ▸ Sound analysis…: what they do, then their download shown like in every Tools dialog
(`ui/common/model_download_box.py`: size, state, Download / Cancel, progress). The download goes on in the
background, even when the dialog is closed."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QGroupBox, QLabel, QVBoxLayout

from easy_saga.ml.model_files import CED_SOUND_MODEL, SOUND_MODELS, ModelSpec
from easy_saga.ui.common.model_download_box import ModelDownloadBox
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.style_state import set_text_role


class SoundModelsBox(QGroupBox):
    models_downloaded = Signal()  # both models are ready: the sounds can be analysed

    def __init__(self) -> None:
        super().__init__()
        self.explanation_label = QLabel()
        self.explanation_label.setWordWrap(True)
        set_text_role(self.explanation_label, "muted")
        self.download_box = ModelDownloadBox(SOUND_MODELS, self._name_model)
        self.download_box.models_ready.connect(self.models_downloaded)
        box_layout = QVBoxLayout(self)
        box_layout.addWidget(self.explanation_label)
        box_layout.addWidget(self.download_box)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def is_downloading(self) -> bool:
        return self.download_box.is_downloading()

    def show_state(self) -> None:
        self.download_box.show_state()

    def retranslate(self) -> None:
        self.setTitle(self.tr("Models"))
        self.explanation_label.setText(
            self.tr(
                "Two models, run on this computer only, listen to each sound: CED names what it hears among 527 "
                "kinds of sounds (AudioSet), CLAP tells how close the sound is to any word, yours included."
            )
        )

    def _name_model(self, model_spec: ModelSpec) -> str:
        return self.tr("CED (sound tagging)") if model_spec == CED_SOUND_MODEL else self.tr("CLAP (any word)")
