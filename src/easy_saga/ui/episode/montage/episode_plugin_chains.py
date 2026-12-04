"""The plugin chains of one episode, shared by Edit and Mix ▸ Characters, Places and Mapping.

One owner for the episode's chains (`Episode.plugin_chains`: characters', setups' and places' rows,
`core/episode/montage/plugin_chains.py`), so the tabs never overwrite each other's: each asks it for a row's plugins
(its own, or an earlier episode's when Settings ▸ General ▸ Edit and Mix lets it) and gives it the user's changes;
`changed` says the episode is to save. `read_episodes_chains` gives every episode's chains in project order (the episode
pages set it, for the re-use across episodes); alone, this episode's.
"""

from collections.abc import Callable, Mapping

from PySide6.QtCore import QObject, Signal

from easy_saga.core.episode.montage.plugin_chains import (
    ChainTarget,
    EpisodeChains,
    FoundChain,
    PluginChain,
    find_plugin_chain,
    list_reusable_chains,
    with_chain,
)
from easy_saga.core.reaper.reaper_plugins import ReaperPlugin
from easy_saga.ui.common.montage_settings import read_is_plugins_reused


class EpisodePluginChains(QObject):
    """This episode's chains: found, changed, imported and described by row."""

    changed = Signal()  # this episode's chains changed: the episode is to save

    def __init__(self, chains: tuple[PluginChain, ...] = (), read_episode_id: Callable[[], str] = str) -> None:
        super().__init__()
        self.chains = chains
        self.read_episode_id = read_episode_id
        self.read_episodes_chains: Callable[[], list[EpisodeChains]] = lambda: [
            EpisodeChains(self.read_episode_id(), "", self.chains)
        ]

    def find(self, target: ChainTarget) -> FoundChain:
        """The row's plugins in this episode: its own list, or (when the setting lets it) an earlier episode's."""
        return find_plugin_chain(self.read_episodes_chains(), self.read_episode_id(), target, read_is_plugins_reused())

    def set_plugins(self, target: ChainTarget, plugins: tuple[ReaperPlugin, ...]) -> None:
        """The row's list becomes this episode's own (even empty)."""
        self.chains = with_chain(self.chains, target, plugins)
        self.changed.emit()

    def import_chains(self, chains: Mapping[ChainTarget, tuple[ReaperPlugin, ...]]) -> None:
        """Plugins imported from a Reaper project (Mapping): each becomes this episode's list for its row."""
        for target, plugins in chains.items():
            self.chains = with_chain(self.chains, target, plugins)
        self.changed.emit()

    def list_reusable(self, target: ChainTarget) -> list[tuple[EpisodeChains, PluginChain]]:
        """The other episodes with a list of their own for this row (right-click ▸ Re-use the plugins of)."""
        return list_reusable_chains(self.read_episodes_chains(), self.read_episode_id(), target)

    def describe(self, target: ChainTarget) -> str:
        """A row's plugins in this episode now ("ReaEQ, ReaComp"; "" without any)."""
        return ", ".join(plugin.name for plugin in self.find(target).plugins)
