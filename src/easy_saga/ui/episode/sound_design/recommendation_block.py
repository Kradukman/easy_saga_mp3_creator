"""One proposed sound of a cue: the shared audio player (name, waveform, play) with "To use" (on by default), how
close it is to the cue (or "Added by you") and a remove button. The montage will place the sounds to use (later)."""

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QCheckBox, QLabel, QStyle, QToolButton, QWidget

from easy_saga.core.episode.sound_design.sound_recommendations import RecommendedSound
from easy_saga.ui.common.audio_player_block import AudioPlayerBlock
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.style_state import set_text_role


class RecommendationBlock(AudioPlayerBlock):
    to_use_toggled = Signal(str, bool)  # path, to use
    remove_requested = Signal(str)  # path
    playback_started = Signal()  # the other blocks pause

    def __init__(self, recommended_sound: RecommendedSound, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.recommended_sound = recommended_sound
        self.score_label = QLabel()
        set_text_role(self.score_label, "muted")
        self.to_use_check_box = QCheckBox()
        self.to_use_check_box.setChecked(recommended_sound.to_use)
        self.to_use_check_box.toggled.connect(lambda to_use: self.to_use_toggled.emit(recommended_sound.path, to_use))
        self.remove_button = QToolButton()
        self.remove_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_TitleBarCloseButton))
        self.remove_button.setAutoRaise(True)
        self.remove_button.clicked.connect(lambda: self.remove_requested.emit(recommended_sound.path))
        for header_widget in (self.score_label, self.to_use_check_box, self.remove_button):
            self.header_layout.addWidget(header_widget)
        self.playback.playing_changed.connect(lambda is_playing: is_playing and self.playback_started.emit())
        self.load(Path(recommended_sound.path))
        self.retranslate_block()
        follow_changes(self, on_language_change=self.retranslate_block)

    def pause(self) -> None:
        if self.playback.is_playing():
            self.playback.toggle_play_pause()

    def retranslate_block(self) -> None:
        self.to_use_check_box.setText(self.tr("To use"))
        self.to_use_check_box.setToolTip(self.tr("The montage will place the sounds to use"))
        self.remove_button.setToolTip(self.tr("Remove this sound (never proposed again for this sound cue)"))
        score = self.recommended_sound.score
        self.score_label.setText(
            self.tr("Added by you") if score is None else self.tr("Match: {0} %").format(round(score * 100))
        )
