"""Edit and Mix ▸ Mapping: a Reaper project's tracks and containers with effects, mapped, then imported into the
episode's plugins (Characters, Places). The mapping's rules are tested in `test_plugin_mapping_table.py`."""

from easy_saga.core.episode.montage.plugin_chains import ChainTarget, build_place_target
from easy_saga.core.episode.montage.script_places import ScriptPlace
from easy_saga.core.project.project_model import ProjectCharacter
from easy_saga.core.project.recording_setups import EpisodeRecordingSetups
from easy_saga.ui.episode.montage.montage_section import MAPPING_TAB_INDEX, MontageSection
from easy_saga.ui.episode.montage.montage_tab import MontageInputs
from reaper_fx_fixtures import PLACES_PROJECT_TEXT

OBIWAN = ProjectCharacter("c1", "Obiwan")
TAVERNE = ScriptPlace("taverne", "Taverne", (3,))


def _build_section(qtbot) -> MontageSection:
    montage_section = MontageSection(
        lambda: MontageInputs("Episode 1", (), (), {}, episode_id="e1"),
        read_episode_id=lambda: "e1",
        read_places=lambda: [TAVERNE],
    )
    qtbot.addWidget(montage_section)
    montage_section.set_recording_setups(EpisodeRecordingSetups((OBIWAN,)))
    montage_section.show_tab(MAPPING_TAB_INDEX)
    return montage_section


def test_the_mapped_plugins_become_the_episodes_for_characters_and_places(qtbot, tmp_path):
    project_path = tmp_path / "Episode 8.rpp"
    project_path.write_text(PLACES_PROJECT_TEXT, encoding="utf-8")
    montage_section = _build_section(qtbot)
    mapping_tab = montage_section.mapping_tab
    assert not mapping_tab.import_button.isEnabled()  # no project yet

    mapping_tab.picker.open_reaper_project(project_path)
    assert mapping_tab.picker.file_label.text() == str(project_path)
    assert mapping_tab.import_button.isEnabled()
    with qtbot.waitSignal(montage_section.plugin_chains.changed):
        mapping_tab.import_button.click()

    chains = montage_section.plugin_chains
    assert [plugin.name for plugin in chains.find(build_place_target("taverne")).plugins] == ["ReaEQ"]
    assert [plugin.name for plugin in chains.find(ChainTarget("c1")).plugins] == ["ReaPitch"]
    assert mapping_tab.status_label.text() == "Plugins imported for 2 characters, setups or places."


def test_a_project_without_effects_has_nothing_to_map(qtbot, tmp_path):
    project_path = tmp_path / "plain.rpp"
    project_path.write_text('<REAPER_PROJECT 0.1 "7.0" 0\n  <TRACK\n    NAME "Joe"\n  >\n>\n', encoding="utf-8")
    mapping_tab = _build_section(qtbot).mapping_tab

    mapping_tab.picker.open_reaper_project(project_path)

    assert mapping_tab.mapping_table.tracks_table.rows == []
    assert mapping_tab.status_label.text() == "No track of this project has effects."
    assert not mapping_tab.import_button.isEnabled()
