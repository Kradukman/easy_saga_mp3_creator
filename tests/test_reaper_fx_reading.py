"""The plugins of a Reaper project's tracks read back with their settings, and the character each track is for."""

from easy_saga.core.common.reaper_plugins import PluginKind
from easy_saga.core.episode.montage.reaper_fx_chain import write_fx_chain
from easy_saga.core.episode.montage.reaper_fx_reading import TrackMatch, list_tracks_with_plugins, match_track
from easy_saga.core.episode.montage.reaper_project_reading import read_reaper_project
from easy_saga.core.project.project_model import ProjectCharacter, RecordingSetup
from reaper_fx_fixtures import AU_DELAY, JS_METER, PROJECT_TEXT, REAEQ_WITH_PRESET, REAPITCH_DEFAULT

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
        "Obiwan": TrackMatch("c1"),
        "Phone": TrackMatch("c1", "s1"),  # inside Obiwan's folder: Obiwan ▸ Phone
        "Luke Phone": TrackMatch("c2", "s2"),
        "Ambiance": None,
    }
    assert match_track("LUKE (radio)", (OBIWAN, LUKE)) == TrackMatch("c2")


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
