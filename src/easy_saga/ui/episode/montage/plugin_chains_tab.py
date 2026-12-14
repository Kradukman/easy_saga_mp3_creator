"""The parent of Edit and Mix ▸ Characters and Places: a list of rows, the chosen row's plugins, the plugins to add.

Three panels: on the left the rows the child lists (characters and their setups, or places); on the right "Plugins of
<row>" (`plugin_chain_panel.py`), the chosen row's chain; at the bottom "Plugins" (`plugin_catalog_panel.py`), the
plugins Reaper found, dragged onto the chain. The chains are the episode's (`episode_plugin_chains.py`, shared by the
tabs): a row without a list of its own re-uses the closest earlier episode's when the setting lets it (the chain panel
says so; a change makes it this episode's own); right-click a row ▸ "Re-use the plugins of" copies another episode's
list.

A child gives its list widget and its area keys, says which row is chosen (`get_chosen_row`: a title, the row's
`ChainTarget` or None, a note), fills its list (`refresh`) and adds the re-use menu to a row's right-click menu
(`add_reuse_actions`, with how to choose that row).
"""

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QMenu, QSplitter, QVBoxLayout, QWidget

from easy_saga.core.episode.montage.plugin_chains import ChainTarget, FoundChain
from easy_saga.core.reaper.au_factory_presets import list_au_factory_presets
from easy_saga.core.reaper.reaper_plugins import ReaperPlugin
from easy_saga.core.reaper.reaper_presets import ReaperPreset, list_presets
from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.ui.common.reaper.reaper_settings import read_reaper_resource_folder
from easy_saga.ui.common.remembered_splitter import remember_splitter_sizes
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.spacing import apply_page_margins
from easy_saga.ui.episode.montage.episode_plugin_chains import EpisodePluginChains
from easy_saga.ui.episode.montage.plugin_catalog_panel import PluginCatalogPanel
from easy_saga.ui.episode.montage.plugin_chain_panel import PluginChainPanel

_DEFAULT_TOP_SIZES = [350, 650]  # the list beside the chosen row's plugins
_DEFAULT_SIZES = [450, 350]  # those above the Plugins panel


@dataclass(frozen=True)
class ChosenRow:
    """The row chosen in the list: its title, what its plugins are for (None: it can have none), a note."""

    title: str = ""
    target: ChainTarget | None = None
    note: str = ""


def _list_presets(plugin: ReaperPlugin) -> list[ReaperPreset]:
    """The plugin's presets: the user's saved in Reaper's resource folder, then the factory ones."""
    return list_presets(read_reaper_resource_folder(), plugin, list_au_factory_presets)


class PluginChainsTab(DockableArea):
    """The rows of a child, the chosen row's plugins, and the plugins to drag onto it."""

    def __init__(self, area_key: str, chains: EpisodePluginChains, row_list: QWidget) -> None:
        super().__init__(area_key, has_title_bar=False)
        self.chains = chains
        self._is_panel_change = False  # the chains change because the user edited the panel's list
        self.chain_panel = PluginChainPanel()
        self.chain_panel.list_presets = _list_presets
        self.chain_panel.plugins_changed.connect(self._on_plugins_changed)
        self.catalog_panel = PluginCatalogPanel()
        self.catalog_panel.plugin_activated.connect(self.chain_panel.add_plugin)
        self.list_area = DockableArea(f"{area_key}.list", content=row_list)
        self.chain_area = DockableArea(f"{area_key}.chain", content=self.chain_panel)
        self.catalog_area = DockableArea(f"{area_key}.plugins", content=self.catalog_panel)
        self._lay_out(area_key.replace(".", "/"))
        chains.changed.connect(self._on_chains_changed)
        follow_changes(self, on_language_change=self.show_chosen_plugins)

    def get_chosen_row(self) -> ChosenRow:
        """The row chosen in the child's list (the child gives it)."""
        return ChosenRow(note=self.tr("Choose a row."))

    def refresh(self) -> None:
        """The rows as the script has them now (the child fills its list), then the chosen row's plugins."""
        self.show_chosen_plugins()

    def show_chosen_plugins(self) -> None:
        """Show the chain of the chosen row, with where it comes from."""
        chosen_row = self.get_chosen_row()
        if chosen_row.target is None:
            self.chain_panel.set_target(chosen_row.title, None, chosen_row.note)
            return
        found_chain = self.chains.find(chosen_row.target)
        self.chain_panel.set_target(chosen_row.title, found_chain.plugins, self._describe_source(found_chain))

    def add_reuse_actions(
        self, row_menu: QMenu, target: ChainTarget | None, choose_row: Callable[[], None] = lambda: None
    ) -> None:
        """Right-click ▸ Re-use the plugins of ▸ one entry per other episode with a list for this row; `choose_row`
        chooses the row in the list, so the copied list is shown."""
        reuse_menu = row_menu.addMenu(self.tr("Re-use the plugins of"))
        reusable_chains = self.chains.list_reusable(target) if target is not None else []
        for episode, chain in reusable_chains:
            plugin_names = ", ".join(plugin.name for plugin in chain.plugins)
            reuse_action = reuse_menu.addAction(f"{episode.episode_title} — {plugin_names}")
            reuse_action.triggered.connect(
                lambda _checked=False, plugins=chain.plugins: self._copy_chain(target, plugins, choose_row)
            )
        reuse_menu.setEnabled(bool(reusable_chains))

    def showEvent(self, event: QShowEvent) -> None:
        """The script may have changed while the tab was hidden."""
        super().showEvent(event)
        self.refresh()

    def _lay_out(self, settings_prefix: str) -> None:
        """The list beside the chosen row's plugins, above the Plugins panel; the sizes are remembered."""
        top_splitter = QSplitter(Qt.Orientation.Horizontal)
        top_splitter.addWidget(self.list_area.home)
        top_splitter.addWidget(self.chain_area.home)
        remember_splitter_sizes(top_splitter, f"{settings_prefix}_top_splitter_state", _DEFAULT_TOP_SIZES)
        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.addWidget(top_splitter)
        splitter.addWidget(self.catalog_area.home)
        remember_splitter_sizes(splitter, f"{settings_prefix}_splitter_state", _DEFAULT_SIZES)
        tab_layout = QVBoxLayout(self.area_body)
        apply_page_margins(tab_layout)
        tab_layout.addWidget(splitter)

    def _describe_source(self, found_chain: FoundChain) -> str:
        if not found_chain.source_episode_id:
            return ""
        return self.tr("Re-used from {0} (earlier episode); a change makes it this episode's own.").format(
            found_chain.source_episode_title
        )

    def _copy_chain(
        self, target: ChainTarget, plugins: tuple[ReaperPlugin, ...], choose_row: Callable[[], None]
    ) -> None:
        """Another episode's list (presets included) becomes this episode's own for the row, and is shown."""
        choose_row()
        self.chains.set_plugins(target, plugins)

    def _on_plugins_changed(self, plugins: tuple[ReaperPlugin, ...]) -> None:
        """The user changed the chosen row's list: it becomes this episode's own (a re-use note goes)."""
        target = self.get_chosen_row().target
        if target is not None:
            self._is_panel_change = True
            self.chains.set_plugins(target, plugins)
            self._is_panel_change = False

    def _on_chains_changed(self) -> None:
        """Changed elsewhere (copied, imported, another tab): the chosen row's plugins shown again. Changed in the
        panel: it shows them already (only a re-use note goes: the list is now this episode's own)."""
        if not self._is_panel_change or self.chain_panel.note_label.text():
            self.show_chosen_plugins()
