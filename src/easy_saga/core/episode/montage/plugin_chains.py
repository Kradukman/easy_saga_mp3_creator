"""The plugin chains of an episode: the effects on each character's folder track and each setup's, in the montage.

Each episode keeps its own chains (`Episode.plugin_chains`), chosen in Edit and Mix ▸ Characters. A row without a chain
of its own in an episode re-uses the closest earlier episode's (project order) when the user lets it ("Re-use the
plugins of earlier episodes", on by default); a chain of its own, even empty, is never replaced. A chain can also be
copied by hand from any other episode that has one for the same row (`list_reusable_chains`).
"""

from collections.abc import Sequence
from dataclasses import dataclass

from easy_saga.core.reaper.reaper_plugins import ReaperPlugin

CHARACTER_FOLDER_SETUP_ID = ""  # the chain of the character's own folder (the normal voice never has one)


@dataclass(frozen=True)
class PluginChain:
    """The plugins of a character's folder (`setup_id` "") or of one of its setups' folders, in chain order."""

    character_id: str
    setup_id: str
    plugins: tuple[ReaperPlugin, ...] = ()


@dataclass(frozen=True)
class EpisodeChains:
    """One episode's chains, with what the user calls it ("Episode 2")."""

    episode_id: str
    episode_title: str
    chains: tuple[PluginChain, ...] = ()


@dataclass(frozen=True)
class FoundChain:
    """The plugins a row uses in an episode, and the episode they come from ("" when they are its own or none)."""

    plugins: tuple[ReaperPlugin, ...] = ()
    source_episode_id: str = ""
    source_episode_title: str = ""


def find_own_chain(chains: Sequence[PluginChain], character_id: str, setup_id: str) -> PluginChain | None:
    """The episode's own chain for this row, or None."""
    return next((chain for chain in chains if (chain.character_id, chain.setup_id) == (character_id, setup_id)), None)


def find_plugin_chain(
    episodes: Sequence[EpisodeChains], episode_id: str, character_id: str, setup_id: str, is_reused: bool
) -> FoundChain:
    """The plugins of a row in an episode: its own chain; else, when `is_reused`, the closest earlier episode's."""
    episode_ids = [episode.episode_id for episode in episodes]
    if episode_id not in episode_ids:
        return FoundChain()
    position = episode_ids.index(episode_id)
    own_chain = find_own_chain(episodes[position].chains, character_id, setup_id)
    if own_chain is not None:
        return FoundChain(own_chain.plugins)
    if not is_reused:
        return FoundChain()
    for earlier_episode in reversed(episodes[:position]):
        earlier_chain = find_own_chain(earlier_episode.chains, character_id, setup_id)
        if earlier_chain is not None:
            return FoundChain(earlier_chain.plugins, earlier_episode.episode_id, earlier_episode.episode_title)
    return FoundChain()


def list_reusable_chains(
    episodes: Sequence[EpisodeChains], episode_id: str, character_id: str, setup_id: str
) -> list[tuple[EpisodeChains, PluginChain]]:
    """The other episodes with a chain of their own for this row (not empty), in project order."""
    reusable_chains = []
    for episode in episodes:
        chain = find_own_chain(episode.chains, character_id, setup_id)
        if episode.episode_id != episode_id and chain is not None and chain.plugins:
            reusable_chains.append((episode, chain))
    return reusable_chains


def with_chain(
    chains: tuple[PluginChain, ...], character_id: str, setup_id: str, plugins: tuple[ReaperPlugin, ...]
) -> tuple[PluginChain, ...]:
    """The chains with this row's replaced (added when new). An empty chain is kept: the row then has no plugins in
    this episode, even when an earlier episode has some."""
    other_chains = tuple(chain for chain in chains if (chain.character_id, chain.setup_id) != (character_id, setup_id))
    return (*other_chains, PluginChain(character_id, setup_id, plugins))
