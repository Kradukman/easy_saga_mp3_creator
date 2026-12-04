"""Edit and Mix ▸ Places: the script's places, and the plugins of the chosen place (the parent's panels and re-use are
tested with the Characters tab, `test_montage_characters_tab.py`; here what a place adds)."""

from PySide6.QtCore import QSettings

from easy_saga.core.episode.montage.plugin_chains import EpisodeChains, PluginChain, build_place_target
from easy_saga.core.episode.montage.script_places import ScriptPlace
from easy_saga.core.reaper.reaper_plugins import PluginKind, ReaperPlugin
from easy_saga.ui.common.reaper.reaper_settings import REAPER_RESOURCE_FOLDER_SETTING
from easy_saga.ui.episode.montage.episode_plugin_chains import EpisodePluginChains
from easy_saga.ui.episode.montage.places_tab import PlacesTab
from reaper_plugins_fixtures import write_resource_folder

REVERB = ReaperPlugin(PluginKind.AU, "AUMatrixReverb", "Apple", "Apple: AUMatrixReverb")
REAEQ = ReaperPlugin(PluginKind.VST, "ReaEQ", "Cockos", "reaeq.vst.dylib", "1919247729")
PLACES = [ScriptPlace("taverne", "Taverne", (3, 40)), ScriptPlace("foret", "Forêt", (12,))]


def _build_tab(qtbot, tmp_path, places=PLACES, chains=()) -> PlacesTab:
    QSettings().setValue(REAPER_RESOURCE_FOLDER_SETTING, str(write_resource_folder(tmp_path / "REAPER")))
    places_tab = PlacesTab(lambda: places, EpisodePluginChains(chains, lambda: "e1"))
    qtbot.addWidget(places_tab)
    places_tab.refresh()
    return places_tab


def _chain_names(places_tab: PlacesTab) -> list[str]:
    return [row[1] for row in places_tab.chain_panel.chain_table.list_shown_rows()]


def test_the_places_are_listed_and_a_place_keeps_its_own_plugins(qtbot, tmp_path):
    places_tab = _build_tab(qtbot, tmp_path, chains=(PluginChain("", "", (REVERB,), "taverne"),))

    assert places_tab.places_table.list_shown_rows() == [["Taverne", "2"], ["Forêt", "1"]]
    assert not places_tab.chain_panel.chain_table.isEnabled()  # no place chosen yet
    places_tab.places_table.choose_row_by_key("taverne")
    assert places_tab.chain_panel.title_label.text() == "Plugins of Taverne"
    assert _chain_names(places_tab) == ["AUMatrixReverb"]

    places_tab.places_table.choose_row_by_key("foret")
    places_tab.chain_panel.add_plugin(REAEQ)

    assert PluginChain("", "", (REAEQ,), "foret") in places_tab.chains.chains


def test_a_place_reuses_the_plugins_it_had_in_an_earlier_episode_by_its_name(qtbot, tmp_path):
    places_tab = _build_tab(qtbot, tmp_path)
    earlier = EpisodeChains("e0", "Episode 0", (PluginChain("", "", (REVERB,), "taverne"),))
    places_tab.chains.read_episodes_chains = lambda: [earlier, EpisodeChains("e1", "Episode 1", ())]

    places_tab.places_table.choose_row_by_key("taverne")

    assert _chain_names(places_tab) == ["AUMatrixReverb"]
    assert "Re-used from Episode 0" in places_tab.chain_panel.note_label.text()


def test_plugins_imported_for_a_place_are_shown_at_once(qtbot, tmp_path):
    places_tab = _build_tab(qtbot, tmp_path)
    places_tab.places_table.choose_row_by_key("foret")

    places_tab.chains.import_chains({build_place_target("foret"): (REAEQ,)})  # Mapping's Import

    assert _chain_names(places_tab) == ["ReaEQ"]


def test_a_script_without_places_says_how_to_add_one(qtbot, tmp_path):
    places_tab = _build_tab(qtbot, tmp_path, places=[])

    assert not places_tab.empty_label.isHidden()
    assert "Place and ambience" in places_tab.empty_label.text()
