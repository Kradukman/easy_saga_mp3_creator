"""One proposed sound of a cue: the library's player (an audio block, `audio_block.py`: name, waveform, play) with
"To use" (on by default), how close it is to the cue (or "Added by you") and a remove button. The montage will place
the sounds to use (later)."""

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QCheckBox, QStyle, QToolButton, QWidget

from easy_saga.core.episode.sound_design.sound_recommendations import RecommendedSound
from easy_saga.ui.common.audio_player_block import AudioPlayerBlock
from easy_saga.ui.common.line_sounds.match_label import MatchLabel


class RecommendationBlock(AudioPlayerBlock):
    """One proposed sound of a cue: its player, "To use", how close it is to the cue, and remove."""

    to_use_toggled = Signal(str, bool)  # path, to use
    remove_requested = Signal(str)  # path

    def __init__(self, recommended_sound: RecommendedSound, parent: QWidget | None = None) -> None:
        self.recommended_sound = recommended_sound
        self.match_label = MatchLabel()
        self.to_use_check_box = QCheckBox()
        self.to_use_check_box.setChecked(recommended_sound.to_use)
        self.to_use_check_box.toggled.connect(lambda to_use: self.to_use_toggled.emit(recommended_sound.path, to_use))
        self.remove_button = QToolButton()
        super().__init__(parent)  # its retranslate (below) needs the parts above
        self.remove_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_TitleBarCloseButton))
        self.remove_button.setAutoRaise(True)
        self.remove_button.clicked.connect(lambda: self.remove_requested.emit(recommended_sound.path))
        for header_widget in (self.match_label, self.to_use_check_box, self.remove_button):
            self.header_layout.addWidget(header_widget)
        self.load(Path(recommended_sound.path))

    def show_sound(self, recommended_sound: RecommendedSound) -> None:
        """The sound as it is now (its "To use" may have been changed elsewhere)."""
        self.recommended_sound = recommended_sound
        self.to_use_check_box.blockSignals(True)  # shown, not a choice of the user
        self.to_use_check_box.setChecked(recommended_sound.to_use)
        self.to_use_check_box.blockSignals(False)
        self.retranslate()

    def retranslate(self) -> None:
        super().retranslate()
        self.to_use_check_box.setText(self.tr("To use"))
        self.to_use_check_box.setToolTip(self.tr("The montage will place the sounds to use"))
        self.remove_button.setToolTip(self.tr("Remove this sound (never proposed again for this sound cue)"))
        score = self.recommended_sound.score
        self.match_label.show_match(score, self.tr("Added by you") if score is None else "")
