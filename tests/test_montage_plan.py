"""The montage plan: folders per character and setup, tag folders, re-used tracks, clips aligned per dialog."""

import pytest

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.montage.montage_model import MontageColors, MontageNames, MontageOptions, TakesLayout
from easy_saga.core.episode.montage.montage_plan import DIALOG_GAP_SECONDS, build_montage_plan
from easy_saga.core.episode.montage.montage_sound_cues import MontageSoundCue
from easy_saga.core.episode.rushes.rush_gain import GainPassage, RushGain
from easy_saga.core.episode.rushes.rush_transcript import ClipLink, ClipMarks, RushTranscript, TakeKind
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.core.episode.rushes.take_kind_colors import DEFAULT_TAKE_KIND_COLORS
from easy_saga.core.project.project_model import ProjectCharacter, RecordingSetup
from easy_saga.core.project.recording_setups import CharacterLine, EpisodeRecordingSetups
from easy_saga.core.reaper.reaper_plugins import PluginKind, ReaperPlugin

RUSH_PATH = "/rushes/day1.wav"
DIALOGS = (
    DialogLine(2, "JOE", "SCENE 1", "Hello all."),
    DialogLine(4, "NELI", "SCENE 1", "This way, quick!"),
    DialogLine(6, "JOE", "SCENE 1", "Wait for me."),
)


def _clip(start_seconds, end_seconds, dialog, kind):
    return SubtitleSegment(start_seconds, end_seconds, dialog.text), ClipMarks(
        ClipLink(dialog.line_index, dialog.text), kind
    )


def _transcript(*clips):
    segments = tuple(segment for segment, _marks in clips)
    marks = tuple(clip_marks for _segment, clip_marks in clips)
    return RushTranscript(RUSH_PATH, "en", 1, 1, segments, marks)


def _tree(folder):
    """Folder and track names, nested, to compare a whole layout at once."""
    return (folder.name, [_tree(child) for child in folder.folders], [track.name for track in folder.tracks])


def test_one_folder_per_character_with_its_tag_folders_and_one_track_per_clip_of_a_dialog():
    transcript = _transcript(
        _clip(0, 2, DIALOGS[0], TakeKind.GOOD),
        _clip(3, 5, DIALOGS[0], TakeKind.GOOD),
        _clip(6, 7, DIALOGS[0], TakeKind.BAD),
        _clip(8, 10, DIALOGS[1], TakeKind.GOOD),
    )

    plan = build_montage_plan(DIALOGS, (transcript,), {}, EpisodeRecordingSetups())

    assert [_tree(folder) for folder in plan.character_folders] == [
        ("JOE", [("Good take", [], ["Good take 1", "Good take 2"]), ("Bad take", [], ["Bad take 1"])], []),
        ("NELI", [("Good take", [], ["Good take 1"])], []),
    ]
    assert plan.count_clips() == 4


def test_the_clips_of_a_dialog_start_together_and_the_next_dialog_after_the_longest_plus_a_gap():
    transcript = _transcript(
        _clip(0, 2, DIALOGS[0], TakeKind.GOOD),
        _clip(3, 6, DIALOGS[0], TakeKind.BAD),  # the longest: 3 s
        _clip(8, 9, DIALOGS[1], TakeKind.GOOD),
        _clip(10, 11, DIALOGS[2], TakeKind.GOOD),
    )

    plan = build_montage_plan(DIALOGS, (transcript,), {}, EpisodeRecordingSetups())

    positions = {
        (clip.rush_start_seconds, clip.position_seconds) for track in plan.list_tracks() for clip in track.clips
    }
    assert positions == {
        (0, 0.0),
        (3, 0.0),
        (8, 3 + DIALOG_GAP_SECONDS),
        (10, 3 + DIALOG_GAP_SECONDS + 1 + DIALOG_GAP_SECONDS),
    }


def test_a_track_is_reused_by_the_next_dialog_of_the_character():
    transcript = _transcript(
        _clip(0, 2, DIALOGS[0], TakeKind.GOOD),
        _clip(3, 5, DIALOGS[0], TakeKind.GOOD),
        _clip(10, 11, DIALOGS[2], TakeKind.GOOD),
    )

    plan = build_montage_plan(DIALOGS, (transcript,), {}, EpisodeRecordingSetups())

    first_track, second_track = plan.character_folders[0].folders[0].tracks
    assert [clip.rush_start_seconds for clip in first_track.clips] == [0, 10]
    assert [clip.rush_start_seconds for clip in second_track.clips] == [3]


def test_improvisations_go_in_their_folder_in_the_slot_of_their_dialog_and_outtakes_are_left_out():
    transcript = _transcript(
        _clip(0, 2, DIALOGS[0], TakeKind.GOOD),
        _clip(3, 4, DIALOGS[0], TakeKind.IMPROVISATION),
        _clip(5, 6, DIALOGS[0], TakeKind.OUTTAKE),
        _clip(7, 8, DIALOGS[0], TakeKind.NOT_A_TAKE),
        _clip(9, 10, DIALOGS[0], TakeKind.BLOOPER),
    )

    plan = build_montage_plan(DIALOGS, (transcript,), {}, EpisodeRecordingSetups())

    (joe_folder,) = plan.character_folders  # NELI has no clip: no folder
    assert [folder.name for folder in joe_folder.folders] == ["Good take", "Improvisation"]
    assert joe_folder.folders[1].tracks[0].clips[0].position_seconds == 0.0


def test_a_character_with_two_setups_gets_a_folder_per_setup():
    joe = ProjectCharacter("c1", "Joe", script_names=("JOE",), recording_setups=(RecordingSetup("s1", "VO"),))
    lines = (
        CharacterLine("e1", "Episode", 1, 2, "JOE", "Hello all.", (), (), ""),
        CharacterLine("e1", "Episode", 5, 6, "JOE VO", "Wait for me.", ("vo",), ("VO",), "s1"),
    )
    recording_setups = EpisodeRecordingSetups(characters=(joe,), lines_by_character_id={"c1": lines})
    transcript = _transcript(_clip(0, 2, DIALOGS[0], TakeKind.GOOD), _clip(3, 5, DIALOGS[2], TakeKind.GOOD))
    names = MontageNames(normal_voice="Voix normale")

    plan = build_montage_plan(DIALOGS, (transcript,), {}, recording_setups, names)

    assert _tree(plan.character_folders[0]) == (
        "Joe",
        [
            ("Voix normale", [("Good take", [], ["Good take 1"])], []),
            ("VO", [("Good take", [], ["Good take 1"])], []),
        ],
        [],
    )
    assert [track.is_muted for track in plan.list_tracks()] == [False, False]  # each setup's Good take 1 is heard


def test_a_character_with_one_setup_only_gets_no_setup_folder():
    joe = ProjectCharacter("c1", "Joe", script_names=("JOE",), recording_setups=(RecordingSetup("s1", "VO"),))
    lines = (CharacterLine("e1", "Episode", 1, 2, "JOE VO", "Hello all.", ("vo",), ("VO",), "s1"),)
    recording_setups = EpisodeRecordingSetups(characters=(joe,), lines_by_character_id={"c1": lines})
    transcript = _transcript(_clip(0, 2, DIALOGS[0], TakeKind.GOOD))

    plan = build_montage_plan(DIALOGS[:2], (transcript,), {}, recording_setups)

    assert [folder.name for folder in plan.character_folders[0].folders] == ["Good take"]


def test_a_clip_takes_the_gain_of_its_rush_at_its_middle():
    transcript = _transcript(_clip(0, 4, DIALOGS[0], TakeKind.GOOD))
    gains = {RUSH_PATH: RushGain((GainPassage(1.0, 3.0, -6.0),))}

    plan = build_montage_plan(DIALOGS, (transcript,), gains, EpisodeRecordingSetups())

    clip = plan.list_tracks()[0].clips[0]
    assert clip.gain_db == pytest.approx(-6.0)
    assert (clip.rush_start_seconds, clip.length_seconds, clip.name) == (0, 4, "Good: Hello all.")


def test_a_kind_left_out_has_no_folder_and_takes_no_time():
    transcript = _transcript(
        _clip(0, 2, DIALOGS[0], TakeKind.GOOD),
        _clip(3, 9, DIALOGS[0], TakeKind.BAD),  # the longest, but left out
        _clip(10, 11, DIALOGS[1], TakeKind.BAD),  # NELI's only take: no folder for her
        _clip(12, 13, DIALOGS[2], TakeKind.GOOD),
    )
    options = MontageOptions(is_bad_included=False)

    plan = build_montage_plan(DIALOGS, (transcript,), {}, EpisodeRecordingSetups(), options=options)

    assert [_tree(folder) for folder in plan.character_folders] == [
        ("JOE", [("Good take", [], ["Good take 1"])], []),
    ]
    positions = [clip.position_seconds for clip in plan.list_tracks()[0].clips]
    assert positions == [0.0, 2 + DIALOG_GAP_SECONDS]


def test_the_margin_widens_every_clip_and_keeps_the_takes_of_a_dialog_aligned():
    transcript = _transcript(
        _clip(0.2, 2, DIALOGS[0], TakeKind.GOOD),  # its start is cut by the rush's start
        _clip(3, 5, DIALOGS[0], TakeKind.GOOD),
    )
    options = MontageOptions(clip_margin_seconds=0.5)

    plan = build_montage_plan(DIALOGS, (transcript,), {}, EpisodeRecordingSetups(), options=options)

    first_track, second_track = plan.character_folders[0].folders[0].tracks
    cut_clip, whole_clip = first_track.clips[0], second_track.clips[0]
    assert (whole_clip.rush_start_seconds, whole_clip.length_seconds, whole_clip.position_seconds) == (2.5, 3.0, 0.0)
    assert cut_clip.rush_start_seconds == 0.0
    assert cut_clip.length_seconds == pytest.approx(2.5)
    assert cut_clip.position_seconds == pytest.approx(0.3)  # its speech starts at 0.5 s, like the other take's


def test_only_the_first_good_take_track_is_heard():
    transcript = _transcript(
        _clip(0, 2, DIALOGS[0], TakeKind.GOOD),
        _clip(3, 5, DIALOGS[0], TakeKind.GOOD),
        _clip(6, 7, DIALOGS[0], TakeKind.BAD),
        _clip(8, 9, DIALOGS[0], TakeKind.IMPROVISATION),
    )

    plan = build_montage_plan(DIALOGS, (transcript,), {}, EpisodeRecordingSetups())

    assert [(track.name, track.is_muted) for track in plan.list_tracks()] == [
        ("Good take 1", False),
        ("Good take 2", True),
        ("Bad take 1", True),
        ("Improvisation 1", True),
    ]


def test_a_setup_without_clips_has_no_folder():
    joe = ProjectCharacter("c1", "Joe", script_names=("JOE",), recording_setups=(RecordingSetup("s1", "VO"),))
    lines = (
        CharacterLine("e1", "Episode", 1, 2, "JOE", "Hello all.", (), (), ""),
        CharacterLine("e1", "Episode", 5, 6, "JOE VO", "Wait for me.", ("vo",), ("VO",), "s1"),
    )
    recording_setups = EpisodeRecordingSetups(characters=(joe,), lines_by_character_id={"c1": lines})
    transcript = _transcript(_clip(3, 5, DIALOGS[2], TakeKind.GOOD))

    plan = build_montage_plan(DIALOGS, (transcript,), {}, recording_setups)

    assert _tree(plan.character_folders[0]) == ("Joe", [("VO", [("Good take", [], ["Good take 1"])], [])], [])


def test_a_take_whose_kind_is_not_decided_yet_is_a_good_one_and_its_name_is_the_dialogs_start():
    long_dialog = DialogLine(8, "JOE", "SCENE 2", "Et maintenant, où allons-nous passer la nuit, mon vieux ?")
    transcript = _transcript(_clip(0, 2, long_dialog, None))

    plan = build_montage_plan((long_dialog,), (transcript,), {}, EpisodeRecordingSetups())

    assert [_tree(folder) for folder in plan.character_folders] == [("JOE", [("Good take", [], ["Good take 1"])], [])]
    assert (
        plan.list_tracks()[0].clips[0].name == "Good: Et maintenant, où allons-nous passer la…"
    )  # 40 characters at most


def test_without_improvisations_or_good_takes_only_the_other_kinds_are_placed():
    transcript = _transcript(
        _clip(0, 2, DIALOGS[0], TakeKind.GOOD),
        _clip(3, 4, DIALOGS[0], TakeKind.IMPROVISATION),
        _clip(5, 6, DIALOGS[0], TakeKind.BAD),
    )

    without_improvisations = build_montage_plan(
        DIALOGS, (transcript,), {}, EpisodeRecordingSetups(), options=MontageOptions(is_improvisation_included=False)
    )
    without_good_takes = build_montage_plan(
        DIALOGS, (transcript,), {}, EpisodeRecordingSetups(), options=MontageOptions(is_good_included=False)
    )

    assert [folder.name for folder in without_improvisations.character_folders[0].folders] == ["Good take", "Bad take"]
    assert [folder.name for folder in without_good_takes.character_folders[0].folders] == ["Bad take", "Improvisation"]
    assert all(track.is_muted for track in without_good_takes.list_tracks())  # no good take: nothing is heard


# ----- Sound design -------------------------------------------------------------

SOUND_DESIGN = MontageOptions(is_sound_design_included=True)
SOUND_LENGTHS = {"/sounds/door1.wav": 4.0, "/sounds/door2.wav": 1.0, "/sounds/steps.wav": 2.0}


def _two_dialogs_and_a_door_between():
    transcript = _transcript(_clip(0, 2, DIALOGS[0], TakeKind.GOOD), _clip(8, 9, DIALOGS[1], TakeKind.GOOD))
    door = MontageSoundCue(3, "[Door]", ("/sounds/door1.wav", "/sounds/door2.wav", "/sounds/missing.wav"))
    return transcript, door


def test_a_sound_cue_takes_its_own_time_between_the_dialogs_around_it():
    transcript, door = _two_dialogs_and_a_door_between()

    plan = build_montage_plan(
        DIALOGS, (transcript,), {}, EpisodeRecordingSetups(), MontageNames(), SOUND_DESIGN, (door,), SOUND_LENGTHS
    )

    door_start = 2 + DIALOG_GAP_SECONDS
    neli_clip = plan.character_folders[1].list_tracks()[0].clips[0]
    assert neli_clip.position_seconds == door_start + 4.0 + DIALOG_GAP_SECONDS  # after the longest sound
    door_clips = [clip for track in plan.sound_design_folder.tracks for clip in track.clips]
    assert [(clip.rush_path, clip.rush_start_seconds, clip.length_seconds) for clip in door_clips] == [
        ("/sounds/door1.wav", 0.0, 4.0),
        ("/sounds/door2.wav", 0.0, 1.0),  # the missing file (no length) is left out
    ]
    assert {clip.position_seconds for clip in door_clips} == {door_start}
    assert {clip.name for clip in door_clips} == {"[Door]"}


def test_the_nth_sound_of_every_cue_goes_on_track_n_and_only_the_first_is_heard():
    transcript, door = _two_dialogs_and_a_door_between()
    steps = MontageSoundCue(5, "[Steps]", ("/sounds/steps.wav",))

    plan = build_montage_plan(
        DIALOGS,
        (transcript,),
        {},
        EpisodeRecordingSetups(),
        MontageNames(),
        SOUND_DESIGN,
        (door, steps),
        SOUND_LENGTHS,
    )

    assert _tree(plan.sound_design_folder) == ("Sound design", [], ["Sound 1", "Sound 2"])
    first_track, second_track = plan.sound_design_folder.tracks
    assert [clip.rush_path for clip in first_track.clips] == ["/sounds/door1.wav", "/sounds/steps.wav"]
    assert (first_track.is_muted, second_track.is_muted) == (False, True)
    assert plan.list_folders()[-1] is plan.sound_design_folder  # after the characters
    assert (plan.count_clips(), plan.count_sound_clips()) == (5, 3)


def test_without_the_sound_design_the_cues_change_nothing():
    transcript, door = _two_dialogs_and_a_door_between()

    plan = build_montage_plan(
        DIALOGS, (transcript,), {}, EpisodeRecordingSetups(), MontageNames(), MontageOptions(), (door,), SOUND_LENGTHS
    )

    assert plan.sound_design_folder is None
    assert plan.character_folders[1].list_tracks()[0].clips[0].position_seconds == 2 + DIALOG_GAP_SECONDS


def test_a_cue_without_a_readable_sound_takes_no_time():
    transcript, _door = _two_dialogs_and_a_door_between()
    silent = MontageSoundCue(3, "[Door]", ("/sounds/missing.wav",))

    plan = build_montage_plan(
        DIALOGS, (transcript,), {}, EpisodeRecordingSetups(), MontageNames(), SOUND_DESIGN, (silent,), SOUND_LENGTHS
    )

    assert plan.sound_design_folder is None
    assert plan.character_folders[1].list_tracks()[0].clips[0].position_seconds == 2 + DIALOG_GAP_SECONDS


# ----- Characters folder and colors ----------------------------------------------


def _colors_by_depth(folder, depth=0):
    """(depth, "folder" / "track", color) of a folder and everything inside it."""
    found = [(depth, "folder", folder.color)]
    for child in folder.folders:
        found += _colors_by_depth(child, depth + 1)
    found += [(depth + 1, "track", track.color) for track in folder.tracks]
    return found


def _three_kinds_and_a_door():
    transcript = _transcript(
        _clip(0, 2, DIALOGS[0], TakeKind.GOOD),
        _clip(3, 4, DIALOGS[0], TakeKind.BAD),
        _clip(5, 6, DIALOGS[0], TakeKind.IMPROVISATION),
        _clip(8, 9, DIALOGS[1], TakeKind.GOOD),
    )
    door = MontageSoundCue(3, "[Door]", ("/sounds/door1.wav",))
    return transcript, door


def test_every_character_is_in_the_characters_folder_and_each_kind_of_take_has_its_track_color():
    transcript, door = _three_kinds_and_a_door()
    colors = MontageColors("#111111", "#222222", "#333333", "#444444", "#555555", "#666666")

    plan = build_montage_plan(
        DIALOGS,
        (transcript,),
        {},
        EpisodeRecordingSetups(),
        MontageNames(),
        MontageOptions(is_sound_design_included=True, colors=colors),
        (door,),
        SOUND_LENGTHS,
    )

    assert [folder.name for folder in plan.list_folders()] == ["Characters", "Sound design"]
    assert [folder.name for folder in plan.characters_folder.folders] == ["JOE", "NELI"]
    folder_colors = {color for _depth, kind, color in _colors_by_depth(plan.characters_folder) if kind == "folder"}
    assert folder_colors == {"#444444"}
    track_colors = {track.name: track.color for track in plan.list_tracks()}
    assert track_colors == {
        "Good take 1": "#111111",
        "Bad take 1": "#222222",
        "Improvisation 1": "#333333",
        "Sound 1": "#555555",
    }
    sound_colors = {(kind, color) for _depth, kind, color in _colors_by_depth(plan.sound_design_folder)}
    assert sound_colors == {("folder", "#666666"), ("track", "#555555")}


def test_the_kind_colors_are_kept_inside_a_setup_folder():
    joe = ProjectCharacter("c1", "Joe", script_names=("JOE",), recording_setups=(RecordingSetup("s1", "VO"),))
    lines = (
        CharacterLine("e1", "Episode", 1, 2, "JOE", "Hello all.", (), (), ""),
        CharacterLine("e1", "Episode", 5, 6, "JOE VO", "Wait for me.", ("vo",), ("VO",), "s1"),
    )
    recording_setups = EpisodeRecordingSetups(characters=(joe,), lines_by_character_id={"c1": lines})
    transcript = _transcript(_clip(0, 2, DIALOGS[0], TakeKind.GOOD), _clip(3, 4, DIALOGS[2], TakeKind.BAD))

    plan = build_montage_plan(DIALOGS, (transcript,), {}, recording_setups)

    assert [folder.name for folder in plan.character_folders[0].folders] == ["Normal voice", "VO"]
    assert [(track.name, track.color) for track in plan.list_tracks()] == [
        ("Good take 1", MontageColors().good_track),
        ("Bad take 1", MontageColors().bad_track),
    ]


def test_the_default_colors_are_the_take_colors_of_the_app_and_no_clip_means_no_characters_folder():
    plan = build_montage_plan(DIALOGS, (), {}, EpisodeRecordingSetups())

    assert plan.characters_folder is None and plan.list_folders() == []
    default_colors = MontageColors()
    assert (default_colors.good_track, default_colors.bad_track, default_colors.improvisation_track) == (
        DEFAULT_TAKE_KIND_COLORS[TakeKind.GOOD],
        DEFAULT_TAKE_KIND_COLORS[TakeKind.BAD],
        DEFAULT_TAKE_KIND_COLORS[TakeKind.IMPROVISATION],
    )
    assert (default_colors.character_folder, default_colors.sound_track, default_colors.sound_folder) == (
        "#b7950b",
        "#6fcf97",
        "#219653",
    )


_COLORED_TRACKS = MontageOptions(takes_layout=TakesLayout.COLORED_CLIPS)


def test_without_a_folder_per_kind_the_takes_go_on_plain_tracks_told_apart_by_their_clips_colors():
    transcript = _transcript(
        _clip(10, 11, DIALOGS[0], TakeKind.IMPROVISATION),
        _clip(6, 7, DIALOGS[0], TakeKind.BAD),
        _clip(0, 2, DIALOGS[0], TakeKind.GOOD),
        _clip(3, 5, DIALOGS[0], TakeKind.GOOD),
        _clip(12, 13, DIALOGS[2], TakeKind.BAD),
    )

    plan = build_montage_plan(DIALOGS, (transcript,), {}, EpisodeRecordingSetups(), options=_COLORED_TRACKS)

    assert _tree(plan.character_folders[0]) == ("JOE", [], ["JOE 1", "JOE 2", "JOE 3", "JOE 4"])
    tracks = plan.list_tracks()
    colors = MontageColors()
    assert [[(clip.name, clip.color) for clip in track.clips] for track in tracks] == [
        [("Good: Hello all.", colors.good_track), ("Bad: Wait for me.", colors.bad_track)],  # re-used by the next one
        [("Good: Hello all.", colors.good_track)],
        [("Bad: Hello all.", colors.bad_track)],
        [("Improvisation: Hello all.", colors.improvisation_track)],
    ]
    assert [(track.is_muted, track.color) for track in tracks] == [(False, ""), (True, ""), (True, ""), (True, "")]


def test_without_a_folder_per_kind_each_setup_folder_has_its_own_plain_tracks():
    joe = ProjectCharacter("c1", "Joe", script_names=("JOE",), recording_setups=(RecordingSetup("s1", "VO"),))
    lines = (
        CharacterLine("e1", "Episode", 1, 2, "JOE", "Hello all.", (), (), ""),
        CharacterLine("e1", "Episode", 5, 6, "JOE VO", "Wait for me.", ("vo",), ("VO",), "s1"),
    )
    recording_setups = EpisodeRecordingSetups(characters=(joe,), lines_by_character_id={"c1": lines})
    transcript = _transcript(_clip(0, 2, DIALOGS[0], TakeKind.GOOD), _clip(3, 5, DIALOGS[2], TakeKind.BAD))

    plan = build_montage_plan(DIALOGS, (transcript,), {}, recording_setups, options=_COLORED_TRACKS)

    assert _tree(plan.character_folders[0]) == (
        "Joe",
        [("Normal voice", [], ["Joe Normal voice 1"]), ("VO", [], ["Joe VO 1"])],
        [],
    )


def test_a_track_per_rush_puts_each_characters_rush_tracks_straight_in_its_folder():
    transcript = _transcript(
        _clip(30, 32, DIALOGS[1], TakeKind.GOOD),
        _clip(10, 12, DIALOGS[0], TakeKind.GOOD),
    )
    options = MontageOptions(takes_layout=TakesLayout.TRACK_PER_RUSH)

    plan = build_montage_plan(DIALOGS, (transcript,), {}, EpisodeRecordingSetups(), MontageNames(), options)

    assert [_tree(folder) for folder in plan.character_folders] == [
        ("JOE", [], ["JOE – day1"]),
        ("NELI", [], ["NELI – day1"]),
    ]
    assert [clip.position_seconds for clip in plan.list_tracks()[0].clips] == [10]  # its time in the rush


def test_with_plugins_on_folders_each_character_and_setup_folder_gets_its_own():
    reaeq = ReaperPlugin(PluginKind.VST, "ReaEQ", "Cockos", "reaeq.vst.dylib", "1919247729")
    delay = ReaperPlugin(PluginKind.AU, "AUDelay", "Apple", "Apple: AUDelay")
    joe = ProjectCharacter("c1", "JOE", recording_setups=(RecordingSetup("s1", "Phone"),))
    folder_plugins = {("c1", ""): (reaeq,), ("c1", "s1"): (delay,)}
    setups = EpisodeRecordingSetups(
        (joe,),
        {
            "c1": (
                CharacterLine("e1", "E", 2, 2, "JOE", "Hello all.", (), (), ""),
                CharacterLine("e1", "E", 6, 6, "JOE", "Wait for me.", (), (), "s1"),
            )
        },
    )
    transcript = _transcript(_clip(0, 1, DIALOGS[0], TakeKind.GOOD), _clip(2, 3, DIALOGS[2], TakeKind.GOOD))

    with_plugins = build_montage_plan(
        DIALOGS,
        (transcript,),
        {},
        setups,
        MontageNames(),
        MontageOptions(is_plugins_on_folders=True, folder_plugins=folder_plugins),
    )
    without = build_montage_plan(
        DIALOGS, (transcript,), {}, setups, MontageNames(), MontageOptions(folder_plugins=folder_plugins)
    )

    (joe_folder,) = with_plugins.character_folders
    assert joe_folder.plugins == (reaeq,)
    assert {folder.name: folder.plugins for folder in joe_folder.folders} == {"Normal voice": (), "Phone": (delay,)}
    assert without.character_folders[0].plugins == () and all(
        not folder.plugins for folder in without.character_folders[0].folders
    )


def _part_clip(start_seconds, end_seconds, dialog, part, kind):
    return SubtitleSegment(start_seconds, end_seconds, dialog.text), ClipMarks(
        ClipLink(dialog.line_index, dialog.text, part), kind
    )


def _clip_places(plan):
    """(rush start, position, track name) of every clip."""
    return sorted(
        (clip.rush_start_seconds, clip.position_seconds, track.name)
        for track in plan.list_tracks()
        for clip in track.clips
    )


def test_the_parts_of_a_dialog_follow_each_other_on_the_heard_track_and_their_retakes_are_stacked():
    # Line 1/3 and 2/3 good, 3/3 failed, then the three again (the user's example of a dialog said in parts).
    transcript = _transcript(
        _part_clip(0, 1, DIALOGS[0], (0, 1), TakeKind.GOOD),
        _part_clip(2, 4, DIALOGS[0], (2, 8), TakeKind.GOOD),
        _part_clip(5, 6, DIALOGS[0], (9, 12), TakeKind.BAD),
        _part_clip(7, 8, DIALOGS[0], (9, 12), TakeKind.GOOD),
        _clip(10, 11, DIALOGS[1], TakeKind.GOOD),
    )

    plan = build_montage_plan(DIALOGS, (transcript,), {}, EpisodeRecordingSetups())

    gap = DIALOG_GAP_SECONDS
    part_3_start = 1 + gap + 2 + gap
    assert _clip_places(plan) == [
        (0, 0.0, "Good take 1"),
        (2, 1 + gap, "Good take 1"),  # the second part, after the first
        (5, part_3_start, "Bad take 1"),  # the failed third part, an alternative of the good one
        (7, part_3_start, "Good take 1"),
        (10, part_3_start + 1 + gap, "Good take 1"),  # the next dialog after the last part
    ]


def test_the_parts_of_a_dialog_with_a_whole_take_are_an_alternative_after_it():
    transcript = _transcript(
        _clip(0, 5, DIALOGS[0], TakeKind.GOOD),
        _part_clip(6, 7, DIALOGS[0], (0, 1), TakeKind.GOOD),
        _part_clip(8, 9, DIALOGS[0], (2, 8), TakeKind.GOOD),
    )

    plan = build_montage_plan(DIALOGS, (transcript,), {}, EpisodeRecordingSetups())

    assert _clip_places(plan) == [
        (0, 0.0, "Good take 1"),  # the whole take is heard
        (6, 0.0, "Good take 2"),  # its parts, one after the other, are an alternative
        (8, 1 + DIALOG_GAP_SECONDS, "Good take 2"),
    ]
