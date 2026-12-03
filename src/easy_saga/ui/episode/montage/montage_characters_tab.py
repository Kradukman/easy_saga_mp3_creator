"""Montage ▸ Characters: the plugins of each character and of each of its recording setups.

On the left the episode's characters with their setups (`ui/common/character_setup_list.py`, as in Script ▸
Characters); on the right the effects panel (`plugin_picker.py`) for the chosen row. A character's plugins go on its
folder track, a setup's on its setup folder, when Before generates the montage with "Set plugins on character folder
track". Each episode keeps its own lists (`plugin_chains`, saved with the episode: `plugin_chains_changed`); a row
without a list of its own re-uses the closest earlier episode's when Settings ▸ General ▸ Montage lets it
(`core/episode/montage/plugin_chains.py`; `read_episodes_chains` gives every episode's lists, in project order). The
normal voice row has none of its own (the character's row holds them), nor a speaker that is not one of the project's
characters.
"""

from collections.abc import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QSplitter, QVBoxLayout

from easy_saga.core.common.reaper_plugins import ReaperPlugin
from easy_saga.core.episode.montage.plugin_chains import (
    CHARACTER_FOLDER_SETUP_ID,
    EpisodeChains,
    FoundChain,
    PluginChain,
    find_plugin_chain,
    with_chain,
)
from easy_saga.core.episode.script.script_overview import CharacterStats
from easy_saga.core.project.project_characters import find_project_character
from easy_saga.core.project.project_model import ProjectCharacter
from easy_saga.core.project.recording_setups import EpisodeRecordingSetups
from easy_saga.ui.common.character_setup_list import CharacterSetupList
from easy_saga.ui.common.character_setup_tree_model import NORMAL_VOICE_SETUP_ID
from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.ui.common.montage_settings import read_is_plugins_reused
from easy_saga.ui.common.remembered_splitter import remember_splitter_sizes
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.spacing import apply_page_margins
from easy_saga.ui.episode.montage.plugin_picker import PluginPicker

_DEFAULT_SPLITTER_SIZES = [350, 650]


class MontageCharactersTab(DockableArea):
    """The characters and their setups, and the effects panel of the chosen one."""

    plugin_chains_changed = Signal()  # this episode's lists changed: the episode is to save

    def __init__(
        self,
        read_character_stats: Callable[[], list[CharacterStats]],
        plugin_chains: tuple[PluginChain, ...] = (),
        read_episode_id: Callable[[], str] = str,
    ) -> None:
        super().__init__("montage.characters", has_title_bar=False)
        self._read_character_stats = read_character_stats
        self._read_episode_id = read_episode_id
        self.plugin_chains = plugin_chains
        # Every episode's lists in project order (the episode pages give it); alone: this episode's.
        self.read_episodes_chains: Callable[[], list[EpisodeChains]] = lambda: [
            EpisodeChains(self._read_episode_id(), "", self.plugin_chains)
        ]
        self._recording_setups = EpisodeRecordingSetups()
        self.characters_list = CharacterSetupList()
        self.characters_list.chosen_changed.connect(self._show_chosen_plugins)
        self.plugin_picker = PluginPicker()
        self.plugin_picker.plugins_changed.connect(self._on_plugins_changed)
        self.list_area = DockableArea("montage.characters.list", content=self.characters_list)
        self.effects_area = DockableArea("montage.characters.effects", content=self.plugin_picker)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self.list_area.home)
        splitter.addWidget(self.effects_area.home)
        remember_splitter_sizes(splitter, "montage/characters_splitter_state", _DEFAULT_SPLITTER_SIZES)
        tab_layout = QVBoxLayout(self.area_body)
        apply_page_margins(tab_layout)
        tab_layout.addWidget(splitter)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def set_recording_setups(self, recording_setups: EpisodeRecordingSetups) -> None:
        """The project's characters of the episode, with their setups and plugins (after every change)."""
        self._recording_setups = recording_setups
        if self.is_shown_anywhere():
            self.refresh()

    def refresh(self) -> None:
        """The characters as the script has them now; the chosen row and its plugins shown again."""
        self.characters_list.show_characters(self._read_character_stats(), self._recording_setups)
        self._show_chosen_plugins(*self.characters_list.get_chosen())

    def build_folder_plugins(self) -> dict[tuple[str, str], tuple[ReaperPlugin, ...]]:
        """The plugins of every character's and setup's folder in this episode (its own lists, or re-used)."""
        folder_plugins = {}
        for character in self._recording_setups.characters:
            for setup_id in (CHARACTER_FOLDER_SETUP_ID, *(setup.setup_id for setup in character.recording_setups)):
                found_chain = self.find_chain(character.character_id, setup_id)
                if found_chain.plugins:
                    folder_plugins[(character.character_id, setup_id)] = found_chain.plugins
        return folder_plugins

    def retranslate(self) -> None:
        self._show_chosen_plugins(*self.characters_list.get_chosen())

    def showEvent(self, event: QShowEvent) -> None:
        """The script may have changed while the tab was hidden."""
        super().showEvent(event)
        self.refresh()

    def _show_chosen_plugins(self, character_name: str, setup_id: str | None) -> None:
        character = self._find_character(character_name)
        if not character_name:
            self.plugin_picker.set_target("", None, self.tr("Choose a character or one of its setups."))
        elif character is None:
            hint = self.tr("{0} is not a character of the project yet: add it to give it plugins.").format(
                character_name
            )
            self.plugin_picker.set_target(character_name, None, hint)
        elif setup_id == NORMAL_VOICE_SETUP_ID:
            hint = self.tr("The normal voice uses the plugins of {0}'s own row.").format(character.name)
            self.plugin_picker.set_target(character.name, None, hint)
        elif setup_id is None:
            self.plugin_picker.set_target(character.name, self.find_chain(character.character_id, "").plugins)
        else:
            setup = next(setup for setup in character.recording_setups if setup.setup_id == setup_id)
            setup_plugins = self.find_chain(character.character_id, setup_id).plugins
            self.plugin_picker.set_target(f"{character.name} ▸ {setup.name}", setup_plugins)

    def _on_plugins_changed(self, plugins: tuple[ReaperPlugin, ...]) -> None:
        character_name, setup_id = self.characters_list.get_chosen()
        character = self._find_character(character_name)
        if character is not None:
            row_setup_id = setup_id if setup_id is not None else CHARACTER_FOLDER_SETUP_ID
            self.plugin_chains = with_chain(self.plugin_chains, character.character_id, row_setup_id, plugins)
            self.plugin_chains_changed.emit()

    def find_chain(self, character_id: str, setup_id: str) -> FoundChain:
        """The row's plugins in this episode: its own list, or (when the setting lets it) an earlier episode's."""
        return find_plugin_chain(
            self.read_episodes_chains(), self._read_episode_id(), character_id, setup_id, read_is_plugins_reused()
        )

    def _find_character(self, character_name: str) -> ProjectCharacter | None:
        if not character_name:
            return None
        return find_project_character(self._recording_setups.characters, character_name)
