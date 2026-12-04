"""Edit and Mix ▸ Characters: the plugins of each character and of each of its recording setups, in this episode.

A `PluginChainsTab` (the chosen row's plugins, the plugins to drag onto it, re-use from other episodes) whose list is
the episode's characters with their setups (`ui/common/character_setup_list.py`, as in Script ▸ Characters). A
character's plugins go on its folder track, a setup's on its setup folder, when Before generates the montage with "Set
plugins on character folder track". The normal voice row has none of its own (the character's row holds them), nor a
speaker that is not one of the project's characters.
"""

from collections.abc import Callable

from PySide6.QtWidgets import QMenu

from easy_saga.core.episode.montage.plugin_chains import CHARACTER_FOLDER_SETUP_ID, ChainTarget
from easy_saga.core.episode.script.script_overview import CharacterStats
from easy_saga.core.project.project_characters import find_project_character
from easy_saga.core.project.project_model import ProjectCharacter
from easy_saga.core.project.recording_setups import EpisodeRecordingSetups
from easy_saga.core.reaper.reaper_plugins import ReaperPlugin
from easy_saga.ui.common.character_setup_list import CharacterSetupList
from easy_saga.ui.common.character_setup_tree_model import NORMAL_VOICE_SETUP_ID
from easy_saga.ui.episode.montage.episode_plugin_chains import EpisodePluginChains
from easy_saga.ui.episode.montage.plugin_chains_tab import ChosenRow, PluginChainsTab


class MontageCharactersTab(PluginChainsTab):
    """The characters and their setups, the chosen row's plugins, and the plugins to drag onto it."""

    def __init__(self, read_character_stats: Callable[[], list[CharacterStats]], chains: EpisodePluginChains) -> None:
        self._read_character_stats = read_character_stats
        self._recording_setups = EpisodeRecordingSetups()
        self.characters_list = CharacterSetupList(add_row_actions=self._add_row_actions)
        super().__init__("montage.characters", chains, self.characters_list)
        self.characters_list.chosen_changed.connect(lambda *_row: self.show_chosen_plugins())
        self.show_chosen_plugins()

    def set_recording_setups(self, recording_setups: EpisodeRecordingSetups) -> None:
        """The project's characters of the episode, with their setups and plugins (after every change)."""
        self._recording_setups = recording_setups
        if self.is_shown_anywhere():
            self.refresh()

    def refresh(self) -> None:
        """The characters as the script has them now; the chosen row and its plugins shown again."""
        self.characters_list.show_characters(self._read_character_stats(), self._recording_setups)
        super().refresh()

    def build_folder_plugins(self) -> dict[tuple[str, str], tuple[ReaperPlugin, ...]]:
        """The plugins of every character's and setup's folder in this episode (its own lists, or re-used)."""
        folder_plugins = {}
        for character in self._recording_setups.characters:
            for setup_id in (CHARACTER_FOLDER_SETUP_ID, *(setup.setup_id for setup in character.recording_setups)):
                found_chain = self.chains.find(ChainTarget(character.character_id, setup_id))
                if found_chain.plugins:
                    folder_plugins[(character.character_id, setup_id)] = found_chain.plugins
        return folder_plugins

    def get_chosen_row(self) -> ChosenRow:
        character_name, setup_id = self.characters_list.get_chosen()
        character = self._find_character(character_name)
        if not character_name:
            return ChosenRow(note=self.tr("Choose a character or one of its setups."))
        if character is None:
            note = self.tr("{0} is not a character of the project yet: add it to give it plugins.")
            return ChosenRow(character_name, None, note.format(character_name))
        if setup_id == NORMAL_VOICE_SETUP_ID:
            note = self.tr("The normal voice uses the plugins of {0}'s own row.").format(character.name)
            return ChosenRow(character.name, None, note)
        target = ChainTarget(character.character_id, setup_id if setup_id is not None else CHARACTER_FOLDER_SETUP_ID)
        return ChosenRow(self._get_row_title(character, setup_id), target)

    def _get_row_title(self, character: ProjectCharacter, setup_id: str | None) -> str:
        setup = next((setup for setup in character.recording_setups if setup.setup_id == setup_id), None)
        return f"{character.name} ▸ {setup.name}" if setup is not None else character.name

    def _add_row_actions(self, row_menu: QMenu, row: tuple[str, str | None]) -> None:
        """Right-click a character or setup ▸ Re-use the plugins of ▸ …"""
        character_name, setup_id = row
        character = self._find_character(character_name)
        target = None
        if character is not None and setup_id != NORMAL_VOICE_SETUP_ID:
            target = ChainTarget(
                character.character_id, setup_id if setup_id is not None else CHARACTER_FOLDER_SETUP_ID
            )
        self.add_reuse_actions(row_menu, target, lambda: self.characters_list.choose(character_name, setup_id))

    def _find_character(self, character_name: str) -> ProjectCharacter | None:
        if not character_name:
            return None
        return find_project_character(self._recording_setups.characters, character_name)
