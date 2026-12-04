"""Edit and Mix ▸ Characters: the plugins of each character and of each of its recording setups, in this episode.

Three panels: on the left the episode's characters with their setups (`ui/common/character_setup_list.py`, as in
Script ▸ Characters); on the right "Plugins of <character>" (`plugin_chain_panel.py`), the chosen row's chain; at the
bottom "Plugins" (`plugin_catalog_panel.py`), the plugins Reaper found, dragged onto the chain. A character's plugins
go on its folder track, a setup's on its setup folder, when Before generates the montage with "Set plugins on
character folder track".

Each episode keeps its own lists (`plugin_chains`, saved with the episode: `plugin_chains_changed`). A row without a
list of its own re-uses the closest earlier episode's when Settings ▸ General ▸ Edit and Mix lets it (the chain panel
says so; a change makes it this episode's own); right-click a row ▸ "Re-use the plugins of" copies another episode's
list (`core/episode/montage/plugin_chains.py`; `read_episodes_chains` gives every episode's lists, in project order).
The normal voice row has none of its own (the character's row holds them), nor a speaker that is not one of the
project's characters.
"""

from collections.abc import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QMenu, QSplitter, QVBoxLayout

from easy_saga.core.reaper.reaper_plugins import ReaperPlugin
from easy_saga.core.reaper.reaper_presets import list_presets
from easy_saga.core.episode.montage.plugin_chains import (
    CHARACTER_FOLDER_SETUP_ID,
    EpisodeChains,
    FoundChain,
    PluginChain,
    find_plugin_chain,
    list_reusable_chains,
    with_chain,
)
from easy_saga.core.episode.montage.reaper_fx_reading import TrackMatch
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
from easy_saga.ui.common.reaper.reaper_settings import read_reaper_resource_folder
from easy_saga.ui.episode.montage.plugin_catalog_panel import PluginCatalogPanel
from easy_saga.ui.episode.montage.plugin_chain_panel import PluginChainPanel

_DEFAULT_TOP_SIZES = [350, 650]  # the characters list beside the chosen row's plugins
_DEFAULT_SIZES = [450, 350]  # those above the Plugins panel


def _list_preset_names(plugin: ReaperPlugin) -> list[str]:
    """The presets Reaper saved for the plugin, in its resource folder."""
    return [preset.name for preset in list_presets(read_reaper_resource_folder(), plugin)]


class MontageCharactersTab(DockableArea):
    """The characters and their setups, the chosen row's plugins, and the plugins to drag onto it."""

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
        self.characters_list = CharacterSetupList(add_row_actions=self._add_reuse_actions)
        self.characters_list.chosen_changed.connect(self._show_chosen_plugins)
        self.chain_panel = PluginChainPanel()
        self.chain_panel.list_preset_names = _list_preset_names
        self.chain_panel.plugins_changed.connect(self._on_plugins_changed)
        self.catalog_panel = PluginCatalogPanel()
        self.catalog_panel.plugin_activated.connect(self.chain_panel.add_plugin)
        self.list_area = DockableArea("montage.characters.list", content=self.characters_list)
        self.chain_area = DockableArea("montage.characters.chain", content=self.chain_panel)
        self.catalog_area = DockableArea("montage.characters.plugins", content=self.catalog_panel)
        self._lay_out()
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def _lay_out(self) -> None:
        """The list beside the chosen row's plugins, above the Plugins panel; the sizes are remembered."""
        top_splitter = QSplitter(Qt.Orientation.Horizontal)
        top_splitter.addWidget(self.list_area.home)
        top_splitter.addWidget(self.chain_area.home)
        remember_splitter_sizes(top_splitter, "montage/characters_top_splitter_state", _DEFAULT_TOP_SIZES)
        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.addWidget(top_splitter)
        splitter.addWidget(self.catalog_area.home)
        remember_splitter_sizes(splitter, "montage/characters_splitter_state", _DEFAULT_SIZES)
        tab_layout = QVBoxLayout(self.area_body)
        apply_page_margins(tab_layout)
        tab_layout.addWidget(splitter)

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
            self.chain_panel.set_target("", None, self.tr("Choose a character or one of its setups."))
        elif character is None:
            note = self.tr("{0} is not a character of the project yet: add it to give it plugins.").format(
                character_name
            )
            self.chain_panel.set_target(character_name, None, note)
        elif setup_id == NORMAL_VOICE_SETUP_ID:
            note = self.tr("The normal voice uses the plugins of {0}'s own row.").format(character.name)
            self.chain_panel.set_target(character.name, None, note)
        else:
            row_setup_id = setup_id if setup_id is not None else CHARACTER_FOLDER_SETUP_ID
            found_chain = self.find_chain(character.character_id, row_setup_id)
            self.chain_panel.set_target(
                self._get_row_title(character, setup_id), found_chain.plugins, self._describe_source(found_chain)
            )

    def _get_row_title(self, character: ProjectCharacter, setup_id: str | None) -> str:
        setup = next((setup for setup in character.recording_setups if setup.setup_id == setup_id), None)
        return f"{character.name} ▸ {setup.name}" if setup is not None else character.name

    def _describe_source(self, found_chain: FoundChain) -> str:
        if not found_chain.source_episode_id:
            return ""
        return self.tr("Re-used from {0} (earlier episode); a change makes it this episode's own.").format(
            found_chain.source_episode_title
        )

    def _add_reuse_actions(self, row_menu: QMenu, row: tuple[str, str | None]) -> None:
        """Right-click ▸ Re-use the plugins of ▸ one entry per other episode with a list for this row."""
        character_name, setup_id = row
        character = self._find_character(character_name)
        reuse_menu = row_menu.addMenu(self.tr("Re-use the plugins of"))
        if character is None or setup_id == NORMAL_VOICE_SETUP_ID:
            reuse_menu.setEnabled(False)
            return
        row_setup_id = setup_id if setup_id is not None else CHARACTER_FOLDER_SETUP_ID
        reusable_chains = list_reusable_chains(
            self.read_episodes_chains(), self._read_episode_id(), character.character_id, row_setup_id
        )
        for episode, chain in reusable_chains:
            plugin_names = ", ".join(plugin.name for plugin in chain.plugins)
            reuse_action = reuse_menu.addAction(f"{episode.episode_title} — {plugin_names}")
            reuse_action.triggered.connect(lambda _checked=False, plugins=chain.plugins: self._copy_chain(row, plugins))
        reuse_menu.setEnabled(bool(reusable_chains))

    def _copy_chain(self, row: tuple[str, str | None], plugins: tuple[ReaperPlugin, ...]) -> None:
        """Another episode's list (presets included) becomes this episode's own for the row, and is shown."""
        character_name, setup_id = row
        character = self._find_character(character_name)
        row_setup_id = setup_id if setup_id is not None else CHARACTER_FOLDER_SETUP_ID
        self.plugin_chains = with_chain(self.plugin_chains, character.character_id, row_setup_id, plugins)
        self.plugin_chains_changed.emit()
        self.characters_list.choose(character_name, setup_id)
        self._show_chosen_plugins(character_name, setup_id)

    def _on_plugins_changed(self, plugins: tuple[ReaperPlugin, ...]) -> None:
        character_name, setup_id = self.characters_list.get_chosen()
        character = self._find_character(character_name)
        if character is not None:
            row_setup_id = setup_id if setup_id is not None else CHARACTER_FOLDER_SETUP_ID
            self.plugin_chains = with_chain(self.plugin_chains, character.character_id, row_setup_id, plugins)
            self.plugin_chains_changed.emit()
            if self.chain_panel.note_label.text():  # it was re-used: now this episode's own, the note goes
                self._show_chosen_plugins(character_name, setup_id)

    def import_chains(self, chains: dict[tuple[str, str], tuple[ReaperPlugin, ...]]) -> None:
        """Plugins imported from a Reaper project (Ongoing): each becomes this episode's list for its row."""
        for (character_id, setup_id), plugins in chains.items():
            self.plugin_chains = with_chain(self.plugin_chains, character_id, setup_id, plugins)
        self.plugin_chains_changed.emit()
        self._show_chosen_plugins(*self.characters_list.get_chosen())

    def describe_plugins(self, match: TrackMatch) -> str:
        """A row's plugins in this episode now ("ReaEQ, ReaComp"; "" without any)."""
        return ", ".join(plugin.name for plugin in self.find_chain(match.character_id, match.setup_id).plugins)

    def find_chain(self, character_id: str, setup_id: str) -> FoundChain:
        """The row's plugins in this episode: its own list, or (when the setting lets it) an earlier episode's."""
        return find_plugin_chain(
            self.read_episodes_chains(), self._read_episode_id(), character_id, setup_id, read_is_plugins_reused()
        )

    def _find_character(self, character_name: str) -> ProjectCharacter | None:
        if not character_name:
            return None
        return find_project_character(self._recording_setups.characters, character_name)
