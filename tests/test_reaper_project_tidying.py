"""Tidying a Reaper project: each character's clips on the fewest tracks, the empty tracks and folders removed.

The projects are written by the montage writer (as the user would get them), then edited as the user would: clips
removed. Clips are named by their time so the tests read which clip went where."""

from datetime import datetime
from pathlib import Path

from easy_saga.core.episode.montage.montage_model import MontageClip, MontageFolder, MontagePlan, MontageTrack
from easy_saga.core.episode.montage.reaper_project import write_reaper_project
from easy_saga.core.reaper.reaper_project_reading import (
    ReaperProject,
    build_track_tree,
    read_reaper_project,
    write_reaper_project_text,
)
from easy_saga.core.episode.montage.reaper_project_tidying import (
    FoundBy,
    TidyingChoices,
    TrackKind,
    apply_tidying,
    build_backup_path,
    choose_tidied_project_path,
    find_characters_folder,
    list_project_tracks,
    plan_tidying,
    recognize_track_kind,
)
from easy_saga.core.project.project_model import ProjectCharacter

_JOE_ONLY = TidyingChoices(speakers=("JOE",))


def _clip(position, length=2.0):
    return MontageClip("/rushes/day1.wav", 0.0, length, position, 0.0, f"at {position:g}")


def _track(name, *positions, is_muted=False):
    return MontageTrack(name, tuple(_clip(position) for position in positions), is_muted)


def _project(*folders, tracks=(), characters_folder_name="Characters"):
    characters = MontageFolder(characters_folder_name, folders, tracks)
    return read_reaper_project(write_reaper_project(MontagePlan(characters, 0.25)))


def _project_beside(characters_folder: MontageFolder, other_folder: MontageFolder):
    """The Characters folder, then a folder beside it (where the montage writes its sound design folder)."""
    return read_reaper_project(write_reaper_project(MontagePlan(characters_folder, 0.25, other_folder)))


def _joe(*tracks, folders=()):
    return MontageFolder("Joe", (MontageFolder("Good take", tracks=tracks), *folders))


def _tidy(project, choices=_JOE_ONLY, kept_indexes=frozenset()):
    return apply_tidying(plan_tidying(project, choices), kept_indexes)


def _describe(project: ReaperProject):
    """Each track: its name, its clips' times, whether it is muted."""
    return [
        (track.name, [item.position for item in track.items], "MUTESOLO 1" in "".join(track.lines))
        for track in project.tracks
    ]


def test_the_users_example_ends_on_one_track_heard():
    """Joe, 3 tracks: at 0 the user kept track 1, at 4 track 3, at 8 track 1."""
    project = _project(
        _joe(_track("Good take 1", 0, 8), _track("Good take 2", is_muted=True), _track("Good take 3", 4, is_muted=True))
    )

    tidied, summary = _tidy(project)

    assert _describe(tidied) == [("Characters", [], False), ("Joe", [], False), ("Joe 1", [0, 4, 8], False)]
    assert (summary.clips_moved, summary.tracks_removed, summary.folders_removed) == (1, 2, 1)


def test_clips_at_the_same_time_go_on_the_next_track():
    project = _project(_joe(_track("Good take 1", 0), _track("Good take 2", 1), _track("Good take 3", 5)))

    tidied, _summary = _tidy(project)

    assert _describe(tidied)[2:] == [("Joe 1", [0, 5], False), ("Joe 2", [1], False)]


def test_bad_takes_and_improvisations_are_merged_with_the_good_ones():
    bad_takes = MontageFolder("Prise ratée", tracks=(_track("Prise ratée 1", 4, is_muted=True),))
    improvisations = MontageFolder("Improvisation", tracks=(_track("Improvisation 1", 8, is_muted=True),))
    project = _project(_joe(_track("Good take 1", 0), folders=(bad_takes, improvisations)))

    tidied, summary = _tidy(project)

    assert _describe(tidied)[2:] == [("Joe 1", [0, 4, 8], False)]
    assert summary.folders_removed == 3


def test_each_setup_folder_is_packed_on_its_own():
    phone = MontageFolder(
        "Phone", (MontageFolder("Good take", tracks=(_track("Good take 1", 0), _track("Good take 2", 4))),)
    )
    project = _project(MontageFolder("Joe", (phone, MontageFolder("Good take", tracks=(_track("Good take 1", 2),)))))

    tidied, _summary = _tidy(project)

    assert [track.name for track in tidied.tracks] == ["Characters", "Joe", "Joe 1", "Phone", "Joe Phone 1"]
    assert _describe(tidied)[4] == ("Joe Phone 1", [0, 4], False)


def test_a_character_is_known_by_its_project_names_too():
    joe = ProjectCharacter("c1", "Joseph", script_names=("Joe",))
    project = _project(_joe(_track("Good take 1"), _track("Good take 2", 4)))

    tidied, _summary = _tidy(project, TidyingChoices(characters=(joe,)))

    assert [track.name for track in tidied.tracks] == ["Characters", "Joe", "Joe 1"]


def test_a_folder_that_is_not_a_character_is_left_as_it_is():
    bob = MontageFolder("Bob", tracks=(_track("Bob a", 0), _track("Bob b")))
    project = _project_beside(_joe(_track("Good take 1", 0)), bob)  # Bob outside the Characters folder

    tidied, _summary = _tidy(project)

    assert [track.name for track in tidied.tracks][-3:] == ["Bob", "Bob a", "Bob b"]


def test_any_folder_right_inside_the_characters_folder_is_a_characters():
    stranger = MontageFolder(
        "Stranger", (MontageFolder("Good take", tracks=(_track("Good take 1", 0), _track("Good take 2", 4))),)
    )
    for folder_name in ("Characters", "Personnages", "Persos"):
        project = _project(stranger, characters_folder_name=folder_name)
        choices = TidyingChoices(characters_folder_names=("Persos",))

        tidied, _summary = _tidy(project, choices)

        assert _describe(tidied) == [(folder_name, [], False), ("Stranger", [], False), ("Stranger 1", [0, 4], False)]


def test_a_folder_holding_a_characters_name_as_a_word_is_theirs():
    phone = MontageFolder(
        "Joe (phone)", (MontageFolder("Good take", tracks=(_track("Good take 1", 0), _track("Good take 2", 4))),)
    )
    joel = MontageFolder("Joel", tracks=(_track("Joel a", 0), _track("Joel b", 4)))
    voices = MontageFolder("Voices", tracks=(_track("Voice", 0),))
    project = _project_beside(voices, MontageFolder("Takes", (phone, joel)))  # no Characters folder

    tidied, _summary = _tidy(project)

    assert [track.name for track in tidied.tracks] == [
        "Voices",
        "Voice",
        "Takes",
        "Joe (phone)",
        "Joe (phone) 1",
        "Joel",
        "Joel a",
        "Joel b",
    ]


def test_the_users_choice_and_the_saved_kinds_come_before_the_names():
    bob = MontageFolder("Bob", tracks=(_track("Bob a", 0), _track("Bob b", 4)))
    project = _project_beside(_joe(_track("Good take 1", 0), _track("Good take 2", 4)), bob)
    joe_index = [track.name for track in project.tracks].index("Joe")
    bob_a_index = [track.name for track in project.tracks].index("Bob a")
    kinds = {joe_index: TrackKind.NONE, bob_a_index: TrackKind.CHARACTER}  # a plain track is never a character

    tidied, _summary = _tidy(
        project, TidyingChoices(speakers=("Joe",), kinds_by_index=kinds, saved_kinds={"bob": TrackKind.CHARACTER})
    )

    names = [track.name for track in tidied.tracks]
    assert names[:4] == ["Joe", "Good take", "Good take 1", "Good take 2"]
    assert names[-2:] == ["Bob", "Bob 1"]


def test_a_character_without_clips_and_then_characters_go_away():
    project = _project(_joe(_track("Good take 1"), _track("Good take 2")))

    tidied, summary = _tidy(project)

    assert tidied.tracks == ()
    assert (summary.tracks_removed, summary.folders_removed) == (2, 3)


def test_clips_crossfading_on_a_track_stay_together():
    crossfading = MontageTrack("Good take 1", (_clip(0, 3), _clip(2, 3)))
    project = _project(_joe(crossfading, _track("Good take 2", 1)))

    tidied, _summary = _tidy(project)

    assert _describe(tidied)[2:] == [("Joe 1", [0, 2], False), ("Joe 2", [1], False)]


def test_sound_design_is_packed_only_when_asked():
    sound_design = MontageFolder("Sound design", tracks=(_track("Sound 1"), _track("Sound 2", 3, is_muted=True)))
    project = _project(_joe(_track("Good take 1", 0)), sound_design)
    kinds = {index: recognize_track_kind(track.name) for index, track in enumerate(project.tracks)}

    untouched, _summary = _tidy(project, TidyingChoices(speakers=("Joe",), kinds_by_index=kinds))
    tidied, _summary = _tidy(
        project,
        TidyingChoices(speakers=("Joe",), kinds_by_index=kinds, kinds_to_tidy=frozenset({TrackKind.SOUND_DESIGN})),
    )

    assert [track.name for track in untouched.tracks][-3:] == ["Sound design", "Sound 1", "Sound 2"]
    assert _describe(tidied)[-2:] == [("Sound design", [], False), ("Sound design 1", [3], False)]


def test_tracks_given_a_kind_by_the_user_are_packed_together():
    project = _project(tracks=(_track("Rain", 0), _track("Wind", 4)))
    kinds = {1: TrackKind.AMBIANCE, 2: TrackKind.AMBIANCE}

    tidied, _summary = _tidy(
        project, TidyingChoices(kinds_by_index=kinds, kinds_to_tidy=frozenset({TrackKind.AMBIANCE}))
    )

    assert _describe(tidied) == [("Characters", [], False), ("Rain 1", [0, 4], False)]


def test_an_empty_track_with_effects_is_asked_about_then_kept_or_removed():
    project = _project(_joe(_track("Good take 1", 0), _track("Good take 2")))
    with_effect = _add_lines(project.tracks[4], "    <FXCHAIN", "      <JS gain", "      >", "    >")
    project = ReaperProject(project.head_lines, (*project.tracks[:4], with_effect), project.tail_lines)

    plan = plan_tidying(project, _JOE_ONLY)

    assert [(asked.index, asked.name) for asked in plan.asked_tracks] == [(4, "Good take 2")]
    assert [track.name for track in apply_tidying(plan)[0].tracks] == ["Characters", "Joe", "Joe 1"]
    assert [track.name for track in apply_tidying(plan, frozenset({4}))[0].tracks][-1] == "Good take 2"


def test_receives_follow_the_tracks_and_are_dropped_with_their_track():
    project = _project(_joe(_track("Good take 1", 0), _track("Good take 2")), tracks=(_track("Reverb"), _track("Bus")))
    reverb = _add_lines(project.tracks[5], "    AUXRECV 4 0 1 0 0 0 0 0 0 -1:U 4177951 -1 ''")
    bus = _add_lines(project.tracks[6], "    AUXRECV 3 0 1 0 0 0 0 0 0 -1:U 4177951 -1 ''")
    project = ReaperProject(project.head_lines, (*project.tracks[:5], reverb, bus), project.tail_lines)

    tidied, _summary = _tidy(project)

    names = [track.name for track in tidied.tracks]
    assert names == ["Characters", "Joe", "Joe 1", "Reverb", "Bus"]  # "Good take 2" sent to Reverb: it was asked
    assert (tidied.tracks[3].receive_sources, tidied.tracks[4].receive_sources) == ((), (2,))


def test_the_folders_of_the_result_open_and_close_properly():
    project = _project(
        _joe(_track("Good take 1", 0), _track("Good take 2", 1)), MontageFolder("Neli", tracks=(_track("Neli 1", 3),))
    )

    tidied, _summary = _tidy(project, TidyingChoices(speakers=("Joe", "Neli")))
    reread = read_reaper_project(write_reaper_project_text(tidied))

    depths = [track.depth_change for track in reread.tracks]
    assert sum(depths) == 0 and all(sum(depths[: index + 1]) >= 0 for index in range(len(depths)))
    assert len(build_track_tree(reread.tracks)) == 1


def test_the_tracks_are_listed_with_their_kind_and_how_it_was_found():
    project = _project(
        _joe(_track("Good take 1", 0)),
        MontageFolder("Musiques", tracks=(_track("Thème 1"),)),
        MontageFolder("Stranger", tracks=(_track("Stranger 1"),)),
        tracks=(_track("Ambiance"), _track("Bruitages 2"), _track("Rain")),
    )
    choices = TidyingChoices(speakers=("JOE",), saved_kinds={"rain": TrackKind.AMBIANCE})

    project_tracks = list_project_tracks(project, choices)

    assert [(track.name, track.depth, track.is_folder, track.kind, track.found_by) for track in project_tracks] == [
        ("Characters", 0, True, TrackKind.NONE, FoundBy.NONE),
        ("Joe", 1, True, TrackKind.CHARACTER, FoundBy.NAME),  # its inside is packed with it: not listed
        ("Musiques", 1, True, TrackKind.MUSIC, FoundBy.NAME),
        ("Thème 1", 2, False, TrackKind.NONE, FoundBy.NONE),
        ("Stranger", 1, True, TrackKind.CHARACTER, FoundBy.CHARACTERS_FOLDER),
        ("Ambiance", 1, False, TrackKind.AMBIANCE, FoundBy.NAME),
        ("Bruitages 2", 1, False, TrackKind.SOUND_DESIGN, FoundBy.NAME),
        ("Rain", 1, False, TrackKind.AMBIANCE, FoundBy.SAVED),
    ]


def test_the_backup_is_dated_in_the_episodes_folder_and_a_new_project_never_replaces_one(tmp_path):
    backup_path = build_backup_path(Path("/saga"), "e1", Path("/edit/Episode 1.rpp"), datetime(2026, 12, 3, 9, 5, 7))
    (tmp_path / "Episode 1 tidied.rpp").write_text("", encoding="utf-8")

    assert backup_path == Path("/saga/reaper_backups/e1/Episode 1 20261203-090507-000000.rpp")
    assert choose_tidied_project_path(tmp_path / "Episode 1.rpp") == tmp_path / "Episode 1 tidied 2.rpp"


def _add_lines(track, *lines):
    return type(track)((*track.lines[:-1], *lines, track.lines[-1]), track.items)


def test_a_montage_with_plain_tracks_per_character_is_tidied_too():
    joe = MontageFolder("Joe", tracks=(_track("Joe 1", 0), _track("Joe 2", 4, is_muted=True), _track("Joe 3", 8)))

    tidied, _summary = _tidy(_project(joe))

    assert _describe(tidied) == [("Characters", [], False), ("Joe", [], False), ("Joe 1", [0, 4, 8], False)]


def test_the_characters_folder_is_found_by_its_name():
    project = _project(_joe(_track("Good take 1", 0)), characters_folder_name="Personnages")

    characters = find_characters_folder(project)

    assert characters is not None and project.tracks[characters.index].name == "Personnages"
    assert find_characters_folder(_project(_joe(_track("Good take 1", 0)), characters_folder_name="Voices")) is None
