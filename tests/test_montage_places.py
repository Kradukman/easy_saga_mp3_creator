"""The Places folder of a montage in each layout and routing, as written in the Reaper project: each place's container
named after it, its bypass switching with the place, the sends from Characters."""

from easy_saga.core.episode.montage.montage_model import (
    MontageClip,
    MontageFolder,
    MontageNames,
    MontagePlace,
    MontagePlacesOptions,
    MontagePlan,
    MontageTrack,
    OneTrackRouting,
    PlacesLayout,
    PlaceTrackRouting,
)
from easy_saga.core.episode.montage.montage_places import build_places_folder
from easy_saga.core.episode.montage.place_ranges import PlacedSlot, PlaceRange
from easy_saga.core.episode.montage.reaper_project import write_reaper_project
from easy_saga.core.episode.montage.script_places import PlaceLines
from easy_saga.core.reaper.reaper_plugins import PluginKind, ReaperPlugin
from easy_saga.core.reaper.reaper_project_reading import read_reaper_project

REVERB = ReaperPlugin(PluginKind.AU, "AUMatrixReverb", "Apple", "Apple: AUMatrixReverb")
CHARACTERS = MontageFolder(
    "Characters",
    folders=(
        MontageFolder("Joe", tracks=(MontageTrack("Joe 1", (MontageClip("/joe.wav", 0, 2, 0, 0, "Good: Hi"),)),)),
    ),
)
PLACES = (MontagePlace("taverne", "Taverne", (REVERB,)), MontagePlace("foret", "Forêt"))
SLOTS = [PlacedSlot(2, 0.0, 2.0), PlacedSlot(6, 2.5, 4.0)]
PLACE_LINES = PlaceLines({1: "taverne", 5: "foret"}, (0,))


def _write(
    layout, one_track_routing=OneTrackRouting.AROUND_CHARACTERS, track_routing=PlaceTrackRouting.SEND_AND_VOLUME
):
    options = MontagePlacesOptions(PLACES, PLACE_LINES, layout, one_track_routing, track_routing)
    places_folder = build_places_folder(CHARACTERS, SLOTS, options, MontageNames())
    return write_reaper_project(MontagePlan(CHARACTERS, places_folder=places_folder))


def _track_names(project_text):
    return [track.name for track in read_reaper_project(project_text).tracks]


def test_a_track_per_place_receives_the_voices_only_in_its_place():
    project_text = _write(PlacesLayout.TRACK_PER_PLACE)

    assert _track_names(project_text) == ["Characters", "Joe", "Joe 1", "Places", "Taverne", "Forêt"]
    assert project_text.count("AUXRECV 0 0 1 0 0 0 0 0 0 -1:U 0 -1 ''") == 2  # from Characters, the first track
    assert '<CONTAINER Container "Taverne"' in project_text and '<CONTAINER Container "Forêt"' in project_text
    taverne_track = project_text[project_text.index('NAME "Taverne"') : project_text.index('NAME "Forêt"')]
    assert '<PARMENV 0:bypass 0 1 0.5 "Bypass / Taverne"' in taverne_track
    assert "PT 0.00000000 0 1" in taverne_track and "PT 2.50000000 1 1" in taverne_track  # bypassed from Forêt on
    assert "<AUXVOLENV" in taverne_track and "PT 2.50000000 0 1" in taverne_track  # the send silent from Forêt on


def test_a_track_per_place_with_a_plain_send_or_none():
    plain_send = _write(PlacesLayout.TRACK_PER_PLACE, track_routing=PlaceTrackRouting.SEND)
    assert plain_send.count("AUXRECV 0") == 2 and "<AUXVOLENV" not in plain_send

    no_send = _write(PlacesLayout.TRACK_PER_PLACE, track_routing=PlaceTrackRouting.NO_SEND)
    assert "AUXRECV" not in no_send and no_send.count("<CONTAINER") == 2


def test_one_track_around_the_characters_holds_every_container_in_a_row():
    project_text = _write(PlacesLayout.ONE_TRACK)

    assert _track_names(project_text) == ["Places", "Characters", "Joe", "Joe 1"]  # the voices go through Places
    places_chunk = project_text[: project_text.index('NAME "Characters"')]
    assert places_chunk.count("<CONTAINER") == 2 and "AUXRECV" not in project_text
    tracks = read_reaper_project(project_text).tracks
    assert tracks[-1].depth_change == -3  # Joe 1 closes Joe, Characters and Places


def test_one_places_track_receiving_a_send_from_the_characters():
    project_text = _write(PlacesLayout.ONE_TRACK, OneTrackRouting.SEND)

    assert _track_names(project_text) == ["Characters", "Joe", "Joe 1", "Places", "Places"]
    assert project_text.count("AUXRECV 0 0 1") == 1 and project_text.count("<CONTAINER") == 2


def test_without_voices_there_are_no_places():
    options = MontagePlacesOptions(PLACES, PLACE_LINES)

    assert build_places_folder(None, SLOTS, options, MontageNames()) is None


def test_the_places_times_given_replace_those_of_the_slots():
    options = MontagePlacesOptions(PLACES, PLACE_LINES, PlacesLayout.TRACK_PER_PLACE)
    ranges = [PlaceRange("taverne", 1.0, 2.0)]

    places_folder = build_places_folder(CHARACTERS, SLOTS, options, MontageNames(), ranges)

    taverne = places_folder.tracks[0]
    assert taverne.containers[0].bypass_points == ((0.0, 1.0), (1.0, 0.0), (2.0, 1.0))
    assert places_folder.tracks[1].containers[0].bypass_points == ((0.0, 1.0),)  # Forêt: no time left


def test_a_folder_per_place_holds_its_ambiance_track_its_effects_and_its_send_on_the_folder():
    project_text = _write(PlacesLayout.FOLDER_PER_PLACE)

    assert _track_names(project_text) == [
        *("Characters", "Joe", "Joe 1", "Places"),
        *("Taverne", "Taverne ambiance", "Forêt", "Forêt ambiance"),
    ]
    tracks = read_reaper_project(project_text).tracks
    assert [track.depth_change for track in tracks[3:]] == [1, 1, -1, 1, -2]  # each place's folder in Places
    taverne_folder = "\n".join(tracks[4].lines)
    assert '<CONTAINER Container "Taverne"' in taverne_folder and "<PARMENV 0:bypass" in taverne_folder
    assert "AUXRECV 0 0 1" in taverne_folder and "<AUXVOLENV" in taverne_folder
    assert "<CONTAINER" not in "\n".join(tracks[5].lines) and not tracks[5].receive_sources  # the user's track


def test_one_folder_around_the_characters_ends_with_its_ambiance_track():
    project_text = _write(PlacesLayout.ONE_FOLDER)

    assert _track_names(project_text) == ["Places", "Characters", "Joe", "Joe 1", "Places ambiance"]
    tracks = read_reaper_project(project_text).tracks
    assert tracks[-1].depth_change == -1 and tracks[-2].depth_change == -2  # Joe 1 closes Joe and Characters


def test_one_folder_receiving_a_send_is_the_places_folder_itself():
    project_text = _write(PlacesLayout.ONE_FOLDER, OneTrackRouting.SEND)

    assert _track_names(project_text) == ["Characters", "Joe", "Joe 1", "Places", "Places ambiance"]
    places = read_reaper_project(project_text).tracks[3]
    assert places.receive_sources == (0,) and "\n".join(places.lines).count("<CONTAINER") == 2
