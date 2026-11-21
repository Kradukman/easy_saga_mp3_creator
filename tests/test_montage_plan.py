"""The montage plan: folders per character and setup, tag folders, re-used tracks, clips aligned per dialog."""

import pytest

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.montage.montage_plan import DIALOG_GAP_SECONDS, MontageNames, build_montage_plan
from easy_saga.core.episode.rushes.dialog_matching import DialogLine
from easy_saga.core.episode.rushes.rush_gain import GainPassage, RushGain
from easy_saga.core.episode.rushes.rush_transcript import ClipLink, ClipMarks, RushTranscript, TakeKind
from easy_saga.core.project.project_model import ProjectCharacter, RecordingSetup
from easy_saga.core.project.recording_setups import CharacterLine, EpisodeRecordingSetups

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

    joe_folder, neli_folder = plan.character_folders
    assert [folder.name for folder in joe_folder.folders] == ["Good take", "Improvisation"]
    assert joe_folder.folders[1].tracks[0].clips[0].position_seconds == 0.0
    assert neli_folder.folders == ()  # a character without clips keeps its folder, without empty tag folders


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
    assert (clip.rush_start_seconds, clip.length_seconds, clip.name) == (0, 4, "Hello all.")
