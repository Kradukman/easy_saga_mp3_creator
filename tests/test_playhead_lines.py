"""The script's lines under Reaper's playhead: a clip's dialog (by its rush, else by its name), or between two dialogs
the directions and notes."""

from pathlib import Path

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.rush_transcript import ClipLink, ClipMarks, RushTranscript
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.core.episode.script.editing.script_elements import ScriptElement, analyze_script_elements
from easy_saga.core.episode.script.playhead_lines import (
    DialogClip,
    find_playhead_lines,
    list_between_line_indexes,
    map_dialog_clips,
)
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.reaper.reaper_project_clips import ProjectClip

# Script lines: 0 scene, 1 Joe's dialog, 2 an indication, 3 a sound, 4 Lala's dialog (two lines: 4-5), 6 music,
# 7 Joe's last dialog, 8 a note.
DIALOG_LINES = (
    DialogLine(1, "JOE", "Scene 1", "Où étais-tu ?"),
    DialogLine(4, "LALA", "Scene 1", "Au marché, pourquoi ?", last_line_index=5),
    DialogLine(7, "JOE", "Scene 1", "Pour rien."),
)
BETWEEN_LINES = frozenset({2, 3, 6, 8})
LINE_COUNT = 9
DIALOG_CLIPS = [DialogClip(10.0, 12.0, 1), DialogClip(20.0, 24.0, 4), DialogClip(30.0, 31.0, 7)]


def _find(seconds, dialog_clips=DIALOG_CLIPS):
    return find_playhead_lines(dialog_clips, seconds, DIALOG_LINES, BETWEEN_LINES, LINE_COUNT)


def test_on_a_clip_its_dialogs_lines_are_highlighted():
    assert _find(10.5).line_indexes == (1,)
    assert _find(21.0).line_indexes == (4, 5)  # every line of the dialog
    assert _find(21.0).is_on_dialog


def test_two_heard_dialogs_at_once_are_both_highlighted():
    overlapping = [*DIALOG_CLIPS, DialogClip(11.0, 13.0, 4)]
    assert _find(11.5, overlapping).line_indexes == (1, 4, 5)


def test_between_two_clips_the_directions_and_notes_between_their_dialogs():
    between = _find(15.0)
    assert between.line_indexes == (2, 3) and not between.is_on_dialog
    assert _find(26.0).line_indexes == (6,)


def test_before_the_first_clip_from_the_start_and_after_the_last_up_to_the_end():
    assert _find(2.0).line_indexes == ()  # nothing but the scene before Joe's first dialog
    assert _find(40.0).line_indexes == (8,)
    assert _find(5.0, []).line_indexes == (2, 3, 6, 8)  # no clip at all: the whole script's directions


def test_a_clip_is_linked_to_the_dialog_of_the_rush_passage_it_plays():
    transcript = RushTranscript(
        "/rushes/joe.wav",
        "fr",
        0,
        0,
        (SubtitleSegment(0.0, 2.0, "Où étais-tu ?"), SubtitleSegment(2.0, 5.0, "Pour rien.")),
        (ClipMarks(ClipLink(1, "Où étais-tu ?")), ClipMarks(ClipLink(7, "Pour rien."))),
    )
    clips = [
        ProjectClip(10.0, 2.5, "/rushes/joe.wav", 2.2, "renamed in Reaper"),  # covers the second passage most
        ProjectClip(40.0, 60.0, "/music/theme.wav", 0.0, "theme"),  # no dialog: left out
    ]

    assert map_dialog_clips(clips, [transcript], DIALOG_LINES) == [DialogClip(10.0, 12.5, 7)]


def test_without_a_transcript_a_clip_is_linked_by_its_montage_name():
    clips = [
        ProjectClip(5.0, 1.0, "/rushes/lala.wav", 0.0, "Good: au marche, pourq…"),  # case and accents ignored
        ProjectClip(8.0, 1.0, "/rushes/joe.wav", 0.0, "Pour rien."),  # no kind: the whole name
    ]

    assert map_dialog_clips(clips, [], DIALOG_LINES) == [DialogClip(5.0, 6.0, 4), DialogClip(8.0, 9.0, 7)]


def test_the_lines_between_dialogs_are_the_directions_and_notes():
    script_elements = [
        ScriptElement(ScriptElementType.CHARACTER, "JOE"),
        ScriptElement(ScriptElementType.DIALOG, "Hi."),
        ScriptElement(ScriptElementType.INDICATION, "(he leaves)"),
        ScriptElement(ScriptElementType.SOUND_DESIGN, "[Door]"),
        ScriptElement(ScriptElementType.MUSIC, "Theme"),
        ScriptElement(ScriptElementType.NOTE, "idea"),
    ]
    analyzed_script = analyze_script_elements(script_elements, Path("Episode 1.fountain"))
    lines = analyzed_script.loaded_script.lines

    between_texts = {lines[line_index].text for line_index in list_between_line_indexes(analyzed_script)}

    assert between_texts == {"(he leaves)", "[Door]", "Theme", "idea"}
