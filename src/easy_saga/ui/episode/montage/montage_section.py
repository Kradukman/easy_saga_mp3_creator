"""Edit and Mix, the feature of an episode: its tabs, Characters (the plugins of each character and setup), Places
(the plugins of each place of the script), Before (the rough montage generated before the editing), Ongoing (the work
on a Reaper project being edited) and Mapping (a Reaper project's effects given to characters, setups and places), as
view buttons over the pages, like the Rushes feature. Characters is shown first.

The section keeps the Reaper projects the app wrote for the episode (generated in Before, or tidied into a new file
in Ongoing; saved with the episode): Ongoing and Mapping list them to open one again. It owns the episode's plugin
chains (`plugin_chains`, `episode_plugin_chains.py`), shared by Characters, Places and Mapping."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Signal

from easy_saga.core.episode.montage.montage_model import MontagePlace
from easy_saga.core.episode.montage.montage_projects import (
    forget_montage_project,
    remember_montage_project,
    replace_montage_project,
)
from easy_saga.core.episode.montage.plugin_chains import PluginChain, build_place_target
from easy_saga.core.episode.montage.script_places import ScriptPlace
from easy_saga.core.episode.script.script_overview import CharacterStats
from easy_saga.core.project.recording_setups import EpisodeRecordingSetups
from easy_saga.ui.common.docking.view_section import ViewSection
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.episode.montage.episode_plugin_chains import EpisodePluginChains
from easy_saga.ui.episode.montage.mapping_tab import MappingTab
from easy_saga.ui.episode.montage.montage_characters_tab import MontageCharactersTab
from easy_saga.ui.episode.montage.montage_tab import MontageInputs, MontageTab
from easy_saga.ui.episode.montage.ongoing_montage_tab import OngoingMontageTab
from easy_saga.ui.episode.montage.places_tab import PlacesTab

CHARACTERS_VIEW, PLACES_VIEW, BEFORE_VIEW, ONGOING_VIEW, MAPPING_VIEW = (
    "characters",
    "places",
    "before",
    "ongoing",
    "mapping",
)
CHARACTERS_TAB_INDEX, PLACES_TAB_INDEX, BEFORE_TAB_INDEX, ONGOING_TAB_INDEX, MAPPING_TAB_INDEX = range(5)
_VIEW_KEYS = (CHARACTERS_VIEW, PLACES_VIEW, BEFORE_VIEW, ONGOING_VIEW, MAPPING_VIEW)


class MontageSection(ViewSection):
    """The view buttons over the Characters, Places, Before, Ongoing and Mapping tabs; Characters is shown first."""

    generated_projects_changed = Signal()  # `montage_project_paths` changed: the episode is to save

    def __init__(
        self,
        read_montage_inputs: Callable[[], MontageInputs],
        montage_project_paths: tuple[str, ...] = (),
        read_character_stats: Callable[[], list[CharacterStats]] = list,
        plugin_chains: tuple[PluginChain, ...] = (),
        read_episode_id: Callable[[], str] = str,
        read_places: Callable[[], list[ScriptPlace]] = list,
    ) -> None:
        """`read_episode_id`: the episode's id (not through `read_montage_inputs`, which asks the Characters tab for its
        plugins); `read_places`: the script's places as they are now."""
        super().__init__("montage", _VIEW_KEYS)
        self.montage_project_paths = montage_project_paths
        self.plugin_chains = EpisodePluginChains(plugin_chains, read_episode_id)
        self.characters_tab = MontageCharactersTab(read_character_stats, self.plugin_chains)
        self.places_tab = PlacesTab(read_places, self.plugin_chains)
        self.before_tab = MontageTab(read_montage_inputs)
        self.ongoing_tab = OngoingMontageTab(read_montage_inputs)
        self.mapping_tab = MappingTab(self.plugin_chains, read_places, read_episode_id)
        self.before_tab.show_generated_project(Path(montage_project_paths[0]) if montage_project_paths else None)
        self.before_tab.project_generated.connect(self._on_project_written)
        self.ongoing_tab.project_written.connect(self._on_project_written)
        for picker in (self.ongoing_tab.picker, self.mapping_tab.picker):
            picker.set_generated_projects(montage_project_paths)
            picker.generated_projects.project_forgotten.connect(self._on_project_forgotten)
            picker.project_relocated.connect(self._on_project_relocated)
        self._show_pages((self.characters_tab, self.places_tab, self.before_tab, self.ongoing_tab, self.mapping_tab))
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def retranslate(self) -> None:
        self.view_selector.view_buttons[CHARACTERS_VIEW].setText(self.tr("Characters"))
        self.view_selector.view_buttons[BEFORE_VIEW].setText(self.tr("Before"))
        self.view_selector.view_buttons[PLACES_VIEW].setText(self.tr("Places"))
        self.view_selector.view_buttons[ONGOING_VIEW].setText(self.tr("Ongoing"))
        self.view_selector.view_buttons[MAPPING_VIEW].setText(self.tr("Mapping"))

    def set_project_folder(self, project_folder: Path | None) -> None:
        """The Easy Saga project's folder (None: not saved yet): its backups, for the tabs."""
        self.before_tab.set_project_folder(project_folder)
        self.ongoing_tab.set_project_folder(project_folder)
        self.mapping_tab.set_project_folder(project_folder)

    def build_montage_places(self, places: list[ScriptPlace]) -> tuple[MontagePlace, ...]:
        """The script's places with their plugins in this episode (their own, or re-used), for Before."""
        return tuple(
            MontagePlace(place.key, place.name, self.plugin_chains.find(build_place_target(place.key)).plugins)
            for place in places
        )

    def set_recording_setups(self, recording_setups: EpisodeRecordingSetups) -> None:
        """The project's characters of the episode with their setups, for the tabs that list them."""
        self.characters_tab.set_recording_setups(recording_setups)
        self.mapping_tab.set_recording_setups(recording_setups)

    def _on_project_relocated(self, old_path: Path, new_path: Path) -> None:
        """A missing project found again (Browse…) or restored from a backup: the list points to it, in its place."""
        self._set_project_paths(replace_montage_project(self.montage_project_paths, str(old_path), str(new_path)))

    def _on_project_written(self, project_path: Path) -> None:
        self._set_project_paths(remember_montage_project(self.montage_project_paths, str(project_path)))

    def _on_project_forgotten(self, project_path: Path) -> None:
        self._set_project_paths(forget_montage_project(self.montage_project_paths, str(project_path)))

    def _set_project_paths(self, project_paths: tuple[str, ...]) -> None:
        self.montage_project_paths = project_paths
        self.ongoing_tab.set_generated_projects(project_paths)
        self.mapping_tab.set_generated_projects(project_paths)
        self.generated_projects_changed.emit()
