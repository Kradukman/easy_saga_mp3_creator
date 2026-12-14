"""The plugins of a Reaper project's tracks read back with their settings, and the character each track is for."""

from easy_saga.core.episode.montage.montage_model import PlacesLayout
from easy_saga.core.episode.montage.plugin_chains import ChainTarget, build_place_target
from easy_saga.core.episode.montage.reaper_fx_reading import (
    EffectOpening,
    list_effect_openings,
    list_tracks_with_plugins,
    match_track,
)
from easy_saga.core.episode.montage.script_places import ScriptPlace
from easy_saga.core.project.project_model import ProjectCharacter, RecordingSetup
from easy_saga.core.reaper.reaper_fx_chain import write_fx_chain
from easy_saga.core.reaper.reaper_plugins import PluginKind
from easy_saga.core.reaper.reaper_project_reading import read_reaper_project
from place_fixtures import SCRIPT_PLACES, generate_places_project
from reaper_fx_fixtures import (
    AU_DELAY,
    JS_METER,
    PLACES_PROJECT_TEXT,
    PROJECT_TEXT,
    REAEQ_WITH_PRESET,
    REAPITCH_DEFAULT,
)

OBIWAN = ProjectCharacter("c1", "Obiwan", recording_setups=(RecordingSetup("s1", "Phone", ("phone",)),))
LUKE = ProjectCharacter("c2", "Luke", script_names=("LUKE",), recording_setups=(RecordingSetup("s2", "Phone"),))


def _tracks():
    return list_tracks_with_plugins(read_reaper_project(PROJECT_TEXT), (OBIWAN, LUKE))


def test_every_plugin_is_read_with_its_chunk_as_reaper_saved_it_and_its_preset():
    obiwan = _tracks()[0]

    assert (obiwan.name, obiwan.is_folder, obiwan.skipped_count) == ("Obiwan", True, 1)  # the CLAP one
    assert [(plugin.kind, plugin.name, plugin.developer) for plugin in obiwan.plugins] == [
        (PluginKind.VST, "ReaEQ", "Cockos"),
        (PluginKind.VST, "ReaPitch", "Cockos"),
        (PluginKind.AU, "AUDelay", "Apple"),
        (PluginKind.JS, "analysis/loudness_meter", ""),
    ]
    reaeq, reapitch, delay, meter = obiwan.plugins
    assert reaeq.preset_name == "stock - Move to the Back" and reapitch.preset_name == ""
    assert (reaeq.key, reaeq.uid) == ("reaeq.vst.dylib", "1919247729<56535472656571726561657100000000>")
    assert [reaeq.chunk_lines, reapitch.chunk_lines, delay.chunk_lines, meter.chunk_lines] == [
        tuple(REAEQ_WITH_PRESET),
        tuple(REAPITCH_DEFAULT),
        tuple(AU_DELAY),
        tuple(JS_METER),
    ]


def test_each_track_is_matched_to_its_character_and_setup():
    matches = {track.name: track.proposed_match for track in _tracks()}

    assert matches == {
        "Obiwan": ChainTarget("c1"),
        "Phone": ChainTarget("c1", "s1"),  # inside Obiwan's folder: Obiwan ▸ Phone
        "Luke Phone": ChainTarget("c2", "s2"),
        "Ambiance": None,
    }
    assert match_track("LUKE (radio)", (OBIWAN, LUKE)) == ChainTarget("c2")


def test_a_read_plugin_is_written_back_as_it_was():
    reaeq, reapitch, delay, meter = _tracks()[0].plugins

    lines = [line.strip() for line in write_fx_chain((reaeq, reapitch, delay, meter), "", "  ")]

    for chunk in (REAEQ_WITH_PRESET, REAPITCH_DEFAULT, AU_DELAY, JS_METER):
        opening = lines.index(chunk[0])
        assert lines[opening : opening + len(chunk) + 1] == [*chunk, ">"]
    assert (
        lines[lines.index(REAEQ_WITH_PRESET[0]) + len(REAEQ_WITH_PRESET) + 1] == 'PRESETNAME "stock - Move to the Back"'
    )
    assert lines.count('PRESETNAME "stock - Move to the Back"') == 1


def test_a_chunk_without_settings_is_not_kept_so_the_plugin_gets_its_defaults():
    project_text = PROJECT_TEXT.replace("\n".join(f"        {line}" for line in REAPITCH_DEFAULT[1:]) + "\n", "")

    phone = next(
        track
        for track in list_tracks_with_plugins(read_reaper_project(project_text), (OBIWAN,))
        if track.name == "Phone"
    )

    assert phone.plugins[0].chunk_lines == ()


TAVERNE = ScriptPlace("taverne", "Taverne", (3,))
FORET = ScriptPlace("foret", "Forêt", (9,))


def test_each_container_is_a_row_under_its_track_proposed_for_the_place_it_is_named_after():
    tracks = list_tracks_with_plugins(read_reaper_project(PLACES_PROJECT_TEXT), (OBIWAN,), (TAVERNE, FORET))

    assert [(track.name, track.container_name, track.depth, track.proposed_match) for track in tracks] == [
        ("Taverne", "Taverne", 1, build_place_target("taverne")),
        ("Forêt", "Forêt", 1, build_place_target("foret")),  # accents ignored
        ("Obiwan", "", 0, ChainTarget("c1")),
    ]  # "Places" has no plugin outside its containers: no row of its own; a track without effects: none
    taverne, foret, obiwan = tracks
    assert [plugin.name for plugin in taverne.plugins] == ["ReaEQ"] and taverne.plugins[0].chunk_lines
    assert [plugin.name for plugin in foret.plugins] == ["AUDelay"]
    # A bypass automation after a plugin is not a plugin: nothing skipped.
    assert ([plugin.name for plugin in obiwan.plugins], obiwan.skipped_count) == (["ReaPitch"], 0)


def test_a_container_named_after_nothing_goes_where_its_track_goes():
    project_text = PLACES_PROJECT_TEXT.replace("Container Taverne", "Container Container").replace(
        'NAME "Places"', 'NAME "Obiwan FX"'
    )

    tracks = list_tracks_with_plugins(read_reaper_project(project_text), (OBIWAN,), (FORET,))

    assert [(track.name, track.proposed_match) for track in tracks][:2] == [
        ("Container", ChainTarget("c1")),  # Reaper's own name: the track's (Obiwan's)
        ("Forêt", build_place_target("foret")),
    ]


def test_a_tracks_effects_are_listed_by_their_opening_line_containers_by_their_name():
    places, obiwan, obiwan_1, _music = read_reaper_project(PLACES_PROJECT_TEXT).tracks

    openings = list_effect_openings(places)

    assert [(opening.name, opening.is_container) for opening in openings] == [("Taverne", True), ("Forêt", True)]
    assert all(places.lines[opening.line_index].strip().startswith("<CONTAINER") for opening in openings)
    assert [opening.name for opening in list_effect_openings(obiwan)] == ["ReaPitch"]  # its automation is not one
    assert list_effect_openings(obiwan_1) == []
    assert isinstance(openings[0], EffectOpening)


def test_a_place_folders_container_is_proposed_for_the_place_its_ambiance_track_is_not_listed():
    project = read_reaper_project(generate_places_project(PlacesLayout.FOLDER_PER_PLACE))

    tracks = list_tracks_with_plugins(project, (OBIWAN,), SCRIPT_PLACES)

    assert [(track.name, track.is_folder, track.proposed_match) for track in tracks] == [
        ("Taverne", True, build_place_target("taverne")),
        ("Forêt", True, build_place_target("foret")),
    ]
