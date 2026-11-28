"""The Sound design feature tab of an episode (between Rushes and Montage): its sound cues by scene and ambiance on
the left (`sound_cue_tree.py`), the chosen one on the right (`sound_cue_details.py`), where the sound library's
recommendations will be made.

Built like Rushes ▸ Characters. It reads the episode's script (`set_script`, at each change of the script); the tree
is rebuilt at once when the tab is shown, else when it is next shown (cheap), keeping the chosen sound.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QSplitter, QVBoxLayout, QWidget

from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.episode.sound_design.sound_cues import SceneSounds, SoundCue, list_scene_sounds
from easy_saga.ui.common.theme.spacing import apply_page_margins
from easy_saga.ui.episode.sound_design.sound_cue_details import SoundCueDetails
from easy_saga.ui.episode.sound_design.sound_cue_tree import SoundCueTree

_SPLITTER_SIZES = [420, 580]


class SoundDesignTab(QWidget):
    script_line_requested = Signal(int)  # show this line of the script

    def __init__(self) -> None:
        super().__init__()
        self._analyzed_script: AnalyzedScript | None = None
        self._is_shown_script_stale = False
        self.scene_sounds: list[SceneSounds] = []
        self.cue_tree = SoundCueTree()
        self.details = SoundCueDetails()
        self.cue_tree.sound_chosen.connect(self._on_sound_chosen)
        self.cue_tree.script_line_requested.connect(self.script_line_requested)
        self.details.script_line_requested.connect(self.script_line_requested)
        main_splitter = QSplitter(Qt.Orientation.Horizontal)
        main_splitter.addWidget(self.cue_tree)
        main_splitter.addWidget(self.details)
        main_splitter.setSizes(_SPLITTER_SIZES)
        tab_layout = QVBoxLayout(self)
        apply_page_margins(tab_layout)
        tab_layout.addWidget(main_splitter)

    def set_script(self, analyzed_script: AnalyzedScript) -> None:
        """The episode's script as it is now: its sounds are shown again (now if shown, else when next shown)."""
        self._analyzed_script = analyzed_script
        self._is_shown_script_stale = True
        if self.isVisible():
            self.refresh()

    def refresh(self) -> None:
        """Show the sounds of the script last given."""
        self._is_shown_script_stale = False
        self.scene_sounds = list_scene_sounds(self._analyzed_script) if self._analyzed_script is not None else []
        self.cue_tree.show_scene_sounds(self.scene_sounds)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if self._is_shown_script_stale:
            self.refresh()

    def _on_sound_chosen(self, sound_cue: SoundCue | None) -> None:
        scene_title, ambiance_text = "", None
        for scene in self.scene_sounds:
            for ambiance in scene.ambiances:
                if sound_cue in ambiance.sounds:
                    scene_title, ambiance_text = scene.scene_title, ambiance.place_text
        self.details.show_sound(sound_cue, scene_title, ambiance_text)
