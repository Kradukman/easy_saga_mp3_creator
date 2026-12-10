"""Ongoing ▸ Add places: a project without places gets them, as Before writes them, or the user's own place tracks
are automated, or moved into one track's containers."""

from dataclasses import replace

from easy_saga.core.episode.montage.montage_model import (
    MontageFolder,
    MontageNames,
    MontagePlace,
    MontageTrack,
    OneTrackRouting,
)
from easy_saga.core.episode.montage.place_adding import (
    PlaceAddingRequest,
    PlaceTracksChoice,
    UserAutomationChoice,
    add_places,
    find_last_user_point,
    list_place_track_candidates,
    propose_place_tracks,
)
from easy_saga.core.episode.montage.place_automation import read_bypass_points
from easy_saga.core.episode.montage.reaper_fx_reading import list_effect_openings
from easy_saga.core.reaper.reaper_fx_chain import ReaperContainer
from easy_saga.core.reaper.reaper_plugins import PluginKind, ReaperPlugin
from easy_saga.core.reaper.reaper_project_reading import (
    build_track_tree,
    read_reaper_project,
    write_reaper_project_text,
)
from place_fixtures import SCRIPT, SCRIPT_PLACES, generate_project_without_places

REAEQ = ReaperPlugin(PluginKind.VST, "ReaEQ", "Cockos", "reaeq.vst.dylib", "1919247729")
DELAY = ReaperPlugin(PluginKind.AU, "AUDelay", "Apple", "Apple: AUDelay")
PLACES = (MontagePlace("taverne", "Taverne", (DELAY,)), MontagePlace("foret", "Forêt", (DELAY,)))
# The user's Taverne track: a plain effect, then a container whose bypass is automated from 1' to 2'.
USERS_TAVERNE = MontageFolder(
    "Taverne", plugins=(REAEQ,), containers=(ReaperContainer("Echo", (DELAY,), ((60.0, 0.0), (120.0, 1.0))),)
)
TAVERNE_INDEX = 4  # Characters, Joe, Joe 1, Ambiances, Taverne
# The script: Taverne from 0 to 2.5 s, Forêt from 2.5 to 4 s. The user changed their mind: Echo (Taverne) plays from 3
# to 3.5 s, in Forêt's time.
USERS_LATE_TAVERNE = MontageFolder(
    "Taverne", plugins=(REAEQ,), containers=(ReaperContainer("Echo", (DELAY,), ((3.0, 0.0), (3.5, 1.0))),)
)
BY_EFFECT = {"track_places": {TAVERNE_INDEX: "taverne"}, "choice": PlaceTracksChoice.BYPASS_PER_EFFECT}


def _project(*user_tracks):
    return read_reaper_project(generate_project_without_places(*user_tracks))


def _add(project, **request_fields):
    return add_places(project, SCRIPT, PlaceAddingRequest(PLACES, **request_fields), MontageNames())


def _track_text(project, name):
    return "\n".join(next(track for track in project.tracks if track.name == name).lines)


def _bypass_points(project, track_name):
    """Each effect's bypass points on the track, by the effect's name."""
    track = next(track for track in project.tracks if track.name == track_name)
    return {
        opening.name: read_bypass_points(track.lines, opening.line_index) for opening in list_effect_openings(track)
    }


def _with_late_parameter(project):
    """The project with ReaEQ's gain (its parameter 1) automated until 3.8 s, after Echo's last bypass point."""
    track = project.tracks[TAVERNE_INDEX]
    wak_index = next(index for index, line in enumerate(track.lines) if line.strip().startswith("WAK"))
    envelope = ['<PARMENV 1 0 1 0.5 "Gain / ReaEQ"', "PT 3 0.5 0", "PT 3.8 0.2 0", ">"]
    lines = (*track.lines[:wak_index], *envelope, *track.lines[wak_index:])
    tracks = (*project.tracks[:TAVERNE_INDEX], replace(track, lines=lines), *project.tracks[TAVERNE_INDEX + 1 :])
    return replace(project, tracks=tracks)


def _assert_folders_close(project):
    depths = [track.depth_change for track in project.tracks]
    assert sum(depths) == 0 and all(sum(depths[: index + 1]) >= 0 for index in range(len(depths)))


def test_without_place_tracks_one_track_holds_the_voices_with_a_container_per_place():
    adding = _add(_project())

    reread = read_reaper_project(write_reaper_project_text(adding.project))
    assert [track.name for track in reread.tracks] == ["Places", "Characters", "Joe", "Joe 1"]
    assert len(build_track_tree(reread.tracks)) == 1  # Places holds Characters
    places_text = _track_text(reread, "Places")
    assert places_text.count("<PARMENV 0:bypass") == 2 and places_text.count("<CONTAINER") == 2
    assert adding.added_place_names == ("Taverne", "Forêt")


def test_with_a_send_the_places_track_comes_last_and_receives_from_characters():
    adding = _add(_project(), one_track_routing=OneTrackRouting.SEND)

    assert [track.name for track in adding.project.tracks] == ["Characters", "Joe", "Joe 1", "Places", "Places"]
    assert adding.project.tracks[4].receive_sources == (0,)
    _assert_folders_close(adding.project)


def test_tracks_named_after_a_place_outside_the_voices_are_proposed():
    project = _project(USERS_TAVERNE, MontageFolder("Places"), MontageFolder("Music"))

    assert list_place_track_candidates(project) == [3, 4, 5, 6]  # not the Characters folder's tracks
    assert propose_place_tracks(project, SCRIPT_PLACES, MontageNames()) == {TAVERNE_INDEX: "taverne"}
    assert find_last_user_point(project, [TAVERNE_INDEX]) == 120.0 and find_last_user_point(project, [6]) is None


def test_a_bypass_per_effect_then_a_track_for_the_missing_place():
    project = _project(USERS_TAVERNE)
    request = {"track_places": {TAVERNE_INDEX: "taverne"}, "choice": PlaceTracksChoice.BYPASS_PER_EFFECT}

    adding = _add(project, **request, mode=UserAutomationChoice.KEEP_MINE)
    bare = _add(project, **request, is_bare_bypass_written=True)

    assert (adding.automated_place_names, adding.added_place_names) == (("Taverne",), ("Forêt",))
    assert adding.unautomated_effects == ("Taverne ▸ ReaEQ",)  # its parameter number is unknown
    assert _track_text(adding.project, "Taverne") == _track_text(project, "Taverne")  # Echo's automation kept
    assert [track.name for track in adding.project.tracks][-2:] == ["Places", "Forêt"]
    assert '<PARMENV :bypass 0 1 0.5 "Bypass / ReaEQ"' in _track_text(bare.project, "Taverne")
    assert bare.unautomated_effects == ()
    _assert_folders_close(adding.project)


def test_after_the_users_last_point_every_place_follows_the_script():
    adding = _add(
        _project(USERS_LATE_TAVERNE), **BY_EFFECT, is_bare_bypass_written=True, mode=UserAutomationChoice.AFTER_LAST
    )

    taverne = _bypass_points(adding.project, "Taverne")
    assert taverne["ReaEQ"] == [(0.0, 1.0)]  # Taverne's time is before 3.5 s: bypassed
    assert taverne["Echo"] == [(3.0, 0.0), (3.5, 1.0), (3.5, 1.0)]  # the user's, then the script's from 3.5 s
    assert _bypass_points(adding.project, "Forêt")["Forêt"] == [(0.0, 1.0), (3.5, 0.0), (4.0, 1.0)]


def test_the_last_point_counts_every_automated_parameter_not_only_the_bypass():
    project = _with_late_parameter(_project(USERS_LATE_TAVERNE))

    adding = _add(project, **BY_EFFECT, is_bare_bypass_written=True, mode=UserAutomationChoice.AFTER_LAST)

    assert find_last_user_point(project, [TAVERNE_INDEX]) == 3.8
    assert _bypass_points(adding.project, "Taverne")["Echo"] == [(3.0, 0.0), (3.5, 1.0), (3.8, 1.0)]
    assert _bypass_points(adding.project, "Forêt")["Forêt"] == [(0.0, 1.0), (3.8, 0.0), (4.0, 1.0)]


def test_keeping_the_users_automation_leaves_the_others_to_the_script():
    project = _project(USERS_LATE_TAVERNE)

    adding = _add(project, **BY_EFFECT, is_bare_bypass_written=True, mode=UserAutomationChoice.KEEP_MINE)

    assert _bypass_points(adding.project, "Taverne")["Echo"] == [(3.0, 0.0), (3.5, 1.0)]
    assert _bypass_points(adding.project, "Forêt")["Forêt"] == [(0.0, 1.0), (2.5, 0.0), (4.0, 1.0)]


def test_the_users_automation_replaces_the_script_in_its_window():
    adding = _add(
        _project(USERS_LATE_TAVERNE), **BY_EFFECT, is_bare_bypass_written=True, mode=UserAutomationChoice.MINE_REPLACES
    )

    taverne = _bypass_points(adding.project, "Taverne")
    assert taverne["ReaEQ"] == [(0.0, 0.0), (2.5, 1.0)]  # its own window does not cut Taverne
    # The script before 3 s, the user's from 3 to 3.5 s, the script again from 3.5 s.
    assert taverne["Echo"] == [(0.0, 0.0), (2.5, 1.0), (3.0, 0.0), (3.5, 1.0), (3.5, 1.0)]
    forest = _bypass_points(adding.project, "Forêt")["Forêt"]
    assert forest == [(0.0, 1.0), (2.5, 0.0), (3.0, 1.0), (3.5, 0.0), (4.0, 1.0)]  # bypassed in Echo's window


def test_overwriting_the_users_automation():
    adding = _add(_project(USERS_LATE_TAVERNE), **BY_EFFECT, mode=UserAutomationChoice.OVERWRITE)

    assert _bypass_points(adding.project, "Taverne")["Echo"] == [(0.0, 0.0), (2.5, 1.0)]


def test_when_the_user_automates_the_sends_only_the_missing_place_is_added():
    project = _project(USERS_TAVERNE)

    adding = _add(project, track_places={TAVERNE_INDEX: "taverne"}, choice=PlaceTracksChoice.SENDS_BY_USER)

    assert adding.added_place_names == ("Forêt",) and adding.automated_place_names == ()
    assert _track_text(adding.project, "Taverne") == _track_text(project, "Taverne")


def test_one_track_takes_the_users_effects_and_removes_their_track_only_when_asked():
    project = _project(USERS_TAVERNE)
    request = {"track_places": {TAVERNE_INDEX: "taverne"}, "choice": PlaceTracksChoice.ONE_TRACK}

    kept = _add(project, **request)
    removed = _add(project, **request, removed_indexes=frozenset({TAVERNE_INDEX}))

    assert "Taverne" in [track.name for track in kept.project.tracks]
    assert [track.name for track in removed.project.tracks] == ["Places", "Characters", "Joe", "Joe 1", "Ambiances"]
    places_text = _track_text(removed.project, "Places")
    taverne_container = places_text[places_text.index('Container "Taverne"') : places_text.index('Container "Forêt"')]
    assert "reaeq.vst.dylib" in taverne_container and "AUDelay" in taverne_container  # its effects, Echo's too
    _assert_folders_close(removed.project)


def test_new_places_are_folders_holding_an_ambiance_track_when_asked():
    one_folder = _add(_project(), is_folder=True)

    assert [track.name for track in one_folder.project.tracks] == [
        *("Places", "Characters", "Joe", "Joe 1", "Places ambiance"),
    ]
    _assert_folders_close(one_folder.project)

    per_place = _add(_project(USERS_TAVERNE), is_folder=True, **BY_EFFECT)

    assert [track.name for track in per_place.project.tracks][-3:] == ["Places", "Forêt", "Forêt ambiance"]
    assert per_place.added_place_names == ("Forêt",)
    _assert_folders_close(per_place.project)


def test_a_track_inside_a_folder_of_the_same_place_is_not_proposed():
    taverne_folder = replace(USERS_TAVERNE, tracks=(MontageTrack("Taverne ambiance", ()),))
    project = _project(taverne_folder)

    assert propose_place_tracks(project, SCRIPT_PLACES, MontageNames()) == {TAVERNE_INDEX: "taverne"}
