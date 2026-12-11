"""The Sound design feature tab of an episode (between Rushes and Montage): its sound cues by scene and ambiance on
the left (`sound_cue_tree.py`), the area of the chosen lines on the right (`ui/common/line_sounds/`), which gets the
sounds of the library proposed for the cues from `proposals_source.py`.

Built like Rushes ▸ Characters. It reads the episode's script (`set_script`, at each change of the script); the tree
is rebuilt at once when the tab is shown, else when it is next shown, keeping the chosen sound. Each sound row of the
tree shows how many of its sounds are to use ("2/3"). "Sound library…" opens the library, to drag its sounds onto a
sound line of the area.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QSplitter, QVBoxLayout

from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.episode.sound_design.sound_cues import SoundCue, list_scene_sounds, list_sound_cues
from easy_saga.core.episode.sound_design.sound_recommendations import CueRecommendations
from easy_saga.ui.common.audio_block import install_space_to_play
from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.ui.common.episode_selection import EpisodeSelection
from easy_saga.ui.common.line_sounds.line_sounds_area import LineSoundsArea
from easy_saga.ui.common.remembered_splitter import remember_splitter_sizes
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.spacing import apply_page_margins
from easy_saga.ui.episode.sound_design.library_recommender import LibraryRecommender
from easy_saga.ui.episode.sound_design.proposals_source import ProposalsSource
from easy_saga.ui.episode.sound_design.sound_cue_tree import SoundCueTree

_SPLITTER_SIZES = [420, 580]


class SoundDesignTab(DockableArea):
    """The Sound design feature of an episode: its sound cues, and the library's sounds proposed for them."""

    script_line_requested = Signal(int)  # show this line of the script
    recommendations_changed = Signal()  # the project saves them
    sound_library_requested = Signal()  # open it, to drag its sounds here

    def __init__(
        self,
        sound_recommendations: tuple[CueRecommendations, ...] = (),
        recommender: LibraryRecommender | None = None,
        selection: EpisodeSelection | None = None,
    ) -> None:
        super().__init__("sounds", has_title_bar=False)
        self.selection = selection or EpisodeSelection(self)  # what is chosen in the episode
        self._is_following = False  # a row shown for the selection: not a choice of the user
        self._is_shown_script_stale = False
        self.sound_library_button = QPushButton()
        self.cue_tree = SoundCueTree()
        self.proposals = ProposalsSource(self, sound_recommendations, recommender)
        self.proposals_area = LineSoundsArea("sounds.proposals", self.selection)
        self.proposals_area.add_source(self.proposals)
        self._connect_parts()
        self._build_layout()
        install_space_to_play(self)  # Space: the proposed sound used last
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def get_sound_recommendations(self) -> tuple[CueRecommendations, ...]:
        """The sounds proposed for every cue (saved with the project)."""
        return self.proposals.recommendations

    def set_script(self, analyzed_script: AnalyzedScript) -> None:
        """The episode's script as it is now: its sounds are shown again (now if shown, else when next shown)."""
        self.proposals.scene_sounds = list_scene_sounds(analyzed_script)
        self.selection.follow_cues(list_sound_cues(self.proposals.scene_sounds))
        self._is_shown_script_stale = True
        if self.is_shown_anywhere():
            self.refresh()

    def refresh(self) -> None:
        """Show the sounds of the script last given."""
        self._is_shown_script_stale = False
        self._is_following = True
        self.cue_tree.show_scene_sounds(self.proposals.scene_sounds)
        self._is_following = False
        self._show_chosen_cue()
        self._show_counts()

    def retranslate(self) -> None:
        self.sound_library_button.setText(self.tr("Sound library…"))
        self.sound_library_button.setToolTip(
            self.tr("Open the sound library: drag its sounds onto a sound line of “Takes and sounds” to use them there")
        )

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.refresh_if_needed()

    def refresh_if_needed(self) -> None:
        if self._is_shown_script_stale:
            self.refresh()

    def _connect_parts(self) -> None:
        self.sound_library_button.clicked.connect(self.sound_library_requested)
        self.cue_tree.sound_chosen.connect(self._on_sound_chosen)
        self.cue_tree.sound_clicked.connect(lambda sound_cue: self.selection.choose_lines((), (sound_cue,)))
        self.selection.cues_changed.connect(lambda _cues: self._on_cues_chosen())
        self.cue_tree.script_line_requested.connect(self.script_line_requested)
        self.proposals.script_line_requested.connect(self.script_line_requested)
        self.proposals.recommendations_changed.connect(self._show_counts)
        self.proposals.recommendations_changed.connect(self.recommendations_changed)

    def _build_layout(self) -> None:
        button_row = QHBoxLayout()
        button_row.addWidget(self.sound_library_button)
        button_row.addStretch()
        main_splitter = QSplitter(Qt.Orientation.Horizontal)
        main_splitter.addWidget(self.cue_tree.home)
        main_splitter.addWidget(self.proposals_area.home)
        remember_splitter_sizes(main_splitter, "sound_design/splitter_state", _SPLITTER_SIZES)
        tab_layout = QVBoxLayout(self.area_body)
        apply_page_margins(tab_layout)
        tab_layout.addLayout(button_row)
        tab_layout.addWidget(main_splitter, stretch=1)

    def _on_cues_chosen(self) -> None:
        if not self._is_shown_script_stale:
            self._show_chosen_cue()

    def _show_chosen_cue(self) -> None:
        """The first sound chosen in the episode, in the tree."""
        if self.selection.cues and self.cue_tree.chosen_sound not in self.selection.cues:
            self._is_following = True
            self.cue_tree.choose_sound(self.selection.cues[0])
            self._is_following = False

    def _on_sound_chosen(self, sound_cue: SoundCue | None) -> None:
        if sound_cue is not None and not self._is_following:
            self.selection.choose_lines((), (sound_cue,))

    def _show_counts(self) -> None:
        """Each sound row: its sounds to use, of its sounds ("2/3"); nothing before a search."""
        counts = {}
        for sound_cue in list_sound_cues(self.proposals.scene_sounds):
            cue_recommendations = self.proposals.find_recommendations(sound_cue)
            if cue_recommendations is not None:
                counts[sound_cue] = f"{cue_recommendations.count_to_use()}/{len(cue_recommendations.sounds)}"
        self.cue_tree.set_sound_counts(counts)
