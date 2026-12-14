"""Edit and Mix ▸ Characters: the shared characters list, and the plugins of the chosen character or setup."""

from PySide6.QtCore import QSettings

from easy_saga.core.episode.montage.plugin_chains import ChainTarget, EpisodeChains, PluginChain
from easy_saga.core.episode.script.script_overview import CharacterStats
from easy_saga.core.project.project_model import ProjectCharacter, RecordingSetup
from easy_saga.core.project.recording_setups import EpisodeRecordingSetups
from easy_saga.core.reaper.reaper_plugins import PluginKind, ReaperPlugin
from easy_saga.ui.common.montage_settings import MONTAGE_REUSE_PLUGINS_SETTING
from easy_saga.ui.common.reaper.reaper_settings import REAPER_RESOURCE_FOLDER_SETTING
from easy_saga.ui.episode.montage.episode_plugin_chains import EpisodePluginChains
from easy_saga.ui.episode.montage.montage_characters_tab import MontageCharactersTab
from main_window_fixtures import _build_window, _import_two_episodes
from reaper_plugins_fixtures import write_resource_folder

REAEQ = ReaperPlugin(PluginKind.VST, "ReaEQ", "Cockos", "reaeq.vst.dylib", "1919247729")
DELAY = ReaperPlugin(PluginKind.AU, "AUDelay", "Apple", "Apple: AUDelay")
JOE = ProjectCharacter("c1", "Joe", recording_setups=(RecordingSetup("s1", "Phone", ("phone",)),))
CHAINS = (PluginChain("c1", "", (REAEQ,)), PluginChain("c1", "s1", (DELAY,)))
STATS = [CharacterStats("Joe", 5, 20, "SCENE 1"), CharacterStats("Ann", 2, 10, "SCENE 1")]


def _build_tab(qtbot, tmp_path) -> MontageCharactersTab:
    QSettings().setValue(REAPER_RESOURCE_FOLDER_SETTING, str(write_resource_folder(tmp_path / "REAPER")))
    characters_tab = MontageCharactersTab(lambda: STATS, EpisodePluginChains(CHAINS, lambda: "e1"))
    qtbot.addWidget(characters_tab)
    characters_tab.set_recording_setups(EpisodeRecordingSetups((JOE,)))
    characters_tab.refresh()
    characters_tab.catalog_panel.load_catalog()
    return characters_tab


def _chain_names(characters_tab: MontageCharactersTab) -> list[str]:
    return [row[1] for row in characters_tab.chain_panel.chain_table.list_shown_rows()]  # after the ✕ column


def test_a_character_and_a_setup_show_their_own_plugins(qtbot, tmp_path):
    characters_tab = _build_tab(qtbot, tmp_path)

    characters_tab.characters_list.choose("Joe")
    assert _chain_names(characters_tab) == ["ReaEQ"]
    assert characters_tab.chain_panel.title_label.text() == "Plugins of Joe"
    characters_tab.characters_list.choose("Joe", "s1")
    assert _chain_names(characters_tab) == ["AUDelay"]
    assert characters_tab.chain_panel.title_label.text() == "Plugins of Joe ▸ Phone"


def test_a_change_is_kept_as_this_episodes_list_for_the_row(qtbot, tmp_path):
    characters_tab = _build_tab(qtbot, tmp_path)
    changes = []
    characters_tab.chains.changed.connect(lambda: changes.append(characters_tab.chains.chains))
    catalog = characters_tab.catalog_panel

    characters_tab.characters_list.choose("Joe", "s1")
    catalog.plugins_table.row_activated.emit(next(plugin for plugin in catalog.plugins_table.rows if plugin == REAEQ))
    characters_tab.characters_list.choose("Joe")
    characters_tab.chain_panel.chain_table.choose_row_by_key(0)
    characters_tab.chain_panel.remove_chosen()

    assert len(changes) == 2
    assert set(characters_tab.chains.chains) == {PluginChain("c1", "s1", (DELAY, REAEQ)), PluginChain("c1", "", ())}


def test_the_normal_voice_and_a_speaker_not_in_the_project_hold_no_plugins(qtbot, tmp_path):
    characters_tab = _build_tab(qtbot, tmp_path)
    chain_panel = characters_tab.chain_panel

    characters_tab.characters_list.choose("Joe", "")
    assert not chain_panel.chain_table.isEnabled() and "normal voice" in chain_panel.note_label.text()
    characters_tab.characters_list.choose("Ann")
    assert not chain_panel.chain_table.isEnabled()
    assert "not a character of the project" in chain_panel.note_label.text()


def test_three_panels_the_list_beside_the_characters_plugins_above_the_plugins(qtbot, tmp_path):
    characters_tab = _build_tab(qtbot, tmp_path)
    characters_tab.resize(1000, 700)
    characters_tab.show()

    def top_left(area):
        return area.mapTo(characters_tab, area.rect().topLeft())

    list_corner = top_left(characters_tab.list_area)
    assert top_left(characters_tab.chain_area).x() > list_corner.x()  # on the right of the list
    assert top_left(characters_tab.chain_area).y() == list_corner.y()
    assert top_left(characters_tab.catalog_area).y() > list_corner.y()  # below both


def test_another_episodes_list_is_reused_from_the_rows_menu(qtbot, tmp_path):
    characters_tab = _build_tab(qtbot, tmp_path)
    earlier = EpisodeChains("e0", "Episode 0", (PluginChain("c1", "s1", (REAEQ, DELAY)),))
    characters_tab.chains.read_episodes_chains = lambda: [
        earlier,
        EpisodeChains("e1", "Episode 1", characters_tab.chains.chains),
    ]
    row_menu = characters_tab.characters_list.behavior.build_row_menu(("Joe", "s1"))
    (reuse_menu,) = [action.menu() for action in row_menu.actions() if action.text() == "Re-use the plugins of"]

    (reuse_action,) = reuse_menu.actions()
    assert reuse_action.text() == "Episode 0 — ReaEQ, AUDelay"
    reuse_action.trigger()

    assert PluginChain("c1", "s1", (REAEQ, DELAY)) in characters_tab.chains.chains
    assert _chain_names(characters_tab) == ["ReaEQ", "AUDelay"]
    no_list_menu = characters_tab.characters_list.behavior.build_row_menu(("Ann", None))
    assert not [action for action in no_list_menu.actions() if action.text() == "Re-use the plugins of"][0].isEnabled()


def test_a_list_chosen_in_an_episode_is_saved_with_it_and_reused_by_the_next_one(qtbot, tmp_path):
    window = _build_window(qtbot)
    _import_two_episodes(qtbot, window, tmp_path)
    first_chains = window.episode_pages.get_episode_page(0).montage_section.plugin_chains
    second_chains = window.episode_pages.get_episode_page(1).montage_section.plugin_chains
    second_page = window.episode_pages.get_episode_page(1)

    first_chains.set_plugins(ChainTarget("c-any"), (REAEQ,))

    assert window.episode_pages.get_episode_page(0).get_episode().plugin_chains == (PluginChain("c-any", "", (REAEQ,)),)
    assert second_chains.find(ChainTarget("c-any")).plugins == (REAEQ,)  # re-used: the setting is on at first
    assert (
        second_chains.find(ChainTarget("c-any")).source_episode_id
        == window.episode_pages.get_script_tab(0).get_episode().episode_id
    )
    QSettings().setValue(MONTAGE_REUSE_PLUGINS_SETTING, False)
    assert second_chains.find(ChainTarget("c-any")).plugins == ()
    assert second_page.get_episode().plugin_chains == ()  # nothing copied: found when needed
