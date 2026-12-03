"""Montage ▸ Characters: the shared characters list, and the plugins of the chosen character or setup."""

from PySide6.QtCore import QSettings

from easy_saga.core.common.reaper_plugins import PluginKind, ReaperPlugin
from easy_saga.core.episode.montage.plugin_chains import PluginChain, with_chain
from easy_saga.core.episode.script.script_overview import CharacterStats
from easy_saga.core.project.project_model import ProjectCharacter, RecordingSetup
from easy_saga.core.project.recording_setups import EpisodeRecordingSetups
from easy_saga.ui.common.montage_settings import MONTAGE_REUSE_PLUGINS_SETTING
from easy_saga.ui.episode.montage.montage_characters_tab import MontageCharactersTab
from easy_saga.ui.episode.montage.plugin_picker import REAPER_RESOURCE_FOLDER_SETTING
from main_window_fixtures import _build_window, _import_two_episodes
from reaper_plugins_fixtures import write_resource_folder

REAEQ = ReaperPlugin(PluginKind.VST, "ReaEQ", "Cockos", "reaeq.vst.dylib", "1919247729")
DELAY = ReaperPlugin(PluginKind.AU, "AUDelay", "Apple", "Apple: AUDelay")
JOE = ProjectCharacter("c1", "Joe", recording_setups=(RecordingSetup("s1", "Phone", ("phone",)),))
CHAINS = (PluginChain("c1", "", (REAEQ,)), PluginChain("c1", "s1", (DELAY,)))
STATS = [CharacterStats("Joe", 5, 20, "SCENE 1"), CharacterStats("Ann", 2, 10, "SCENE 1")]


def _build_tab(qtbot, tmp_path) -> MontageCharactersTab:
    QSettings().setValue(REAPER_RESOURCE_FOLDER_SETTING, str(write_resource_folder(tmp_path / "REAPER")))
    characters_tab = MontageCharactersTab(lambda: STATS, CHAINS, lambda: "e1")
    qtbot.addWidget(characters_tab)
    characters_tab.set_recording_setups(EpisodeRecordingSetups((JOE,)))
    characters_tab.refresh()
    characters_tab.plugin_picker.load_catalog()
    return characters_tab


def _chain_names(characters_tab: MontageCharactersTab) -> list[str]:
    return [row[0] for row in characters_tab.plugin_picker.chain_table.list_shown_rows()]


def test_a_character_and_a_setup_show_their_own_plugins(qtbot, tmp_path):
    characters_tab = _build_tab(qtbot, tmp_path)

    characters_tab.characters_list.choose("Joe")
    assert _chain_names(characters_tab) == ["ReaEQ"]
    assert characters_tab.plugin_picker.chain_title_label.text() == "Plugins of Joe"
    characters_tab.characters_list.choose("Joe", "s1")
    assert _chain_names(characters_tab) == ["AUDelay"]
    assert characters_tab.plugin_picker.chain_title_label.text() == "Plugins of Joe ▸ Phone"


def test_a_change_is_kept_as_this_episodes_list_for_the_row(qtbot, tmp_path):
    characters_tab = _build_tab(qtbot, tmp_path)
    changes = []
    characters_tab.plugin_chains_changed.connect(lambda: changes.append(characters_tab.plugin_chains))
    picker = characters_tab.plugin_picker

    characters_tab.characters_list.choose("Joe", "s1")
    picker.plugins_table.row_activated.emit(next(plugin for plugin in picker.plugins_table.rows if plugin == REAEQ))
    characters_tab.characters_list.choose("Joe")
    picker.chain_table.choose_row_by_key(0)
    picker.remove_button.click()

    assert len(changes) == 2
    assert set(characters_tab.plugin_chains) == {PluginChain("c1", "s1", (DELAY, REAEQ)), PluginChain("c1", "", ())}


def test_the_normal_voice_and_a_speaker_not_in_the_project_hold_no_plugins(qtbot, tmp_path):
    characters_tab = _build_tab(qtbot, tmp_path)
    picker = characters_tab.plugin_picker

    characters_tab.characters_list.choose("Joe", "")
    assert not picker.add_button.isEnabled() and "normal voice" in picker.target_hint_label.text()
    characters_tab.characters_list.choose("Ann")
    assert not picker.add_button.isEnabled() and "not a character of the project" in picker.target_hint_label.text()


def test_a_list_chosen_in_an_episode_is_saved_with_it_and_reused_by_the_next_one(qtbot, tmp_path):
    window = _build_window(qtbot)
    _import_two_episodes(qtbot, window, tmp_path)
    first_tab = window.episode_pages.get_episode_page(0).montage_section.characters_tab
    second_tab = window.episode_pages.get_episode_page(1).montage_section.characters_tab
    second_page = window.episode_pages.get_episode_page(1)

    first_tab.plugin_chains = with_chain(first_tab.plugin_chains, "c-any", "", (REAEQ,))
    first_tab.plugin_chains_changed.emit()

    assert window.episode_pages.get_episode_page(0).get_episode().plugin_chains == (PluginChain("c-any", "", (REAEQ,)),)
    assert second_tab.find_chain("c-any", "").plugins == (REAEQ,)  # re-used: the setting is on at first
    assert (
        second_tab.find_chain("c-any", "").source_episode_id
        == window.episode_pages.get_script_tab(0).get_episode().episode_id
    )
    QSettings().setValue(MONTAGE_REUSE_PLUGINS_SETTING, False)
    assert second_tab.find_chain("c-any", "").plugins == ()
    assert second_page.get_episode().plugin_chains == ()  # nothing copied: found when needed
