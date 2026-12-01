"""The Sound design feature tab of an episode (between Rushes and Montage): its sound cues by scene and ambiance on
the left (`sound_cue_tree.py`), the chosen one on the right (`sound_cue_details.py`) with the sounds of the library
proposed for it (`recommendation_panel.py`).

Built like Rushes ▸ Characters. It reads the episode's script (`set_script`, at each change of the script); the tree
is rebuilt at once when the tab is shown, else when it is next shown (cheap), keeping the chosen sound.

The recommendations are kept here and saved with the episode (`recommendations_changed`). The first time a cue is
chosen, its sounds are searched at once (in the background, `library_recommender.py`); "Suggest" and "Suggest
others" search again. Each sound row of the tree shows how many of its sounds are to use ("2/3").
"""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QSplitter, QVBoxLayout, QWidget

from easy_saga.ui.common.remembered_splitter import remember_splitter_sizes
from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.episode.sound_design.library_sound_ranking import LibrarySearch
from easy_saga.core.episode.sound_design.sound_cues import SceneSounds, SoundCue, list_scene_sounds, list_sound_cues
from easy_saga.core.episode.sound_design.sound_recommendations import (
    CueRecommendations,
    find_cue_recommendations,
    put_cue_recommendations,
)
from easy_saga.ui.common.audio_block import install_space_to_play
from easy_saga.ui.common.episode_selection import EpisodeSelection
from easy_saga.ui.common.theme.spacing import apply_page_margins
from easy_saga.ui.episode.sound_design.library_recommender import SUGGEST, SUGGEST_OTHERS, LibraryRecommender
from easy_saga.ui.episode.sound_design.recommendation_panel import RecommendationPanel
from easy_saga.ui.episode.sound_design.sound_cue_details import SoundCueDetails
from easy_saga.ui.episode.sound_design.sound_cue_tree import SoundCueTree

_SPLITTER_SIZES = [420, 580]


class SoundDesignTab(DockableArea):
    script_line_requested = Signal(int)  # show this line of the script
    recommendations_changed = Signal()  # the project saves them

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
        self._recommendations = sound_recommendations
        self._notices: dict[SoundCue, str] = {}  # what the last search of a cue says (nothing close, …)
        self.scene_sounds: list[SceneSounds] = []
        self.recommender = recommender or LibraryRecommender(self)
        self.recommender.setParent(self)
        self.recommender.search_finished.connect(self._on_search_finished)
        self.recommender.search_failed.connect(self._on_search_failed)
        self.cue_tree = SoundCueTree()
        self.details = SoundCueDetails()
        self.recommendation_panel = RecommendationPanel()
        self._connect_parts()
        self._build_layout()
        install_space_to_play(self)  # Space: the proposed sound used last

    def get_sound_recommendations(self) -> tuple[CueRecommendations, ...]:
        return self._recommendations

    def find_recommendations(self, sound_cue: SoundCue) -> CueRecommendations | None:
        return find_cue_recommendations(self._recommendations, sound_cue.line_index, sound_cue.text)

    def set_script(self, analyzed_script: AnalyzedScript) -> None:
        """The episode's script as it is now: its sounds are shown again (now if shown, else when next shown)."""
        self.scene_sounds = list_scene_sounds(analyzed_script)
        self.selection.follow_cues(list_sound_cues(self.scene_sounds))
        self._is_shown_script_stale = True
        if self.is_shown_anywhere():
            self.refresh()

    def refresh(self) -> None:
        """Show the sounds of the script last given."""
        self._is_shown_script_stale = False
        self._is_following = True
        self.cue_tree.show_scene_sounds(self.scene_sounds)
        self._is_following = False
        self._show_chosen_cue()
        self._show_counts()

    def suggest(self, mode: str) -> None:
        """Search the library for the chosen cue: SUGGEST (the best sounds now) or SUGGEST_OTHERS (the next ones)."""
        sound_cue = self.cue_tree.chosen_sound
        if sound_cue is None or not self._can_search(sound_cue):
            return
        cue_recommendations = self.find_recommendations(sound_cue)
        excluded_paths = set(cue_recommendations.removed_paths) if cue_recommendations else set()
        if mode == SUGGEST_OTHERS and cue_recommendations is not None:
            excluded_paths |= set(cue_recommendations.list_paths())
        self._notices.pop(sound_cue, None)
        self.recommender.search(sound_cue, mode, excluded_paths)
        self._show_chosen_recommendations()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.refresh_if_needed()

    def refresh_if_needed(self) -> None:
        if self._is_shown_script_stale:
            self.refresh()

    def _connect_parts(self) -> None:
        self.cue_tree.sound_chosen.connect(self._on_sound_chosen)
        self.cue_tree.sound_clicked.connect(lambda sound_cue: self.selection.choose_lines((), (sound_cue,)))
        self.selection.cues_changed.connect(lambda _cues: self._on_cues_chosen())
        self.cue_tree.script_line_requested.connect(self.script_line_requested)
        self.details.script_line_requested.connect(self.script_line_requested)
        self.recommendation_panel.suggest_requested.connect(self.suggest)
        self.recommendation_panel.files_dropped.connect(self._on_files_dropped)
        self.recommendation_panel.to_use_toggled.connect(
            lambda path, to_use: self._change_chosen(lambda cue: cue.with_to_use(path, to_use))
        )
        self.recommendation_panel.remove_requested.connect(
            lambda path: self._change_chosen(lambda cue: cue.without(path))
        )

    def _build_layout(self) -> None:
        right_column = QWidget()
        right_layout = QVBoxLayout(right_column)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.addWidget(self.details)
        right_layout.addWidget(self.recommendation_panel, stretch=1)
        main_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.proposals_area = DockableArea("sounds.proposals", content=right_column)
        main_splitter.addWidget(self.cue_tree.home)
        main_splitter.addWidget(self.proposals_area.home)
        remember_splitter_sizes(main_splitter, "sound_design/splitter_state", _SPLITTER_SIZES)
        tab_layout = QVBoxLayout(self.area_body)
        apply_page_margins(tab_layout)
        tab_layout.addWidget(main_splitter)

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
        scene_title, ambiance_text = "", None
        for scene in self.scene_sounds:
            for ambiance in scene.ambiances:
                if sound_cue in ambiance.sounds:
                    scene_title, ambiance_text = scene.scene_title, ambiance.place_text
        self.details.show_sound(sound_cue, scene_title, ambiance_text)
        if sound_cue is not None and self.find_recommendations(sound_cue) is None and sound_cue not in self._notices:
            self.suggest(SUGGEST)  # the first time: no need to ask
        self._show_chosen_recommendations()

    def _can_search(self, sound_cue: SoundCue) -> bool:
        """The models are there and the cue has words to search with; else the panel says why."""
        if not self.recommender.are_models_ready():
            self._notices[sound_cue] = self.tr(
                "The sound models are not downloaded yet: Tools ▸ Sound analysis…, then come back here."
            )
        elif not sound_cue.english_words:
            self._notices[sound_cue] = self.tr(
                "Nothing to search with: the glossary knows no word of this line (Tools ▸ Sound analysis…)."
            )
        else:
            return True
        self._show_chosen_recommendations()
        return False

    def _on_search_finished(self, sound_cue: SoundCue, mode: str, library_search: LibrarySearch) -> None:
        cue_recommendations = self.find_recommendations(sound_cue) or CueRecommendations(
            sound_cue.line_index, sound_cue.text
        )
        cue_recommendations = _at_line(cue_recommendations, sound_cue)
        words = ", ".join(sound_cue.english_words)
        if library_search.analysed_count == 0:
            self._notices[sound_cue] = self.tr(
                "Your sound library has no analysed sound yet: Application ▸ Sound library…, then Analyze."
            )
        elif not library_search.found:
            self._notices[sound_cue] = (
                self.tr("No other sound of your library is close to “{0}”.").format(words)
                if mode == SUGGEST_OTHERS
                else self.tr("No sound of your library is close to “{0}”.").format(words)
            )
        if mode == SUGGEST_OTHERS:
            cue_recommendations = cue_recommendations.with_more(library_search.found)
        else:
            cue_recommendations = cue_recommendations.with_suggestions(library_search.found)
        self._save(cue_recommendations)

    def _on_search_failed(self, sound_cue: SoundCue, error_message: str) -> None:
        self._notices[sound_cue] = self.tr("The search failed: {0}").format(error_message)
        self._show_chosen_recommendations()

    def _on_files_dropped(self, dropped_paths: list[Path]) -> None:
        self._change_chosen(lambda cue: cue.with_added([str(path) for path in dropped_paths]))

    def _change_chosen(self, change: Callable[[CueRecommendations], CueRecommendations]) -> None:
        """A choice of the user on the chosen cue's sounds (to use, removed, added)."""
        sound_cue = self.cue_tree.chosen_sound
        if sound_cue is None:
            return
        cue_recommendations = self.find_recommendations(sound_cue) or CueRecommendations(
            sound_cue.line_index, sound_cue.text
        )
        changed = change(_at_line(cue_recommendations, sound_cue))
        if changed != cue_recommendations:
            self._save(changed)

    def _save(self, cue_recommendations: CueRecommendations) -> None:
        self._recommendations = put_cue_recommendations(self._recommendations, cue_recommendations)
        self._show_chosen_recommendations()
        self._show_counts()
        self.recommendations_changed.emit()

    def _show_chosen_recommendations(self) -> None:
        sound_cue = self.cue_tree.chosen_sound
        if sound_cue is None:
            self.recommendation_panel.show_recommendations(None, has_cue=False)
            self.recommendation_panel.set_status("")
            return
        self.recommendation_panel.show_recommendations(self.find_recommendations(sound_cue))
        if self.recommender.is_searching(sound_cue):
            self.recommendation_panel.set_status(self.tr("Searching your library…"))
        else:
            self.recommendation_panel.set_status(self._notices.get(sound_cue, ""))

    def _show_counts(self) -> None:
        """Each sound row: its sounds to use, of its sounds ("2/3"); nothing before a search."""
        counts = {}
        for scene in self.scene_sounds:
            for ambiance in scene.ambiances:
                for sound_cue in ambiance.sounds:
                    cue_recommendations = self.find_recommendations(sound_cue)
                    if cue_recommendations is not None:
                        counts[sound_cue.line_index] = (
                            f"{cue_recommendations.count_to_use()}/{len(cue_recommendations.sounds)}"
                        )
        self.cue_tree.set_sound_counts(counts)


def _at_line(cue_recommendations: CueRecommendations, sound_cue: SoundCue) -> CueRecommendations:
    """The recommendations at the cue's line now (the script may have moved it)."""
    return replace(cue_recommendations, line_index=sound_cue.line_index)
