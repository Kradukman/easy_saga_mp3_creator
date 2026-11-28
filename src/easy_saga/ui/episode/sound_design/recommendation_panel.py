"""The proposed sounds of the chosen cue, under its details in the Sound design tab.

On top, "Suggest" (look again: the library may have new sounds) and "Suggest others" (the next best ones), with a
line saying what happens ("Searching your library…", nothing close enough, the library not analysed yet); below, one
block per sound (`recommendation_block.py`), to pre-listen to it and to choose it. Audio files dropped on the panel
are added to the cue. Only one block plays at a time.

The panel only shows and asks: the Sound design tab keeps the recommendations, searches and saves them.
"""

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from easy_saga.core.episode.sound_design.sound_recommendations import CueRecommendations, RecommendedSound
from easy_saga.ui.common.audio_file_drop import AudioFileDrop
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.spacing import SPACING_S
from easy_saga.ui.common.theme.style_state import set_text_role
from easy_saga.ui.episode.sound_design.library_recommender import SUGGEST, SUGGEST_OTHERS
from easy_saga.ui.episode.sound_design.recommendation_block import RecommendationBlock


class RecommendationPanel(QWidget):
    suggest_requested = Signal(str)  # SUGGEST or SUGGEST_OTHERS
    files_dropped = Signal(list)  # list[Path]: added to the cue
    to_use_toggled = Signal(str, bool)  # path, to use
    remove_requested = Signal(str)  # path

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("RecommendationPanel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)  # for the drop outline
        self.blocks: list[RecommendationBlock] = []
        self._has_cue = False
        self.suggest_button = QPushButton()
        self.suggest_button.clicked.connect(lambda: self.suggest_requested.emit(SUGGEST))
        self.suggest_others_button = QPushButton()
        self.suggest_others_button.clicked.connect(lambda: self.suggest_requested.emit(SUGGEST_OTHERS))
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        set_text_role(self.status_label, "muted")
        self.drop_hint_label = QLabel()
        self.drop_hint_label.setWordWrap(True)
        self.drop_hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        set_text_role(self.drop_hint_label, "muted")
        self.blocks_layout = QVBoxLayout()
        self.blocks_layout.setSpacing(SPACING_S)
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QScrollArea.Shape.NoFrame)
        self._build_layout()
        self.drop = AudioFileDrop(self, [self.scroll_area.viewport()])
        self.drop.files_dropped.connect(self._on_files_dropped)
        self.show_recommendations(None, has_cue=False)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def show_recommendations(self, cue_recommendations: CueRecommendations | None, has_cue: bool = True) -> None:
        """The cue's sounds (None: none yet); `has_cue` False: no cue chosen, the panel waits."""
        self._has_cue = has_cue
        sounds = cue_recommendations.sounds if cue_recommendations is not None else ()
        if [block.recommended_sound.path for block in self.blocks] != [sound.path for sound in sounds]:
            self._show_blocks(sounds)
        else:
            for block, recommended_sound in zip(self.blocks, sounds):
                block.recommended_sound = recommended_sound
                block.to_use_check_box.blockSignals(True)  # shown, not a choice of the user
                block.to_use_check_box.setChecked(recommended_sound.to_use)
                block.to_use_check_box.blockSignals(False)
        self.suggest_button.setEnabled(has_cue)
        self.suggest_others_button.setEnabled(has_cue and bool(sounds))
        self.drop_hint_label.setVisible(has_cue)
        self.setAcceptDrops(has_cue)

    def set_status(self, status_text: str) -> None:
        self.status_label.setText(status_text)
        self.status_label.setVisible(bool(status_text))

    def release(self) -> None:
        """Stop the sounds (the tab is hidden)."""
        for block in self.blocks:
            block.pause()

    def retranslate(self) -> None:
        self.suggest_button.setText(self.tr("Suggest"))
        self.suggest_button.setToolTip(self.tr("Look again in your sound library (e.g. after adding sounds)"))
        self.suggest_others_button.setText(self.tr("Suggest others"))
        self.suggest_others_button.setToolTip(self.tr("Other sounds of your library close to this one"))
        self.drop_hint_label.setText(self.tr("Drop sound files here to add them to this sound."))

    def _show_blocks(self, sounds: tuple[RecommendedSound, ...]) -> None:
        blocks_by_path = {block.recommended_sound.path: block for block in self.blocks}
        self.blocks = []
        for recommended_sound in sounds:
            block = blocks_by_path.pop(recommended_sound.path, None)
            if block is None:
                block = self._build_block(recommended_sound)
            block.recommended_sound = recommended_sound
            self.blocks.append(block)
        for gone_block in blocks_by_path.values():
            gone_block.release()
            gone_block.deleteLater()
        for index, block in enumerate(self.blocks):
            self.blocks_layout.insertWidget(index, block)  # before the stretch, in order

    def _build_block(self, recommended_sound: RecommendedSound) -> RecommendationBlock:
        block = RecommendationBlock(recommended_sound)
        block.to_use_toggled.connect(self.to_use_toggled)
        block.remove_requested.connect(self.remove_requested)
        block.playback_started.connect(lambda: self._pause_other_blocks(block))
        return block

    def _pause_other_blocks(self, playing_block: RecommendationBlock) -> None:
        for block in self.blocks:
            if block is not playing_block:
                block.pause()

    def _build_layout(self) -> None:
        buttons_layout = QHBoxLayout()
        buttons_layout.addWidget(self.suggest_button)
        buttons_layout.addWidget(self.suggest_others_button)
        buttons_layout.addStretch()
        blocks_widget = QWidget()
        blocks_widget_layout = QVBoxLayout(blocks_widget)
        blocks_widget_layout.setContentsMargins(0, 0, 0, 0)
        blocks_widget_layout.addLayout(self.blocks_layout)
        blocks_widget_layout.addWidget(self.drop_hint_label)
        blocks_widget_layout.addStretch()
        self.scroll_area.setWidget(blocks_widget)
        panel_layout = QVBoxLayout(self)
        panel_layout.setContentsMargins(0, 0, 0, 0)
        panel_layout.addLayout(buttons_layout)
        panel_layout.addWidget(self.status_label)
        panel_layout.addWidget(self.scroll_area, stretch=1)

    def _on_files_dropped(self, dropped_paths: list[Path]) -> None:
        if self._has_cue:
            self.files_dropped.emit(dropped_paths)
