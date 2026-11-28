"""The right column of the Sound design tab: the chosen sound cue, its scene and ambiance, its English words (what
the sound library is searched with), "Show in script", and where the library's recommendations will be shown."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFormLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from easy_saga.core.episode.sound_design.sound_cues import SoundCue
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.spacing import apply_form_spacing
from easy_saga.ui.common.theme.style_state import set_text_role


class SoundCueDetails(QWidget):
    script_line_requested = Signal(int)  # Show in script

    def __init__(self) -> None:
        super().__init__()
        self._sound_cue: SoundCue | None = None
        self._scene_title = ""
        self._ambiance_text: str | None = None
        self.title_label = QLabel()
        self.title_label.setWordWrap(True)
        self.title_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        set_text_role(self.title_label, "title")
        self.scene_label, self.ambiance_label, self.words_label = QLabel(), QLabel(), QLabel()
        self.words_label.setWordWrap(True)
        self.scene_row_label, self.ambiance_row_label, self.words_row_label = QLabel(), QLabel(), QLabel()
        self.show_in_script_button = QPushButton()
        self.show_in_script_button.clicked.connect(self._on_show_in_script_clicked)
        self.recommendations_label = QLabel()
        self.recommendations_label.setWordWrap(True)
        set_text_role(self.recommendations_label, "muted")
        self._build_layout()
        self.show_sound(None)
        follow_changes(self, on_language_change=self.retranslate)

    def show_sound(self, sound_cue: SoundCue | None, scene_title: str = "", ambiance_text: str | None = None) -> None:
        """The chosen sound with its scene and ambiance (None: nothing chosen)."""
        self._sound_cue, self._scene_title, self._ambiance_text = sound_cue, scene_title, ambiance_text
        self.retranslate()

    def retranslate(self) -> None:
        self.scene_row_label.setText(self.tr("Scene:"))
        self.ambiance_row_label.setText(self.tr("Ambiance:"))
        self.words_row_label.setText(self.tr("Searched as:"))
        self.show_in_script_button.setText(self.tr("Show in script"))
        self.recommendations_label.setText(self.tr("The sounds of your library that fit will be proposed here."))
        sound_cue = self._sound_cue
        self.show_in_script_button.setEnabled(sound_cue is not None)
        if sound_cue is None:
            self.title_label.setText(self.tr("Choose a sound on the left."))
            for value_label in (self.scene_label, self.ambiance_label, self.words_label):
                value_label.setText("")
            return
        self.title_label.setText(sound_cue.text)
        self.scene_label.setText(self._scene_title or self.tr("Before the first scene"))
        self.ambiance_label.setText(self._ambiance_text or self.tr("No ambiance"))
        self.words_label.setText(
            ", ".join(sound_cue.english_words) or self.tr("No word the glossary knows (Tools ▸ Sound analysis…)")
        )

    def _build_layout(self) -> None:
        form_layout = QFormLayout()
        apply_form_spacing(form_layout)
        form_layout.addRow(self.scene_row_label, self.scene_label)
        form_layout.addRow(self.ambiance_row_label, self.ambiance_label)
        form_layout.addRow(self.words_row_label, self.words_label)
        details_layout = QVBoxLayout(self)
        details_layout.addWidget(self.title_label)
        details_layout.addLayout(form_layout)
        details_layout.addWidget(self.show_in_script_button, alignment=Qt.AlignmentFlag.AlignLeft)
        details_layout.addWidget(self.recommendations_label)
        details_layout.addStretch()

    def _on_show_in_script_clicked(self) -> None:
        if self._sound_cue is not None:
            self.script_line_requested.emit(self._sound_cue.line_index)
