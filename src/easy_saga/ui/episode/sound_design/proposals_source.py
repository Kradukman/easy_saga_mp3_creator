"""The library's sounds proposed for the script's sound lines, for the area of the chosen lines: one block per sound,
with Suggest / Suggest others above and a place to drop files below.

It keeps the recommendations of the episode (saved with it: `recommendations_changed`) and searches: the first time a
line is shown, at once, in the background (`library_recommender.py`), then when asked.
"""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout

from easy_saga.core.episode.sound_design.library_sound_ranking import LibrarySearch
from easy_saga.core.episode.sound_design.sound_cues import SceneSounds, SoundCue
from easy_saga.core.episode.sound_design.sound_recommendations import (
    CueRecommendations,
    RecommendedSound,
    find_cue_recommendations,
    put_cue_recommendations,
)
from easy_saga.ui.common.audio_file_drop import ask_audio_files, get_dropped_audio_paths
from easy_saga.ui.common.episode_selection import ScriptSoundLine
from easy_saga.ui.common.file_drop import FileDrop
from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.line_sounds.line_section import LineSection
from easy_saga.ui.common.line_sounds.line_sounds_source import LineSoundsSource, SectionPart
from easy_saga.ui.episode.sound_design.library_recommender import SUGGEST, SUGGEST_OTHERS, LibraryRecommender
from easy_saga.ui.episode.sound_design.recommendation_block import RecommendationBlock
from easy_saga.ui.episode.sound_design.sound_cue_details import SoundCueDetails


class ProposalsSource(LineSoundsSource):
    """The library's sounds proposed for the script's sound lines, for the area of the chosen lines."""

    recommendations_changed = Signal()  # the project saves them
    script_line_requested = Signal(int)  # Show in script

    def __init__(
        self, parent: QObject, recommendations: tuple[CueRecommendations, ...], recommender: LibraryRecommender | None
    ) -> None:
        super().__init__(parent)
        self.recommendations = recommendations
        self.scene_sounds: list[SceneSounds] = []
        self._notices: dict[SoundCue, str] = {}  # what the last search of a cue says (nothing close, …)
        self.recommender = recommender or LibraryRecommender(self)
        self.recommender.setParent(self)
        self.recommender.search_finished.connect(self._on_search_finished)
        self.recommender.search_failed.connect(self._on_search_failed)

    def find_recommendations(self, sound_cue: SoundCue) -> CueRecommendations | None:
        """The sounds proposed for that cue, or None."""
        return find_cue_recommendations(self.recommendations, sound_cue.line_index, sound_cue.text)

    def get_status(self, sound_cue: SoundCue) -> str:
        """What the cue's section says: searching, or the last notice."""
        if self.recommender.is_searching(sound_cue):
            return self.tr("Searching your library…")
        return self._notices.get(sound_cue, "")

    def find_place(self, sound_cue: SoundCue) -> tuple[str, str | None]:
        """The scene and the ambiance of a sound."""
        for scene in self.scene_sounds:
            for ambiance in scene.ambiances:
                if sound_cue in ambiance.sounds:
                    return scene.scene_title, ambiance.place_text
        return "", None

    # ----- The source -------------------------------------------------------------------

    def has_sounds_for(self, line: ScriptSoundLine) -> bool:
        return isinstance(line, SoundCue)

    def list_sounds(self, line: SoundCue) -> list[RecommendedSound]:
        cue_recommendations = self.find_recommendations(line)
        return list(cue_recommendations.sounds) if cue_recommendations is not None else []

    def get_player_key(self, sound: RecommendedSound) -> str:
        return sound.path

    def build_player(self, section: LineSection, sound: RecommendedSound) -> RecommendationBlock:
        block = RecommendationBlock(sound)
        block.to_use_toggled.connect(
            lambda path, to_use: self.change(section.line, lambda cue: cue.with_to_use(path, to_use))
        )
        block.remove_requested.connect(lambda path: self.change(section.line, lambda cue: cue.without(path)))
        return block

    def update_player(self, player: RecommendationBlock, section: LineSection, sound: RecommendedSound) -> bool:
        player.show_sound(sound)
        return True

    def get_title(self, line: SoundCue, player_count: int) -> str:
        return self.tr("Sounds of {0} ({1})").format(line.text, player_count)

    def build_top(self, section: LineSection) -> SectionPart:
        return CueTop(self, section)

    def build_bottom(self, section: LineSection) -> SectionPart:
        return CueDropHint(self, section)

    def on_shown(self, line: SoundCue) -> None:
        is_searched = line in self._notices or self.recommender.is_searching(line)
        if not is_searched and self.find_recommendations(line) is None:
            self.suggest(line, SUGGEST)  # the first time: no need to ask

    # ----- Searching, and the user's choices ----------------------------------------------

    def suggest(self, sound_cue: SoundCue, mode: str) -> None:
        """Search the library: SUGGEST (the best sounds now) or SUGGEST_OTHERS (the next ones)."""
        if not self._can_search(sound_cue):
            self.changed.emit()
            return
        cue_recommendations = self.find_recommendations(sound_cue)
        excluded_paths = set(cue_recommendations.removed_paths) if cue_recommendations else set()
        if mode == SUGGEST_OTHERS and cue_recommendations is not None:
            excluded_paths |= set(cue_recommendations.list_paths())
        self._notices.pop(sound_cue, None)
        self.recommender.search(sound_cue, mode, excluded_paths)
        self.changed.emit()

    def change(self, sound_cue: SoundCue, change: Callable[[CueRecommendations], CueRecommendations]) -> None:
        """A choice of the user on a cue's sounds (to use, removed, added)."""
        cue_recommendations = self._get_recommendations(sound_cue)
        changed = change(cue_recommendations)
        if changed != cue_recommendations:
            self._save(changed)

    def add_files(self, sound_cue: SoundCue, paths: list[Path]) -> None:
        """Add the user's files to the cue's sounds."""
        self.change(sound_cue, lambda cue: cue.with_added([str(path) for path in paths]))

    def _get_recommendations(self, sound_cue: SoundCue) -> CueRecommendations:
        """Those of the cue, at its line now (the script may have moved it)."""
        found = self.find_recommendations(sound_cue)
        if found is None:
            return CueRecommendations(sound_cue.line_index, sound_cue.text)
        return replace(found, line_index=sound_cue.line_index)

    def _can_search(self, sound_cue: SoundCue) -> bool:
        """The models are there and the cue has words to search with; else the notice says why."""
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
        return False

    def _on_search_finished(self, sound_cue: SoundCue, mode: str, library_search: LibrarySearch) -> None:
        cue_recommendations = self._get_recommendations(sound_cue)
        words = ", ".join(sound_cue.english_words)
        if library_search.analysed_count == 0:
            self._notices[sound_cue] = self.tr(
                "Your sound library has no analysed sound yet: View ▸ Sound library…, then Analyze."
            )
        elif not library_search.found:
            self._notices[sound_cue] = (
                self.tr("No other sound of your library is close to “{0}”.").format(words)
                if mode == SUGGEST_OTHERS
                else self.tr("No sound of your library is close to “{0}”.").format(words)
            )
        if mode == SUGGEST_OTHERS:
            self._save(cue_recommendations.with_more(library_search.found))
        else:
            self._save(cue_recommendations.with_suggestions(library_search.found))

    def _on_search_failed(self, sound_cue: SoundCue, error_message: str) -> None:
        self._notices[sound_cue] = self.tr("The search failed: {0}").format(error_message)
        self.changed.emit()

    def _save(self, cue_recommendations: CueRecommendations) -> None:
        self.recommendations = put_cue_recommendations(self.recommendations, cue_recommendations)
        self.changed.emit()
        self.recommendations_changed.emit()


class CueTop(SectionPart):
    """Above a sound line's sounds: its details (when it is alone), Suggest, Suggest others, what the search says."""

    def __init__(self, source: ProposalsSource, section: LineSection) -> None:
        super().__init__()
        self._source = source
        self.details = SoundCueDetails()
        self.details.script_line_requested.connect(source.script_line_requested)
        self.suggest_button, self.suggest_others_button = QPushButton(), QPushButton()
        self.suggest_button.clicked.connect(lambda: source.suggest(section.line, SUGGEST))
        self.suggest_others_button.clicked.connect(lambda: source.suggest(section.line, SUGGEST_OTHERS))
        self.status_label = build_hint_label()
        buttons_layout = QHBoxLayout()
        buttons_layout.addWidget(self.suggest_button)
        buttons_layout.addWidget(self.suggest_others_button)
        buttons_layout.addStretch()
        top_layout = QVBoxLayout(self)
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.addWidget(self.details)
        top_layout.addLayout(buttons_layout)
        top_layout.addWidget(self.status_label)

    def show_line(self, line: ScriptSoundLine, is_alone: bool) -> None:
        self.details.setVisible(is_alone)
        self.details.show_sound(line, *self._source.find_place(line))
        self.suggest_button.setText(self.tr("Suggest"))
        self.suggest_button.setToolTip(self.tr("Look again in your sound library (e.g. after adding sounds)"))
        self.suggest_others_button.setText(self.tr("Suggest others"))
        self.suggest_others_button.setToolTip(self.tr("Other sounds of your library close to this one"))
        self.suggest_others_button.setEnabled(bool(self._source.list_sounds(line)))
        status_text = self._source.get_status(line)
        self.status_label.setText(status_text)
        self.status_label.setVisible(bool(status_text))


class CueDropHint(SectionPart):
    """Below a sound line's sounds: audio files dropped on its section are added to it."""

    def __init__(self, source: ProposalsSource, section: LineSection) -> None:
        super().__init__()
        self.drop_hint_label = build_hint_label(is_centered=True)
        self.drop = FileDrop(section, get_dropped_audio_paths)
        self.drop.files_dropped.connect(lambda paths: source.add_files(section.line, paths))
        self.add_files_button = QPushButton()  # the keyboard way of the drop
        self.add_files_button.clicked.connect(lambda: self._add_chosen_files(source, section))
        hint_layout = QVBoxLayout(self)
        hint_layout.setContentsMargins(0, 0, 0, 0)
        hint_layout.addWidget(self.drop_hint_label)
        hint_layout.addWidget(self.add_files_button, alignment=Qt.AlignmentFlag.AlignHCenter)

    def show_line(self, line: ScriptSoundLine, is_alone: bool) -> None:
        self.drop_hint_label.setText(
            self.tr("Drop sounds of the library or audio files here to add them to this sound.")
        )
        self.add_files_button.setText(self.tr("Add sound files…"))

    def _add_chosen_files(self, source: ProposalsSource, section: LineSection) -> None:
        chosen_paths = ask_audio_files(self, self.tr("Add sound files"))
        if chosen_paths:
            source.add_files(section.line, chosen_paths)
