"""Edit and Mix ▸ Mapping's table: each track or container with effects mapped to a character, setup or place
(proposed, changeable)."""

from easy_saga.core.episode.montage.plugin_chains import ChainTarget, build_place_target
from easy_saga.core.episode.montage.reaper_fx_reading import list_tracks_with_plugins
from easy_saga.core.episode.montage.script_places import ScriptPlace
from easy_saga.core.project.project_model import ProjectCharacter, RecordingSetup
from easy_saga.core.reaper.reaper_project_reading import read_reaper_project
from easy_saga.ui.episode.montage.plugin_mapping_table import PluginMappingTable
from reaper_fx_fixtures import PLACES_PROJECT_TEXT, PROJECT_TEXT

OBIWAN = ProjectCharacter("c1", "Obiwan", recording_setups=(RecordingSetup("s1", "Phone", ("phone",)),))
LUKE = ProjectCharacter("c2", "Luke", recording_setups=(RecordingSetup("s2", "Phone"),))
TAVERNE = ScriptPlace("taverne", "Taverne", (3,))


def _build_table(qtbot, project_text=PROJECT_TEXT) -> PluginMappingTable:
    tracks = list_tracks_with_plugins(read_reaper_project(project_text), (OBIWAN, LUKE), (TAVERNE,))
    table = PluginMappingTable(lambda target: "ReaComp")
    qtbot.addWidget(table)
    table.show_tracks(tracks, (OBIWAN, LUKE), (TAVERNE,))
    return table


def _shown(table: PluginMappingTable) -> list[list[str]]:
    return table.tracks_table.list_shown_rows()


def test_each_track_with_plugins_is_listed_with_what_its_name_proposes(qtbot):
    table = _build_table(qtbot)

    assert [(row[0].strip(), row[2]) for row in _shown(table)] == [
        ("Obiwan", "Obiwan"),
        ("Phone", "Obiwan ▸ Phone"),
        ("Luke Phone", "Luke ▸ Phone"),
        ("Ambiance", "(not imported)"),
    ]
    assert _shown(table)[0][1].startswith("ReaEQ (stock - Move to the Back), ReaPitch, AUDelay")
    assert _shown(table)[0][1].endswith("1 of another kind, not imported")
    assert _shown(table)[0][3] == "ReaComp"  # what the row has in the episode now
    assert table.tracks_table.get_source_item(0, 2).font().italic()  # proposed, not chosen
    assert set(table.get_chains()) == {ChainTarget("c1"), ChainTarget("c1", "s1"), ChainTarget("c2", "s2")}


def test_a_container_named_after_a_place_maps_to_it(qtbot):
    table = _build_table(qtbot, PLACES_PROJECT_TEXT)

    assert [(row[0].strip(), row[2]) for row in _shown(table)][0] == ("Taverne", "Taverne (place)")
    assert [plugin.name for plugin in table.get_chains()[build_place_target("taverne")]] == ["ReaEQ"]


def test_a_mapping_is_changed_from_the_list_and_not_imported_leaves_a_row_out(qtbot):
    table = _build_table(qtbot)
    target_column = table.tracks_table.columns[2]
    ambiance_row = table.tracks_table.rows[3]
    choices = target_column.choices.list_choices(ambiance_row)

    assert [choice.text for choice in choices] == [
        "(not imported)",
        "Obiwan",
        "Obiwan ▸ Phone",
        "Luke",
        "Luke ▸ Phone",
        "Taverne (place)",
    ]
    target_column.choices.choose(ambiance_row, build_place_target("taverne"))
    target_column.choices.choose(table.tracks_table.rows[2], None)

    assert set(table.get_chains()) == {ChainTarget("c1"), ChainTarget("c1", "s1"), build_place_target("taverne")}
    assert not table.tracks_table.get_source_item(3, 2).font().italic()  # chosen by the user


def test_two_rows_on_one_target_the_first_is_used_and_said(qtbot):
    table = _build_table(qtbot)
    obiwan_track = table.tracks_table.rows[0].track

    table.choose_target(table.tracks_table.rows[3].track.row_key, ChainTarget("c1"))  # Ambiance → Obiwan too

    assert table.get_chains()[ChainTarget("c1")] == obiwan_track.plugins
    assert not table.duplicates_label.isHidden()
    assert "Obiwan: Obiwan is used, not Ambiance" in table.duplicates_label.text()
