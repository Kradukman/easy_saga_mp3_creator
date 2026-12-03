"""An episode's plugin lists: its own first, else the closest earlier episode's when re-used; copied by hand."""

from easy_saga.core.common.reaper_plugins import PluginKind, ReaperPlugin
from easy_saga.core.episode.montage.plugin_chains import (
    EpisodeChains,
    PluginChain,
    find_plugin_chain,
    list_reusable_chains,
    with_chain,
)

REAEQ = ReaperPlugin(PluginKind.VST, "ReaEQ", "Cockos", "reaeq.vst.dylib", "1919247729")
DELAY = ReaperPlugin(PluginKind.AU, "AUDelay", "Apple", "Apple: AUDelay")
EPISODES = [
    EpisodeChains("e1", "Episode 1", (PluginChain("joe", "", (REAEQ,)),)),
    EpisodeChains("e2", "Episode 2", (PluginChain("joe", "", (DELAY,)), PluginChain("joe", "phone", ()))),
    EpisodeChains("e3", "Episode 3", ()),
]


def test_an_episodes_own_list_comes_first_then_the_closest_earlier_one_when_reused():
    assert find_plugin_chain(EPISODES, "e2", "joe", "", is_reused=True).plugins == (DELAY,)
    found = find_plugin_chain(EPISODES, "e3", "joe", "", is_reused=True)
    assert (found.plugins, found.source_episode_id, found.source_episode_title) == ((DELAY,), "e2", "Episode 2")
    assert find_plugin_chain(EPISODES, "e3", "joe", "", is_reused=False).plugins == ()
    assert find_plugin_chain(EPISODES, "e1", "ann", "", is_reused=True).plugins == ()


def test_an_empty_list_of_its_own_is_not_replaced_by_an_earlier_one():
    assert find_plugin_chain(EPISODES, "e3", "joe", "phone", is_reused=True).plugins == ()  # e2 chose none


def test_the_other_episodes_with_a_list_for_the_row_are_offered_in_order():
    reusable = list_reusable_chains(EPISODES, "e3", "joe", "")
    assert [(episode.episode_id, chain.plugins) for episode, chain in reusable] == [("e1", (REAEQ,)), ("e2", (DELAY,))]
    assert list_reusable_chains(EPISODES, "e3", "joe", "phone") == []  # an empty list is nothing to re-use


def test_a_rows_list_is_replaced_and_the_others_kept():
    chains = with_chain(EPISODES[1].chains, "joe", "", (REAEQ, DELAY))
    assert set(chains) == {PluginChain("joe", "", (REAEQ, DELAY)), PluginChain("joe", "phone", ())}
